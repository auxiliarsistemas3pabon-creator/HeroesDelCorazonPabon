import io
import shutil
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from pypdf import PdfWriter
from rest_framework.test import APITestCase

from common import media_convert
from users.models import User

from ..models import Evaluation, EvaluationMaterial, MaterialProgress
from .helpers import CRITERIA, create_user


def make_pdf(pages):
    writer, out = PdfWriter(), io.BytesIO()
    for _ in range(pages):
        writer.add_blank_page(width=842, height=595)
    writer.write(out)
    return out.getvalue()


PDF = make_pdf(3)
MP4 = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 4


class EvaluationMaterialTests(APITestCase):
    """Flujo del material sin programas de conversión (como un servidor sin ffmpeg ni LibreOffice)."""

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        # Sin ffmpeg/LibreOffice: solo MP4/WebM (duración del navegador) y PDF. Así la prueba no depende del equipo.
        for target in ("common.media_convert._tool", "common.media_convert._soffice"):
            patcher = mock.patch(target, return_value=None)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.boss = create_user("material.boss", User.Role.BOSS)
        self.me = create_user("material.me", User.Role.COLLABORATOR)
        self.outsider = create_user("material.outsider", User.Role.COLLABORATOR, area="Cardiology")
        # La evaluación sembrada (con los CRITERIA) se usa como autoevaluación programada por el jefe.
        self.evaluation = Evaluation.objects.get(categories__criteria__code=CRITERIA[0])
        Evaluation.objects.filter(pk=self.evaluation.pk).update(
            kind=Evaluation.Kind.SELF, monthly_limit=1, created_by=self.boss, areas=["Emergency"],
        )
        self.url = f"/api/v1/questions/evaluations/{self.evaluation.pk}/materials/"

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def upload(self, name, content, **extra):
        self.client.force_authenticate(self.boss)
        return self.client.post(self.url, {"file": SimpleUploadedFile(name, content), **extra}, format="multipart")

    def answer(self):
        self.client.force_authenticate(self.me)
        body = {"evaluation": self.evaluation.pk, "personal": self.me.pk,
                "answers": [{"criterion": c, "score": 4} for c in CRITERIA]}
        return self.client.post("/api/v1/questions/", body, format="json")

    def watched(self, material, seconds):
        MaterialProgress.objects.filter(material_id=material, user=self.me).update(
            opened_at=timezone.now() - timedelta(seconds=seconds))

    def test_boss_uploads_only_real_videos_and_pdfs(self):
        created = self.upload("guia.pdf", PDF, page_count=99)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["page_count"], 3)  # las páginas las cuenta el servidor, no el navegador
        self.assertEqual(self.upload("clase.mp4", MP4, duration_seconds=60).status_code, 201)
        self.assertEqual(self.upload("falso.mp4", PDF, duration_seconds=60).status_code, 400)  # contenido no es MP4
        self.assertEqual(self.upload("virus.exe", MP4).status_code, 400)
        self.assertEqual(self.upload("sin_duracion.mp4", MP4).status_code, 400)
        self.assertEqual(self.upload("dañado.pdf", b"%PDF-1.4\n" + b"x" * 200).status_code, 400)
        # Sin ffmpeg/LibreOffice no se aceptan formatos que habría que convertir.
        self.assertEqual(self.upload("clase.avi", b"RIFF" + b"x" * 200).status_code, 400)
        self.assertEqual(self.upload("diapositivas.pptx", b"PK\x03\x04" + b"x" * 200).status_code, 400)
        self.assertEqual(EvaluationMaterial.objects.filter(evaluation=self.evaluation).count(), 2)

        self.client.force_authenticate(self.me)  # un colaborador no sube material
        response = self.client.post(self.url, {"file": SimpleUploadedFile("a.pdf", PDF), "page_count": 1}, format="multipart")
        self.assertEqual(response.status_code, 403)

    def test_collaborator_must_finish_every_material_before_answering(self):
        pdf = self.upload("guia.pdf", PDF, page_count=3).data["id"]
        video = self.upload("clase.mp4", MP4, duration_seconds=60).data["id"]

        self.client.force_authenticate(self.me)
        listing = self.client.get(self.url).data
        self.assertEqual([(m["kind"], m["completed"]) for m in listing], [("document", False), ("video", False)])
        self.assertEqual(self.answer().status_code, 400)  # bloqueado: falta el material

        complete = lambda pk: self.client.post(f"/api/v1/questions/materials/{pk}/complete/")  # noqa: E731
        self.assertEqual(complete(pdf).status_code, 400)  # sin abrirlo
        file = self.client.get(f"/api/v1/questions/materials/{pdf}/file/")
        self.assertEqual((file.status_code, file["Content-Type"], b"".join(file)), (200, "application/pdf", PDF))
        self.assertEqual(complete(pdf).status_code, 400)  # recién abierto: 3 páginas piden al menos 6 s
        self.watched(pdf, 10)
        self.assertEqual(complete(pdf).status_code, 200)

        # El video se pide por partes (Range).
        part = self.client.get(f"/api/v1/questions/materials/{video}/file/", HTTP_RANGE="bytes=10-19")
        self.assertEqual((part.status_code, part["Content-Range"]), (206, f"bytes 10-19/{len(MP4)}"))
        self.assertEqual(b"".join(part), MP4[10:20])
        self.watched(video, 30)  # la mitad de 60 s
        self.assertEqual(complete(video).status_code, 400)
        self.assertEqual(self.answer().status_code, 400)
        self.watched(video, 60)
        self.assertEqual(complete(video).status_code, 200)

        self.assertTrue(all(m["completed"] for m in self.client.get(self.url).data))
        self.assertEqual(self.answer().status_code, 201)

    def test_open_ended_range_is_capped_and_file_is_released(self):
        video = self.upload("clase.mp4", MP4, duration_seconds=60).data["id"]
        self.client.force_authenticate(self.me)
        with mock.patch("questions.material_views.MAX_RANGE", 100):
            part = self.client.get(f"/api/v1/questions/materials/{video}/file/", HTTP_RANGE="bytes=0-")
            self.assertEqual((part.status_code, part["Content-Range"]), (206, f"bytes 0-99/{len(MP4)}"))
            self.assertEqual(b"".join(part), MP4[:100])
        # El archivo quedó cerrado: se puede borrar (en Windows fallaría si siguiera abierto).
        material = EvaluationMaterial.objects.get(pk=video)
        Path(material.file.path).unlink()

    def test_other_areas_cannot_see_the_material(self):
        pdf = self.upload("guia.pdf", PDF, page_count=1).data["id"]
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/questions/materials/{pdf}/file/").status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(f"/api/v1/questions/materials/{pdf}/file/").status_code, 401)

    def test_without_material_the_evaluation_is_answered_as_before(self):
        self.assertEqual(self.answer().status_code, 201)

    def test_boss_removes_a_material_and_its_file(self):
        created = self.upload("guia.pdf", PDF, page_count=1).data
        material = EvaluationMaterial.objects.get(pk=created["id"])
        storage, name = material.file.storage, material.file.name
        self.assertTrue(storage.exists(name))
        self.client.force_authenticate(self.boss)
        self.assertEqual(self.client.delete(f"/api/v1/questions/materials/{material.pk}/").status_code, 204)
        self.assertFalse(storage.exists(name))
        self.assertFalse(EvaluationMaterial.objects.filter(pk=material.pk).exists())


FFMPEG = media_convert._tool("ffmpeg")
SOFFICE = media_convert._soffice()


class MaterialConversionTests(APITestCase):
    """Conversión real (solo si el equipo tiene ffmpeg / LibreOffice, como el servidor de la clínica)."""

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.work = Path(tempfile.mkdtemp())
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        self.boss = create_user("convert.boss", User.Role.BOSS)
        self.evaluation = Evaluation.objects.create(name="Conversión", kind=Evaluation.Kind.SELF, created_by=self.boss,
                                                    monthly_limit=1, program_started_at=timezone.now())
        self.client.force_authenticate(self.boss)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)
        shutil.rmtree(self.work, ignore_errors=True)

    def upload(self, path):
        url = f"/api/v1/questions/evaluations/{self.evaluation.pk}/materials/"
        return self.client.post(url, {"file": SimpleUploadedFile(path.name, path.read_bytes())}, format="multipart")

    def original_bytes(self, material_id):
        response = self.client.get(f"/api/v1/questions/materials/{material_id}/original/")
        self.assertEqual(response.status_code, 200)
        return response, b"".join(response)

    @unittest.skipUnless(FFMPEG, "ffmpeg no está instalado")
    def test_videos_keep_their_format_and_get_an_mp4_preview(self):
        for name, codec, content_type in (("clase.avi", ["-c:v", "mpeg4"], "video/x-msvideo"),
                                          ("clase.wmv", ["-c:v", "wmv2"], "video/x-ms-wmv"),
                                          ("iphone.mp4", ["-c:v", "libx265", "-tag:v", "hvc1"], "video/mp4")):
            source = self.work / name
            subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=25",
                            *codec, str(source)], check=True)
            response = self.upload(source)
            self.assertEqual(response.status_code, 201, name)
            self.assertEqual((response.data["converted"], response.data["duration_seconds"]), (True, 3), name)
            material = EvaluationMaterial.objects.get(pk=response.data["id"])
            # El original conserva su formato, extensión y bytes; la copia MP4 es solo para reproducir.
            self.assertEqual((Path(material.file.name).suffix, material.content_type), (Path(name).suffix, content_type))
            self.assertEqual(self.original_bytes(material.pk)[1], source.read_bytes())
            self.assertEqual((Path(material.preview.name).suffix, material.preview_content_type), (".mp4", "video/mp4"))
            self.assertEqual(self.client.get(f"/api/v1/questions/materials/{material.pk}/file/")["Content-Type"], "video/mp4")

    @unittest.skipUnless(FFMPEG, "ffmpeg no está instalado")
    def test_a_browser_ready_mp4_needs_no_preview(self):
        source = self.work / "normal.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=25",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)], check=True)
        response = self.upload(source)
        self.assertEqual((response.status_code, response.data["converted"]), (201, False))
        self.assertFalse(EvaluationMaterial.objects.get(pk=response.data["id"]).preview)

    @unittest.skipUnless(FFMPEG and SOFFICE, "LibreOffice no está instalado")
    def test_presentations_keep_their_format_and_are_shown_page_by_page(self):
        pdf = self.work / "base.pdf"
        pdf.write_bytes(make_pdf(4))
        profile = (self.work / "perfil").as_uri()
        for target in ("pptx", "odp"):
            subprocess.run([SOFFICE, f"-env:UserInstallation={profile}", "--headless", "--infilter=impress_pdf_import",
                            "--convert-to", target, "--outdir", str(self.work), str(pdf)], check=True, capture_output=True)
            source = self.work / f"base.{target}"
            response = self.upload(source)
            self.assertEqual(response.status_code, 201, target)
            self.assertEqual((response.data["kind"], response.data["page_count"], response.data["extension"]),
                             ("document", 4, f".{target}"))
            material = EvaluationMaterial.objects.get(pk=response.data["id"])
            # Se guarda el .pptx / .odp tal cual (mismos bytes, misma extensión) y se descarga con su nombre.
            self.assertEqual(Path(material.file.name).suffix, f".{target}")
            download, content = self.original_bytes(material.pk)
            self.assertEqual(content, source.read_bytes())
            self.assertIn(f"base.{target}", download["Content-Disposition"])
            # El visor recibe las diapositivas en una vista aparte, no el archivo de PowerPoint.
            self.assertEqual(self.client.get(f"/api/v1/questions/materials/{material.pk}/file/")["Content-Type"],
                             "application/pdf")

    def test_only_managers_download_the_original(self):
        with mock.patch("common.media_convert._tool", return_value=None):
            created = self.upload(self._pdf())
        collaborator = create_user("convert.colab", User.Role.COLLABORATOR)
        self.client.force_authenticate(collaborator)
        self.assertEqual(self.client.get(f"/api/v1/questions/materials/{created.data['id']}/original/").status_code, 403)

    def _pdf(self):
        path = self.work / "guia.pdf"
        path.write_bytes(make_pdf(1))
        return path
