"""Vuelve a generar la vista de las presentaciones ya subidas (el original no se toca).

Útil después de instalar fuentes o actualizar LibreOffice:
    .\\venv\\Scripts\\python.exe manage.py regenerate_material_previews [--evaluation <id>]
"""

import shutil
import tempfile
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand

from common.media_convert import _pdf_pages, presentation_preview
from common.uploads import UploadRejected
from questions.models import EvaluationMaterial


class Command(BaseCommand):
    help = "Regenera la vista (PDF) de las presentaciones de PowerPoint/Impress/Keynote ya subidas."

    def add_arguments(self, parser):
        parser.add_argument("--evaluation", type=int, help="Solo el material de esta evaluación.")

    def handle(self, *args, evaluation=None, **options):
        materials = EvaluationMaterial.objects.filter(kind=EvaluationMaterial.Kind.DOCUMENT)
        if evaluation:
            materials = materials.filter(evaluation_id=evaluation)
        done = 0
        for material in materials:
            if Path(material.file.name).suffix.lower() == ".pdf":
                continue  # un PDF se muestra tal cual, no tiene vista aparte
            workdir = Path(tempfile.mkdtemp(prefix="vista-"))
            try:
                source = workdir / f"original{Path(material.file.name).suffix.lower()}"
                shutil.copyfile(material.file.path, source)
                pdf = presentation_preview(source, workdir)
                pages = _pdf_pages(pdf)
                old = material.preview.name if material.preview else None
                with pdf.open("rb") as handle:
                    material.preview.save("vista.pdf", File(handle), save=False)
                material.preview_content_type = "application/pdf"
                material.page_count = pages
                material.save(update_fields=["preview", "preview_content_type", "page_count"])
                if old:
                    material.preview.storage.delete(old)
                done += 1
                self.stdout.write(f"{material.pk} «{material.title}»: {pages} páginas")
            except UploadRejected as exc:
                self.stderr.write(f"{material.pk} «{material.title}»: {exc}")
            finally:
                shutil.rmtree(workdir, ignore_errors=True)
        self.stdout.write(self.style.SUCCESS(f"Vistas regeneradas: {done}"))
