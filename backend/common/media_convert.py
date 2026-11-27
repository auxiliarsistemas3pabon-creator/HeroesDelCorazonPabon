"""Material de apoyo: valida y mide el archivo, y genera una vista previa si el navegador no puede mostrarlo.

El ORIGINAL siempre se guarda tal cual, con su formato y extensión. La vista previa es una copia aparte que solo usa
el visor de la app:
- Videos: cualquier formato que ffmpeg lea (MP4, MOV, AVI, WMV, MKV, FLV, 3GP, MPEG, TS…). Si ya es MP4/WebM con un
  códec que los navegadores reproducen no hace falta vista previa; si no (incluido el HEVC de los iPhone) se genera una
  copia MP4 H.264 + AAC para reproducirlo. La duración la mide ffprobe en el servidor.
- Presentaciones: PowerPoint (.ppt, .pptx, .pps, .ppsx…), Impress (.odp) y Keynote (.key) se guardan en su formato;
  para mostrar las diapositivas en el navegador, LibreOffice genera una vista en PDF. Un PDF no necesita vista previa.
  Las páginas las cuenta pypdf.

Sin ffmpeg instalado solo se aceptan MP4/WebM (con la duración que mide el navegador). Sin LibreOffice, solo PDF.
Las rutas de los programas se configuran con FFMPEG_BIN, FFPROBE_BIN y SOFFICE_BIN (ver settings).
"""

import json
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from .uploads import UploadRejected

# Lo que el navegador reproduce sin convertir (contenedor -> códecs).
BROWSER_VIDEO = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm"}
BROWSER_VIDEO_CODECS = {"h264", "vp8", "vp9", "av1"}
BROWSER_AUDIO_CODECS = {"aac", "mp3", "opus", "vorbis"}
VIDEO_EXTENSIONS = set(BROWSER_VIDEO) | {
    ".mov", ".qt", ".avi", ".wmv", ".asf", ".mkv", ".flv", ".f4v", ".3gp", ".3g2", ".mpeg", ".mpg", ".mpe",
    ".m2v", ".ts", ".mts", ".m2ts", ".vob", ".ogv", ".ogg", ".divx", ".xvid", ".dv",
}
PRESENTATION_EXTENSIONS = {
    ".pdf", ".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".ppsm", ".pot", ".potx", ".potm", ".odp", ".otp", ".key",
}
# Una conversión a la vez y ffmpeg con 2 hilos: si varios jefes suben videos al mismo tiempo desde distintos equipos,
# la conversión no debe ocupar todos los núcleos del servidor y volver lenta la app para el resto de la clínica.
# Las demás subidas esperan su turno (la petición sigue abierta; el navegador muestra "Subiendo y convirtiendo").
CONVERSION_SLOT = threading.BoundedSemaphore(1)
FFMPEG_THREADS = "2"
ZIP_MAGIC = b"PK\x03\x04"  # pptx, ppsx, potx, odp, key
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # ppt, pps, pot (Office 97-2003)


# Content-Type de cada formato ORIGINAL (se guarda y se descarga con su extensión).
ORIGINAL_CONTENT_TYPES = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".qt": "video/quicktime",
    ".avi": "video/x-msvideo", ".wmv": "video/x-ms-wmv", ".asf": "video/x-ms-asf", ".mkv": "video/x-matroska",
    ".flv": "video/x-flv", ".f4v": "video/mp4", ".3gp": "video/3gpp", ".3g2": "video/3gpp2", ".mpeg": "video/mpeg",
    ".mpg": "video/mpeg", ".mpe": "video/mpeg", ".m2v": "video/mpeg", ".ts": "video/mp2t", ".mts": "video/mp2t",
    ".m2ts": "video/mp2t", ".vob": "video/dvd", ".ogv": "video/ogg", ".ogg": "video/ogg", ".divx": "video/x-msvideo",
    ".xvid": "video/x-msvideo", ".dv": "video/x-dv",
    ".pdf": "application/pdf",
    ".ppt": "application/vnd.ms-powerpoint", ".pps": "application/vnd.ms-powerpoint",
    ".pot": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".pptm": "application/vnd.ms-powerpoint.presentation.macroEnabled.12",
    ".ppsx": "application/vnd.openxmlformats-officedocument.presentationml.slideshow",
    ".ppsm": "application/vnd.ms-powerpoint.slideshow.macroEnabled.12",
    ".potx": "application/vnd.openxmlformats-officedocument.presentationml.template",
    ".potm": "application/vnd.ms-powerpoint.template.macroEnabled.12",
    ".odp": "application/vnd.oasis.opendocument.presentation", ".otp": "application/vnd.oasis.opendocument.presentation-template",
    ".key": "application/vnd.apple.keynote",
}


@dataclass
class PreparedMaterial:
    """El ORIGINAL se guarda tal cual (su formato y extensión). `preview` es una copia aparte SOLO para mostrar en el
    navegador cuando el original no se puede ver ahí (presentación -> PDF, video -> MP4); None si no hace falta."""

    kind: str  # "video" | "document"
    original: Path
    extension: str
    content_type: str
    preview: Path | None = None
    preview_extension: str = ""
    preview_content_type: str = ""
    duration_seconds: int = 0
    page_count: int = 0

    @property
    def converted(self):
        return self.preview is not None


def _tool(name):
    configured = getattr(settings, f"{name.upper()}_BIN", None)
    if configured and Path(configured).exists():
        return configured
    return shutil.which(name)


def _soffice():
    configured = getattr(settings, "SOFFICE_BIN", None)
    for candidate in (configured, shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe",
                      r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def material_extension(name):
    name = (name or "").lower()
    return name[name.rfind("."):] if "." in name else ""


def _run(cmd, timeout):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise UploadRejected("La conversión del archivo tardó demasiado. Prueba con un archivo más liviano.") from exc


def _probe(ffprobe, path):
    result = _run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], 120)
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout or b"{}")
    except ValueError:
        return None


def _video(source, extension, client_duration, workdir):
    ffprobe, ffmpeg = _tool("ffprobe"), _tool("ffmpeg")
    if not ffprobe or not ffmpeg:
        # Sin ffmpeg: solo lo que el navegador ya reproduce, comprobando la firma del archivo.
        head = source.read_bytes()[:16]
        native = (extension in (".mp4", ".m4v") and head[4:8] == b"ftyp") or (
            extension == ".webm" and head[:4] == b"\x1a\x45\xdf\xa3")
        if not native:
            raise UploadRejected("Este servidor solo acepta videos MP4 o WebM (falta instalar ffmpeg para convertir otros formatos).")
        if not client_duration:
            raise UploadRejected("No se pudo leer la duración del video. Usa un MP4 (H.264) o WebM.")
        return PreparedMaterial("video", source, extension, ORIGINAL_CONTENT_TYPES[extension],
                                duration_seconds=client_duration)

    info = _probe(ffprobe, source)
    streams = (info or {}).get("streams", [])
    video = [s for s in streams if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1]
    if not video:
        raise UploadRejected("El archivo no es un video válido o está dañado.")
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    playable = (
        extension in BROWSER_VIDEO
        and video[0].get("codec_name") in BROWSER_VIDEO_CODECS
        and video[0].get("pix_fmt", "yuv420p") in ("yuv420p", "yuvj420p")
        and all(s.get("codec_name") in BROWSER_AUDIO_CODECS for s in audio)
    )
    target, preview = source, None
    if not playable:
        # El original no se toca; se genera una copia MP4 solo para reproducirlo en el navegador.
        target = preview = workdir / "vista.mp4"
        duration = float((info.get("format") or {}).get("duration") or 0)
        with CONVERSION_SLOT:
            result = _run([
                ffmpeg, "-y", "-v", "error", "-i", str(source),
                "-map", "0:v:0", "-map", "0:a:0?",
                # H.264 + AAC en MP4 con "faststart": lo reproduce cualquier navegador y empieza sin descargar todo.
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-threads", FFMPEG_THREADS,
                "-vf", "scale='min(1920,iw)':-2", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                "-movflags", "+faststart", str(target),
            ], timeout=max(900, int(duration * 4)))
        if result.returncode != 0 or not target.exists():
            raise UploadRejected("No se pudo convertir el video. Revisa que el archivo no esté dañado.")
        info = _probe(ffprobe, target)
    seconds = float(((info or {}).get("format") or {}).get("duration") or 0)
    if seconds <= 0:
        raise UploadRejected("No se pudo leer la duración del video.")
    return PreparedMaterial("video", source, extension, ORIGINAL_CONTENT_TYPES.get(extension, "application/octet-stream"),
                            preview=preview, preview_extension=".mp4" if preview else "",
                            preview_content_type="video/mp4" if preview else "",
                            duration_seconds=max(1, round(seconds)))


def _pdf_pages(path):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise UploadRejected("El PDF está protegido con contraseña. Súbelo sin protección.")
        return len(reader.pages)
    except UploadRejected:
        raise
    except (PdfReadError, ValueError, OSError, KeyError, TypeError) as exc:
        raise UploadRejected("El PDF está dañado o no se puede leer.") from exc


def _presentation(source, extension, workdir):
    head = source.read_bytes()[:8]
    if extension == ".pdf":
        if not head.startswith(b"%PDF-"):
            raise UploadRejected("El contenido del archivo no corresponde a un PDF.")
        target, preview = source, None
    else:
        if not (head.startswith(ZIP_MAGIC) or head.startswith(OLE_MAGIC)):
            raise UploadRejected("El contenido del archivo no corresponde a una presentación.")
        # El original (.pptx, .ppt, .odp…) se guarda tal cual. Aparte se genera una vista de sus diapositivas solo para
        # mostrarlas en el navegador, que no sabe abrir PowerPoint.
        target = preview = presentation_preview(source, workdir)
    pages = _pdf_pages(target)
    if pages < 1:
        raise UploadRejected("La presentación no tiene páginas.")
    return PreparedMaterial("document", source, extension, ORIGINAL_CONTENT_TYPES[extension],
                            preview=preview, preview_extension=".pdf" if preview else "",
                            preview_content_type="application/pdf" if preview else "", page_count=pages)


def presentation_preview(source, workdir):
    """Genera con LibreOffice la vista PDF de una presentación (sin tocar el original). Devuelve la ruta del PDF.

    Antes instala las fuentes que trae incrustadas: si falta la fuente del diseño (p. ej. "Inter"), LibreOffice usa otra
    más ancha y los textos se montan unos sobre otros.
    """
    soffice = _soffice()
    if not soffice:
        raise UploadRejected("Este servidor no puede mostrar presentaciones de PowerPoint/Impress (falta instalar LibreOffice).")
    # Perfil propio por conversión: LibreOffice no admite dos conversiones a la vez con el mismo perfil.
    profile = (workdir / "perfil").as_uri()
    outdir = workdir / "vista"
    with CONVERSION_SLOT:
        install_embedded_fonts(source)
        result = _run([soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--nologo",
                       "--convert-to", "pdf", "--outdir", str(outdir), str(source)], timeout=600)
    target = outdir / f"{source.stem}.pdf"
    if result.returncode != 0 or not target.exists():
        raise UploadRejected("No se pudo leer la presentación. Revisa que el archivo no esté dañado.")
    return target


# --- Fuentes incrustadas en las presentaciones -------------------------------------------------------------------
# PowerPoint guarda las fuentes "incrustadas" como EOT (ppt/fonts/*.fntdata) e Impress como TTF/OTF (Fonts/). La
# versión de LibreOffice para Windows no las usa al abrir el archivo, así que se instalan para la cuenta de Windows que
# corre el backend (sin permisos de administrador). Controles: solo TrueType/OpenType con estructura válida, tope de
# tamaño y cantidad, y cada fuente una sola vez (archivo "HdC-<hash>" en la carpeta de fuentes del usuario).
FONT_PREFIX = "HdC-"
MAX_EMBEDDED_FONTS = 30
MAX_FONT_BYTES = 20 * 1024 * 1024
SFNT_VERSIONS = (b"\x00\x01\x00\x00", b"OTTO", b"true")


def _eot_to_sfnt(data):
    """Fuente TrueType/OpenType dentro de un EOT sin comprimir (las comprimidas con MTX se omiten)."""
    if len(data) < 82:
        return None
    eot_size, font_size, _version, flags = struct.unpack_from("<IIII", data, 0)
    if flags & 0x4 or eot_size > len(data) or font_size > eot_size or data[34:36] != b"\x4c\x50":
        return None
    font = data[eot_size - font_size:eot_size]
    return bytes(b ^ 0x50 for b in font) if flags & 0x10000000 else font


def _sfnt_tables(data):
    """Tabla de contenidos de una fuente TrueType/OpenType, o None si la estructura no es válida."""
    if len(data) < 12 or data[:4] not in SFNT_VERSIONS:
        return None
    count = struct.unpack_from(">H", data, 4)[0]
    if not 1 <= count <= 64 or len(data) < 12 + 16 * count:
        return None
    tables = {}
    for i in range(count):
        tag, _checksum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        if offset + length > len(data):
            return None
        tables[tag] = (offset, length)
    return tables if {b"name", b"cmap", b"head"} <= set(tables) else None


def _font_name(data, tables):
    """Nombre completo de la fuente (tabla "name", id 4; si no, la familia, id 1)."""
    offset, length = tables[b"name"]
    try:
        count, strings = struct.unpack_from(">HH", data, offset + 2)
        found = {}
        for i in range(count):
            platform, _encoding, _lang, name_id, size, start = struct.unpack_from(">HHHHHH", data, offset + 6 + 12 * i)
            if platform == 3 and name_id in (1, 4) and name_id not in found:
                raw = data[offset + strings + start:offset + strings + start + size]
                found[name_id] = raw.decode("utf-16-be", errors="ignore").strip()
    except struct.error:
        return None
    name = found.get(4) or found.get(1)
    return name if name and len(name) < 120 and name.isprintable() else None


def _install_font(data):
    """Instala la fuente para el usuario de Windows actual. True si la instaló ahora (False si ya estaba o no se pudo)."""
    import hashlib
    import winreg

    tables = _sfnt_tables(data)
    name = _font_name(data, tables) if tables else None
    if not name:
        return False
    folder = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
    extension = ".otf" if data[:4] == b"OTTO" else ".ttf"
    target = folder / f"{FONT_PREFIX}{hashlib.sha256(data).hexdigest()[:16]}{extension}"
    if target.exists():
        return False
    folder.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0,
                        winreg.KEY_SET_VALUE) as key:
        kind = "OpenType" if extension == ".otf" else "TrueType"
        winreg.SetValueEx(key, f"{name} ({kind})", 0, winreg.REG_SZ, str(target))
    return True


def install_embedded_fonts(source):
    """Instala las fuentes incrustadas en `source` (.pptx/.ppsx/.potx/.odp…). Devuelve cuántas instaló ahora."""
    if os.name != "nt":
        return 0
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError):
        return 0  # .ppt/.pps antiguos (no ZIP): no traen fuentes en este formato
    installed = 0
    with archive:
        members = [m for m in archive.infolist() if m.file_size <= MAX_FONT_BYTES and (
            (m.filename.lower().startswith("ppt/fonts/") and m.filename.lower().endswith(".fntdata"))
            or (m.filename.lower().startswith("fonts/") and m.filename.lower().endswith((".ttf", ".otf")))
        )][:MAX_EMBEDDED_FONTS]
        for member in members:
            data = archive.read(member)
            font = _eot_to_sfnt(data) if member.filename.lower().endswith(".fntdata") else data
            try:
                installed += bool(font and _install_font(font))
            except OSError:
                continue
    return installed


def prepare_material(upload, client_duration=0):
    """Valida, mide y (si hace falta) convierte `upload`. Devuelve (PreparedMaterial, carpeta temporal a borrar)."""
    extension = material_extension(upload.name)
    if extension not in VIDEO_EXTENSIONS | PRESENTATION_EXTENSIONS:
        raise UploadRejected("Tipo de archivo no permitido. Sube un video o una presentación (PowerPoint, Impress, Keynote o PDF).")
    max_bytes = settings.MATERIAL_MAX_BYTES
    if upload.size > max_bytes:
        raise UploadRejected(f"El archivo supera el máximo de {max_bytes // (1024 * 1024)} MB.")
    if upload.size == 0:
        raise UploadRejected("El archivo está vacío.")

    workdir = Path(tempfile.mkdtemp(prefix="material-"))
    try:
        source = workdir / f"original{extension}"
        with source.open("wb") as out:
            for chunk in upload.chunks():
                out.write(chunk)
        if extension in VIDEO_EXTENSIONS:
            return _video(source, extension, client_duration, workdir), workdir
        return _presentation(source, extension, workdir), workdir
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
