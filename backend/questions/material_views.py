"""Material de apoyo de las evaluaciones: videos y presentaciones (PDF) que el colaborador ve antes de responder.

- El jefe sube el material a una evaluación programada suya (POST multipart) y puede quitarlo.
- El colaborador lo lista, lo descarga por la API (nunca por una URL pública) y avisa cuando terminó de verlo.
- Mientras quede material sin terminar, el backend rechaza sus respuestas (QuestionCreateSerializer.validate).

"Terminó de verlo" no depende solo del navegador: el servidor anota cuándo el usuario abrió el archivo y rechaza el
aviso si llega antes de lo que dura el video o de un mínimo de segundos por página de la presentación.
"""

import re
import shutil
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

from asgiref.sync import sync_to_async
from django.core.files import File
from django.db.models import Max
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.mixins import AuditLogMixin
from common.media_convert import prepare_material
from common.permissions import MANAGER_ROLES, IsBossOrSuperAdmin, owned_by
from common.uploads import UploadRejected

from .models import Evaluation, EvaluationMaterial, MaterialProgress

MAX_MATERIALS = 10
# Lo mínimo que debe pasar entre abrir y terminar: el 90 % del video, o 2 segundos por página del PDF.
VIDEO_MIN_RATIO = 0.9
SECONDS_PER_PAGE = 2
TOO_EARLY = "Termina de ver el material completo antes de continuar."
RANGE = re.compile(r"bytes=(\d*)-(\d*)")
CHUNK = 512 * 1024
MAX_RANGE = 8 * 1024 * 1024


def can_view(user, evaluation):
    """Jefes y superadmins ven todo. Un participante, solo el material de una evaluación abierta que le corresponde
    (mismas reglas que la lista de evaluaciones del colaborador en EvaluationsView)."""
    if user.role in MANAGER_ROLES:
        return True
    if not user.area or not Evaluation.objects.available().filter(pk=evaluation.pk).exists():
        return False
    if evaluation.areas is not None and user.area not in evaluation.areas:
        return False
    return not evaluation.evaluator_ids or user.pk in evaluation.evaluator_ids


def material_data(material, user):
    progress = next((p for p in material.progress.all() if p.user_id == user.pk), None)
    return {
        "id": material.pk,
        "title": material.title,
        "kind": material.kind,
        "size": material.size,
        "duration_seconds": material.duration_seconds,
        "page_count": material.page_count,
        "order": material.order,
        # Formato del archivo original (se conserva tal cual): ".pptx", ".odp", ".avi", ".pdf"…
        "extension": Path(material.file.name).suffix.lower(),
        "original_name": material.original_name or Path(material.file.name).name,
        # Lo que muestra el visor (la vista previa si existe; si no, el original).
        "url": f"/questions/materials/{material.pk}/file/",
        # Descarga del original con su extensión (solo jefes y superadmin).
        "original_url": f"/questions/materials/{material.pk}/original/" if user.role in MANAGER_ROLES else None,
        "completed": bool(progress and progress.completed_at),
    }


def _positive_int(raw):
    return int(raw) if str(raw or "").isdigit() and int(raw) > 0 else 0


class EvaluationMaterialsView(AuditLogMixin, APIView):
    """GET/POST /questions/evaluations/<id>/materials/: lista el material (con el avance del usuario) o sube uno."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def get(self, request, pk):
        evaluation = Evaluation.objects.filter(pk=pk).first()
        if evaluation is None or not can_view(request.user, evaluation):
            return Response(status=status.HTTP_404_NOT_FOUND)
        materials = evaluation.materials.prefetch_related("progress")
        return Response([material_data(m, request.user) for m in materials])

    def post(self, request, pk):
        if request.user.role not in MANAGER_ROLES:
            return Response(status=status.HTTP_403_FORBIDDEN)
        evaluation = Evaluation.objects.filter(pk=pk, **owned_by(request.user)).first()
        if evaluation is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if evaluation.status == "closed":
            return Response({"detail": "La evaluación está cerrada: no se puede agregar material."},
                            status=status.HTTP_400_BAD_REQUEST)
        if evaluation.materials.count() >= MAX_MATERIALS:
            return Response({"file": [f"Máximo {MAX_MATERIALS} archivos por evaluación."]},
                            status=status.HTTP_400_BAD_REQUEST)
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"file": ["Selecciona un archivo."]}, status=status.HTTP_400_BAD_REQUEST)
        # Se valida, se mide (duración / páginas en el servidor) y se convierte si el navegador no lo reproduce.
        # La duración que mide el navegador solo se usa si el servidor no tiene ffmpeg.
        try:
            prepared, workdir = prepare_material(upload, client_duration=_positive_int(request.data.get("duration_seconds")))
        except UploadRejected as exc:
            return Response({"file": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

        material = None
        try:
            title = " ".join(str(request.data.get("title") or upload.name.rsplit(".", 1)[0]).split())[:150] or "Material"
            material = EvaluationMaterial(
                evaluation=evaluation,
                kind=prepared.kind,
                title=title,
                original_name=Path(upload.name).name[:255],
                content_type=prepared.content_type,
                size=prepared.original.stat().st_size,
                preview_content_type=prepared.preview_content_type,
                duration_seconds=prepared.duration_seconds,
                page_count=prepared.page_count,
                order=(evaluation.materials.aggregate(m=Max("order"))["m"] or 0) + 1,
                uploaded_by=request.user,
            )
            # El original se guarda con SU extensión; la vista previa (si hizo falta) va aparte.
            with prepared.original.open("rb") as handle:
                material.file.save(f"material{prepared.extension}", File(handle), save=False)
            if prepared.preview:
                with prepared.preview.open("rb") as handle:
                    material.preview.save(f"vista{prepared.preview_extension}", File(handle), save=False)
            material.save()
        except Exception:
            # Si algo falla a mitad, no quedan archivos huérfanos en disco.
            if material is not None:
                for field in (material.file, material.preview):
                    if field:
                        field.delete(save=False)
            raise
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        data = material_data(material, request.user)
        data["converted"] = prepared.converted
        return Response(data, status=status.HTTP_201_CREATED)


class MaterialDetailView(AuditLogMixin, APIView):
    """DELETE /questions/materials/<id>/: el jefe dueño de la evaluación quita un material (y su archivo)."""

    permission_classes = [IsBossOrSuperAdmin]

    def delete(self, request, pk):
        material = EvaluationMaterial.objects.filter(pk=pk, **owned_by(request.user, "evaluation__created_by")).first()
        if material is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if material.evaluation.status == "closed":
            return Response({"detail": "La evaluación está cerrada: no se puede quitar material."},
                            status=status.HTTP_400_BAD_REQUEST)
        delete_material_files(material)
        material.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def delete_material_files(material):
    """Borra del disco el original y la vista previa de un material."""
    material.file.delete(save=False)
    if material.preview:
        material.preview.delete(save=False)


async def _stream(path, start, length):
    """Entrega el archivo por bloques. Es asíncrono a propósito: con daphne (ASGI), Django carga ENTERO en memoria un
    iterador síncrono antes de enviarlo; con decenas de personas viendo un video de cientos de MB eso agota la RAM.

    El archivo se abre aquí (no en la vista) y se cierra en `finally` sin `await`: si la persona cierra la pestaña a
    mitad del video la tarea se cancela, y un cierre que también esperara podría no llegar a ejecutarse, dejando el
    archivo abierto (en Windows, además, ya no se podría borrar ese material)."""
    handle = await sync_to_async(open, thread_sensitive=False)(path, "rb")
    try:
        handle.seek(start)
        read = sync_to_async(handle.read, thread_sensitive=False)
        while length > 0:
            chunk = await read(min(CHUNK, length))
            if not chunk:
                break
            length -= len(chunk)
            yield chunk
    finally:
        handle.close()


class MaterialFileView(APIView):
    """GET /questions/materials/<id>/file/: entrega el archivo (con Range, para que el video se reproduzca por partes).

    La primera descarga de cada usuario queda anotada como `opened_at`: desde ahí se mide el tiempo de visualización.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        material = EvaluationMaterial.objects.select_related("evaluation").filter(pk=pk).first()
        if material is None or not can_view(request.user, material.evaluation):
            return Response(status=status.HTTP_404_NOT_FOUND)
        MaterialProgress.objects.get_or_create(material=material, user=request.user)
        # El visor muestra la vista previa si existe (PowerPoint -> diapositivas, AVI -> MP4); si no, el original.
        if material.preview:
            return _serve(request, material.preview, material.preview_content_type, "inline")
        return _serve(request, material.file, material.content_type, "inline")


class MaterialOriginalView(APIView):
    """GET /questions/materials/<id>/original/: descarga el archivo ORIGINAL con su extensión (.pptx, .avi…).

    Solo jefes y superadmin: el colaborador ve el material en el visor de la app.
    """

    permission_classes = [IsBossOrSuperAdmin]

    def get(self, request, pk):
        material = EvaluationMaterial.objects.filter(pk=pk).first()
        if material is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        name = material.original_name or Path(material.file.name).name
        # filename* (RFC 5987): conserva tildes y espacios del nombre original.
        disposition = f"attachment; filename*=UTF-8''{quote(name)}"
        return _serve(request, material.file, material.content_type, disposition)


def _serve(request, field, content_type, disposition):
    """Entrega `field` por bloques, con soporte de Range (el reproductor de video pide el archivo por partes)."""
    size = field.size
    match = RANGE.fullmatch(request.headers.get("Range", "").strip())
    if match and (match[1] or match[2]):
        if match[1]:
            start = int(match[1])
            # "bytes=N-" (lo que pide el reproductor): se entrega un tramo acotado y el navegador pide el siguiente,
            # así una conexión no queda ocupada con el video entero si la persona pausa o cierra.
            end = min(int(match[2]) if match[2] else start + MAX_RANGE - 1, size - 1)
        else:  # "bytes=-N": los últimos N bytes
            start, end = max(0, size - int(match[2])), size - 1
        if start > end:
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response
        response = StreamingHttpResponse(_stream(field.path, start, end - start + 1), status=206,
                                         content_type=content_type)
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
        response["Content-Length"] = str(end - start + 1)
    else:
        response = StreamingHttpResponse(_stream(field.path, 0, size), content_type=content_type)
        response["Content-Length"] = str(size)
    response["Accept-Ranges"] = "bytes"
    response["Content-Disposition"] = disposition
    response["X-Content-Type-Options"] = "nosniff"
    return response


class MaterialCompleteView(AuditLogMixin, APIView):
    """POST /questions/materials/<id>/complete/: el usuario terminó de ver el material."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        material = EvaluationMaterial.objects.select_related("evaluation").filter(pk=pk).first()
        if material is None or not can_view(request.user, material.evaluation):
            return Response(status=status.HTTP_404_NOT_FOUND)
        progress = MaterialProgress.objects.filter(material=material, user=request.user).first()
        if progress is None:
            return Response({"detail": TOO_EARLY}, status=status.HTTP_400_BAD_REQUEST)
        if progress.completed_at is None:
            if material.kind == EvaluationMaterial.Kind.VIDEO:
                minimum = material.duration_seconds * VIDEO_MIN_RATIO
            else:
                minimum = material.page_count * SECONDS_PER_PAGE
            if timezone.now() - progress.opened_at < timedelta(seconds=minimum):
                return Response({"detail": TOO_EARLY}, status=status.HTTP_400_BAD_REQUEST)
            progress.completed_at = timezone.now()
            progress.save(update_fields=["completed_at"])
        return Response({"id": material.pk, "completed": True})
