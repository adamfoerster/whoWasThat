from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models
from django.urls import reverse
from django.utils import translation

HTTPS_ONLY = URLValidator(schemes=["https"])


class CoverMixin:
    @property
    def cover_src(self):
        """URL externa da capa; senão o arquivo enviado; senão ""."""
        if self.cover_url:
            return self.cover_url
        return self.cover_image.url if self.cover_image else ""


class TranslatedMixin:
    """Textos em EN/ES com fallback: EN -> PT; ES -> EN -> PT. PT fica no campo base."""

    FALLBACKS = {"en": ["en"], "es": ["es", "en"]}

    def localized(self, field):
        lang = (translation.get_language() or "").split("-")[0].lower()
        for code in self.FALLBACKS.get(lang, []):
            value = getattr(self, f"{field}_{code}", "") or ""
            if value.strip():
                return value
        return getattr(self, field)


class NamedTranslatedMixin(TranslatedMixin):
    @property
    def localized_name(self):
        return self.localized("name")

    @property
    def localized_description(self):
        return self.localized("description")


class Series(NamedTranslatedMixin, CoverMixin, models.Model):
    """Agrupa temporadas: cada temporada é um RealityShow com `series` e `season_number`."""

    name = models.CharField("nome", max_length=150)
    slug = models.SlugField(unique=True)
    description = models.TextField("descrição", blank=True)
    name_en = models.CharField("nome (EN)", max_length=150, blank=True)
    name_es = models.CharField("nome (ES)", max_length=150, blank=True)
    description_en = models.TextField("descrição (EN)", blank=True)
    description_es = models.TextField("descrição (ES)", blank=True)
    year = models.PositiveSmallIntegerField("ano", null=True, blank=True)
    cover_image = models.ImageField("capa", upload_to="series/", blank=True)
    cover_url = models.URLField("capa (URL)", max_length=500, blank=True, validators=[HTTPS_ONLY])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "série"
        verbose_name_plural = "séries"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shows:series_detail", args=[self.slug])


class RealityShow(NamedTranslatedMixin, CoverMixin, models.Model):
    name = models.CharField("nome", max_length=150)
    slug = models.SlugField(unique=True)
    description = models.TextField("descrição", blank=True)
    name_en = models.CharField("nome (EN)", max_length=150, blank=True)
    name_es = models.CharField("nome (ES)", max_length=150, blank=True)
    description_en = models.TextField("descrição (EN)", blank=True)
    description_es = models.TextField("descrição (ES)", blank=True)
    year = models.PositiveSmallIntegerField("ano", null=True, blank=True)
    cover_image = models.ImageField("capa", upload_to="shows/", blank=True)
    cover_url = models.URLField("capa (URL)", max_length=500, blank=True, validators=[HTTPS_ONLY])
    created_at = models.DateTimeField(auto_now_add=True)
    series = models.ForeignKey(
        Series, verbose_name="série", on_delete=models.SET_NULL, null=True, blank=True, related_name="seasons"
    )
    season_number = models.PositiveSmallIntegerField("temporada", null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["series", "season_number"], name="unique_season_per_series"),
        ]
        verbose_name = "reality show"
        verbose_name_plural = "reality shows"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shows:show_detail", args=[self.slug])

    def clean(self):
        if self.series_id and self.season_number is None:
            raise ValidationError({"season_number": "Informe a temporada quando o show pertence a uma série."})

    def participants_at(self, episode):
        """Todos os participantes, com quem está no jogo em `episode` primeiro.

        Quem sai no episódio N joga o episódio N e aparece como eliminado a partir do N+1.
        Cada participante recebe `is_out` (bool) para o template.
        """
        people = list(self.participants.select_related("eliminated_in"))
        for p in people:
            p.is_out = p.is_eliminated_at(episode)
        return sorted(people, key=lambda p: (p.is_out, p.name))


class Episode(models.Model):
    show = models.ForeignKey(RealityShow, on_delete=models.CASCADE, related_name="episodes")
    number = models.PositiveIntegerField("número")
    title = models.CharField("título", max_length=200, blank=True)
    air_date = models.DateField("data de exibição", null=True, blank=True)

    class Meta:
        ordering = ["show", "number"]
        constraints = [
            models.UniqueConstraint(fields=["show", "number"], name="unique_episode_per_show"),
        ]
        verbose_name = "episódio"

    def __str__(self):
        label = f"{self.show.name} — Ep. {self.number}"
        return f"{label}: {self.title}" if self.title else label

    def get_absolute_url(self):
        return reverse("shows:episode_detail", args=[self.show.slug, self.number])


class Participant(TranslatedMixin, models.Model):
    show = models.ForeignKey(RealityShow, on_delete=models.CASCADE, related_name="participants")
    name = models.CharField("nome", max_length=150)
    # Opcional: sem foto, o card mostra as iniciais. photo_url (externa) tem prioridade sobre o arquivo.
    photo = models.ImageField("foto", upload_to="participants/", blank=True)
    photo_url = models.URLField("foto (URL)", max_length=500, blank=True, validators=[HTTPS_ONLY])
    short_description = models.CharField("descrição curta", max_length=200)
    long_description = models.TextField("descrição longa")
    short_description_en = models.CharField("descrição curta (EN)", max_length=200, blank=True)
    short_description_es = models.CharField("descrição curta (ES)", max_length=200, blank=True)
    long_description_en = models.TextField("descrição longa (EN)", blank=True)
    long_description_es = models.TextField("descrição longa (ES)", blank=True)
    eliminated_in = models.ForeignKey(
        Episode,
        verbose_name="eliminado no episódio",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="eliminations",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "participante"

    def __str__(self):
        return self.name

    def clean(self):
        if self.eliminated_in_id and self.show_id and self.eliminated_in.show_id != self.show_id:
            raise ValidationError({"eliminated_in": "O episódio precisa ser do mesmo reality show."})

    def is_eliminated_at(self, episode):
        """Já estava fora do jogo quando `episode` começou?"""
        return self.eliminated_in is not None and self.eliminated_in.number < episode.number

    @property
    def localized_short_description(self):
        return self.localized("short_description")

    @property
    def localized_long_description(self):
        return self.localized("long_description")

    @property
    def photo_src(self):
        """URL externa da foto; senão o arquivo enviado; senão ""."""
        if self.photo_url:
            return self.photo_url
        return self.photo.url if self.photo else ""

    @property
    def initials(self):
        return "".join(w[0].upper() for w in self.name.split()[:2]) or "?"

    @property
    def tint(self):
        """Índice 0–5 da cor de fundo do card (estável por participante)."""
        return (self.pk or 0) % 6


class UserShowProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="show_progress")
    show = models.ForeignKey(RealityShow, on_delete=models.CASCADE, related_name="user_progress")
    current_episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "show"], name="unique_progress_per_user_show"),
        ]
        verbose_name = "progresso do usuário"
        verbose_name_plural = "progresso dos usuários"

    def __str__(self):
        return f"{self.user} — {self.current_episode}"
