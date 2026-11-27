import calendar
import os
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def end_of_month(day=None):
    """Kept for the historical migration that first added the automatic closing date."""
    day = day or timezone.localdate()
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


# Date checks use the local day (timezone.localdate), so an evaluation stays answerable through its whole closing day.
class EvaluationQuerySet(models.QuerySet):
    def available(self):
        """The evaluations a collaborator can answer today: programmed, open and not past their closing day.
        A just-created evaluation has no closing date, monthly limit or program_started_at, so it stays hidden until
        the boss programs it (programming always sets closes_on and monthly_limit; reprogramming sets program_started_at)."""
        today = timezone.localdate()
        programmed = (
            models.Q(program_started_at__isnull=False)
            | models.Q(closes_on__isnull=False)
            | models.Q(monthly_limit__isnull=False)
        )
        return self.filter(programmed, is_available=True).filter(models.Q(closes_on__isnull=True) | models.Q(closes_on__gte=today))


class Evaluation(models.Model):
    """An independent evaluation (a named form). The boss can keep one or several open at once.

    Its categories and questions belong only to it: adding a category here never changes another evaluation.
    It can be answered until the end of its closing day (`closes_on`); after that it closes automatically.
    """

    class RatingType(models.TextChoices):
        QUANTITATIVE = "quantitative", _("Quantitative")
        QUANTITATIVE_10 = "quantitative_10", _("Quantitative 1 to 10")
        DESCRIPTIVE = "descriptive", _("Descriptive")
        DESCRIPTIVE_PERFORMANCE = "descriptive_performance", _("Performance or compliance")
        DESCRIPTIVE_SERVICE = "descriptive_service", _("Service quality")
        DESCRIPTIVE_EQUIPMENT = "descriptive_equipment", _("Biomedical equipment condition")
        DESCRIPTIVE_RISK = "descriptive_risk", _("Clinical or technical risk")
        DESCRIPTIVE_COMPLIANCE = "descriptive_compliance", _("Requirements compliance")

    class Kind(models.TextChoices):
        # Grupal: cada colaborador evalúa a varias personas de su área (monthly_limit, manual o aleatoria).
        GROUP = "group", _("Group")
        # Individual: autoevaluación; cada colaborador se evalúa a sí mismo una vez.
        SELF = "self", _("Self-evaluation")

    name = models.CharField(_("Name"), max_length=150)
    kind = models.CharField(_("Kind"), max_length=8, choices=Kind.choices, default=Kind.GROUP)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_evaluations",
        verbose_name=_("Created by"),
    )
    # Una escala fija (RatingType) o una creada por un usuario: "custom_<id de RatingScale>" (ver rating_scores).
    rating_type = models.CharField(_("Rating type"), max_length=24, default=RatingType.QUANTITATIVE)
    is_available = models.BooleanField(_("Available"), default=True)
    closes_on = models.DateField(_("Closing date"), null=True, blank=True)
    # areas: None means every area. personal_ids: empty list means everyone in the allowed areas.
    areas = models.JSONField(_("Areas to evaluate"), null=True, blank=True, default=None)
    personal_ids = models.JSONField(_("Staff to evaluate"), default=list, blank=True)
    # Per-evaluation quota; None falls back to the global EvaluationSetting (see limits.monthly_limit).
    monthly_limit = models.PositiveSmallIntegerField(_("Monthly limit"), null=True, blank=True, default=None)
    # Collaborators (evaluators) enabled for this evaluation. Empty list means every collaborator of the allowed areas.
    # Independent from the selection mode below.
    evaluator_ids = models.JSONField(_("Evaluators"), default=list, blank=True)
    # How collaborators pick who they evaluate: False = they choose themselves, True = the system assigns them
    # monthly_limit random people of their area (see limits.assigned_personal).
    random_selection = models.BooleanField(_("Random selection"), default=False)
    # Set when the boss reprograms it (new closing date, areas, people or reopening): a new round starts
    # and the collaborators can score again, even in the same month.
    program_started_at = models.DateTimeField(_("Program started"), null=True, blank=True)
    # Base form this evaluation was programmed from (None = an original form created by the boss).
    # Lets "Programar evaluación" list only the originals instead of every programmed copy.
    source = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="programs",
        verbose_name=_("Programmed from"),
    )
    created_at = models.DateTimeField(_("Created"), auto_now_add=True)

    objects = EvaluationQuerySet.as_manager()

    @property
    def is_expired(self):
        return self.closes_on is not None and self.closes_on < timezone.localdate()

    @property
    def status(self):
        """Available for answers, or closed manually/by reaching its closing date."""
        return "available" if self.is_available and not self.is_expired else "closed"

    class Meta:
        verbose_name = _("Evaluation")
        verbose_name_plural = _("Evaluations")
        ordering = ["id"]

    def __str__(self):
        return self.name


class Category(models.Model):
    """A group of criteria of an evaluation. The boss creates them from the app."""

    # PROTECT: history must survive, so views deactivate (is_active) instead of deleting categories that have scores.
    evaluation = models.ForeignKey(Evaluation, on_delete=models.PROTECT, related_name="categories")
    # `code` is unique across ALL evaluations (not per evaluation); Question stores this code as plain text, not as an FK.
    code = models.SlugField(_("Code"), max_length=50, unique=True)
    name = models.CharField(_("Name"), max_length=100)
    order = models.PositiveIntegerField(_("Order"), default=0)
    is_active = models.BooleanField(_("Active"), default=True)

    class Meta:
        verbose_name = _("Category")
        verbose_name_plural = _("Categories")
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Criterion(models.Model):
    """A question of the form, scored from 1 to 5 by default. Belongs to a category."""

    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="criteria")
    code = models.CharField(_("Code"), max_length=50, unique=True)
    name = models.TextField(_("Question"))
    order = models.PositiveIntegerField(_("Order"), default=0)
    is_active = models.BooleanField(_("Active"), default=True)

    class Meta:
        verbose_name = _("Criterion")
        verbose_name_plural = _("Criteria")
        ordering = ["order", "id"]

    def __str__(self):
        return self.name[:60]

    @classmethod
    def active(cls, evaluation):
        """The criteria that make up the form of `evaluation` today (active, in an active category)."""
        return cls.objects.filter(
            is_active=True, category__is_active=True, category__evaluation=evaluation
        ).select_related("category")


class Question(models.Model):
    """One score (0-10) given by a collaborator to a staff member for a single criterion."""

    evaluation = models.ForeignKey(Evaluation, on_delete=models.PROTECT, related_name="questions")
    collaborator = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="questions_given",
        verbose_name=_("Collaborator"),
    )
    personal = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="questions_received",
        verbose_name=_("Staff member"),
    )
    # Denormalized: the area of the scored person when the answer was sent, so later area changes do not rewrite history.
    # `category` / `criterion` hold Category.code / Criterion.code strings (no FK), kept even if renamed or deactivated.
    area = models.CharField(_("Area"), max_length=100)
    category = models.CharField(_("Category"), null=True, blank=True, max_length=50)
    criterion = models.CharField(_("Criterion"), null=True, blank=True, max_length=50)
    # The valid range depends on Evaluation.rating_type (checked in serializers). 0 only exists in the compliance scale
    # and means "does not apply": averages exclude score=0.
    score = models.PositiveSmallIntegerField(
        _("Score"),
        validators=[MinValueValidator(0), MaxValueValidator(10)],
    )
    created_at = models.DateTimeField(_("Date"), auto_now_add=True)
    # Set when the evaluation is sent: it counts right away (the final score is the average of the
    # scores; the boss only consults them and never writes a score).
    reviewed_by = models.ForeignKey(
        "users.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="questions_reviewed",
        verbose_name=_("Reviewed by"),
    )
    reviewed_at = models.DateTimeField(_("Reviewed at"), null=True, blank=True)
    # NOTE: created_at is declared twice in this model (see "Date" above); this second declaration overrides the first.
    created_at = models.DateTimeField(_("Created at"),auto_now_add=True)
    updated_at = models.DateTimeField(_("Updated at"),auto_now=True)

    class Meta:
        verbose_name = _("Question")
        verbose_name_plural = _("Questions")

    def __str__(self):
        return f"{self.criterion}: {self.score}"


class RatingScale(models.Model):
    """Tipo de calificación creado desde la app ("Tipos de calificación").

    `options` = lista ordenada de menor a mayor: [{"score": 1, "label": "Malo"}, …]; con "No aplica",
    además {"score": 0, "label": "No aplica"} (0 no entra en los promedios). Las evaluaciones la usan con
    rating_type = "custom_<id>". Una escala usada por alguna evaluación no se borra: se desactiva.
    """

    MIN_LEVELS = 2
    MAX_LEVELS = 10  # Question.score admite hasta 10
    PREFIX = "custom_"

    name = models.CharField(_("Name"), max_length=100, unique=True)
    options = models.JSONField(_("Options"), default=list)
    is_active = models.BooleanField(_("Active"), default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="rating_scales",
    )
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Rating scale")
        verbose_name_plural = _("Rating scales")

    def __str__(self):
        return self.name

    @property
    def key(self):
        return f"{self.PREFIX}{self.pk}"

    @classmethod
    def from_key(cls, rating_type):
        if not str(rating_type).startswith(cls.PREFIX):
            return None
        pk = str(rating_type)[len(cls.PREFIX):]
        return cls.objects.filter(pk=int(pk)).first() if pk.isdigit() else None


# Escalas fijas. La de equipos biomédicos ya no se ofrece para evaluaciones nuevas, pero se conserva para el historial.
BUILTIN_SCORES = {
    Evaluation.RatingType.QUANTITATIVE: set(range(1, 6)),
    Evaluation.RatingType.QUANTITATIVE_10: set(range(1, 11)),
    Evaluation.RatingType.DESCRIPTIVE: set(range(1, 6)),
    Evaluation.RatingType.DESCRIPTIVE_PERFORMANCE: set(range(1, 6)),
    Evaluation.RatingType.DESCRIPTIVE_SERVICE: set(range(1, 6)),
    Evaluation.RatingType.DESCRIPTIVE_EQUIPMENT: set(range(1, 6)),
    Evaluation.RatingType.DESCRIPTIVE_RISK: set(range(1, 6)),
    Evaluation.RatingType.DESCRIPTIVE_COMPLIANCE: {0, 1, 2, 3},
}
RETIRED_RATING_TYPES = {Evaluation.RatingType.DESCRIPTIVE_EQUIPMENT}


def rating_scores(rating_type):
    """Puntajes válidos de una escala (fija o creada), o None si no existe."""
    if rating_type in BUILTIN_SCORES:
        return BUILTIN_SCORES[rating_type]
    scale = RatingScale.from_key(rating_type)
    return {option["score"] for option in scale.options} if scale else None


def selectable_rating_type(rating_type):
    """¿Se puede elegir para una evaluación nueva? Fijas vigentes o creadas y activas."""
    if rating_type in BUILTIN_SCORES:
        return rating_type not in RETIRED_RATING_TYPES
    scale = RatingScale.from_key(rating_type)
    return bool(scale and scale.is_active)


def material_upload_to(instance, filename):
    """Nombre aleatorio en disco: el nombre original (que escribe el usuario) nunca forma parte de la ruta."""
    return f"materials/{instance.evaluation_id}/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


class EvaluationMaterial(models.Model):
    """Video o presentación (PDF) que el colaborador debe ver completo antes de responder la evaluación.

    Los archivos no se publican en una URL abierta: se descargan solo por la API (material_views.MaterialFileView),
    con sesión y si la evaluación le corresponde al usuario.
    `duration_seconds` (video) y `page_count` (PDF) los mide el navegador del jefe al subirlo; el backend los usa
    para rechazar un "terminé" que llegue antes de lo que dura el material.
    """

    class Kind(models.TextChoices):
        VIDEO = "video", _("Video")
        DOCUMENT = "document", _("Presentation")

    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="materials")
    kind = models.CharField(_("Kind"), max_length=10, choices=Kind.choices)
    title = models.CharField(_("Title"), max_length=150)
    # El archivo ORIGINAL que subió el jefe, con su formato y extensión (.pptx, .ppt, .odp, .avi, .mp4…).
    file = models.FileField(_("File"), upload_to=material_upload_to, max_length=255)
    content_type = models.CharField(_("Content type"), max_length=100)
    original_name = models.CharField(_("Original name"), max_length=255, blank=True)
    size = models.PositiveBigIntegerField(_("Size"), default=0)
    # Copia SOLO para mostrar en el navegador, cuando el original no se puede ver ahí (PowerPoint/Impress/Keynote ->
    # vista en PDF; AVI/WMV/HEVC… -> MP4). Vacía si el original ya se ve tal cual. No reemplaza al original.
    preview = models.FileField(_("Preview"), upload_to=material_upload_to, max_length=255, blank=True)
    preview_content_type = models.CharField(_("Preview content type"), max_length=100, blank=True)
    duration_seconds = models.PositiveIntegerField(_("Duration (seconds)"), default=0)
    page_count = models.PositiveIntegerField(_("Pages"), default=0)
    order = models.PositiveIntegerField(_("Order"), default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="uploaded_materials",
    )
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("Evaluation material")
        verbose_name_plural = _("Evaluation materials")
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class MaterialProgress(models.Model):
    """Cuándo abrió y cuándo terminó de ver un usuario un material (una fila por usuario y material)."""

    material = models.ForeignKey(EvaluationMaterial, on_delete=models.CASCADE, related_name="progress")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="material_progress")
    opened_at = models.DateTimeField(_("Opened at"), default=timezone.now)
    completed_at = models.DateTimeField(_("Completed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("Material progress")
        verbose_name_plural = _("Material progress")
        constraints = [models.UniqueConstraint(fields=["material", "user"], name="material_progress_once")]


def pending_materials(user, evaluation):
    """Materiales de `evaluation` que `user` todavía no terminó de ver."""
    done = MaterialProgress.objects.filter(user=user, completed_at__isnull=False).values("material")
    return evaluation.materials.exclude(pk__in=done)


class EvaluationSetting(models.Model):
    """Single row: how many colleagues each collaborator can score per month (set by the boss)."""

    DEFAULT_MONTHLY_LIMIT = 3
    MAX_MONTHLY_LIMIT = 30

    monthly_limit = models.PositiveSmallIntegerField(_("Monthly limit"), default=DEFAULT_MONTHLY_LIMIT)

    class Meta:
        verbose_name = _("Evaluation setting")
        verbose_name_plural = _("Evaluation settings")

    @classmethod
    def current(cls):
        """Get-or-create the singleton row (pk=1); do not create other rows."""
        return cls.objects.get_or_create(pk=1)[0]
