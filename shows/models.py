from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models, transaction
from django.db.models import Count, Sum
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _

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


# --- Sugestões de foto da comunidade -------------------------------------------------------------

VOTING_PERIOD = timedelta(days=3)
MIN_VOTES = 4


def is_published_outcome(yes, total):
    """Publica com pelo menos 4 votos e pelo menos 75 % de "sim" (conta inteira: 3 de 4 publica)."""
    return total >= MIN_VOTES and yes * 4 >= total * 3


class PhotoSuggestionQuerySet(models.QuerySet):
    def due(self, now=None):
        """Pendentes com 3 dias ou mais e pelo menos MIN_VOTES votos."""
        now = now or timezone.now()
        return (
            self.filter(status=PhotoSuggestion.PENDING, created_at__lte=now - VOTING_PERIOD)
            .annotate(vote_count=Count("votes"))
            .filter(vote_count__gte=MIN_VOTES)
            .order_by("created_at", "pk")
        )

    def check_new(self, participant, user, url):
        """Regras de D8 contra o banco: levanta ValidationError se a sugestão não pode ser criada."""
        if url == participant.photo_url:
            raise ValidationError(_("This is already the current photo."))
        pending = self.filter(participant=participant, status=PhotoSuggestion.PENDING)
        if pending.filter(url=url).exists():
            raise ValidationError(_("This photo is already waiting for votes."))
        if pending.filter(user=user).exists():
            raise ValidationError(_("You already have a photo waiting for votes for this person."))

    def suggest(self, participant, user, url):
        """Cria a sugestão com a linha do participante travada e as regras conferidas de novo.

        Assim dois POSTs ao mesmo tempo (clique duplo) não criam duas sugestões pendentes:
        o segundo espera o primeiro e então falha no re-check com ValidationError.
        """
        with transaction.atomic():
            locked = Participant.objects.select_for_update().get(pk=participant.pk)
            self.check_new(locked, user, url)
            return self.create(participant=locked, user=user, url=url)

    def resolve_due(self, now=None):
        """Publica ou rejeita as sugestões vencidas e distribui os pontos. Devolve (publicadas, rejeitadas).

        Cada sugestão é resolvida numa transação com a linha travada e o status conferido de novo,
        então duas execuções ao mesmo tempo não pagam os pontos duas vezes.
        """
        now = now or timezone.now()
        published = rejected = 0
        for pk in list(self.due(now).values_list("pk", flat=True)):
            outcome = PhotoSuggestion._resolve_one(pk, now)
            if outcome == PhotoSuggestion.PUBLISHED:
                published += 1
            elif outcome == PhotoSuggestion.REJECTED:
                rejected += 1
        return published, rejected

    def pending_urls_for(self, user, participant_ids):
        """{participant_id: URL} das sugestões pendentes do próprio usuário (uma consulta; {} sem consulta
        para anônimos ou lista vazia). Ordenado por criação: se houver duas, vale a mais nova."""
        ids = list(participant_ids)
        if not user.is_authenticated or not ids:
            return {}
        qs = self.filter(status=PhotoSuggestion.PENDING, user=user, participant_id__in=ids).order_by("created_at", "pk")
        return dict(qs.values_list("participant_id", "url"))


def attach_pending_photos(user, participants):
    """Marca em cada participante `my_pending_photo_url`: a foto que o próprio usuário sugeriu e ainda
    está em votação (mostrada esmaecida só para ele), ou "" se não houver ou se já for a foto atual."""
    participants = list(participants)
    urls = PhotoSuggestion.objects.pending_urls_for(user, [p.pk for p in participants])
    for p in participants:
        url = urls.get(p.pk, "")
        p.my_pending_photo_url = "" if url == p.photo_url else url
    return participants


class PhotoSuggestion(models.Model):
    PENDING = "pending"
    PUBLISHED = "published"
    REJECTED = "rejected"
    STATUS_CHOICES = [(PENDING, _("Pending")), (PUBLISHED, _("Published")), (REJECTED, _("Rejected"))]

    participant = models.ForeignKey(
        Participant, verbose_name="participante", on_delete=models.CASCADE, related_name="photo_suggestions"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="usuário", on_delete=models.CASCADE, related_name="photo_suggestions"
    )
    url = models.URLField("URL da foto", max_length=500, validators=[HTTPS_ONLY])
    status = models.CharField("status", max_length=10, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    created_at = models.DateTimeField("criada em", default=timezone.now)
    resolved_at = models.DateTimeField("resolvida em", null=True, blank=True)
    previous_photo_url = models.URLField("foto anterior (URL)", max_length=500, blank=True)

    objects = PhotoSuggestionQuerySet.as_manager()

    class Meta:
        ordering = ["created_at", "pk"]
        indexes = [models.Index(fields=["status", "created_at"], name="photosugg_status_created")]
        verbose_name = "sugestão de foto"
        verbose_name_plural = "sugestões de foto"

    def __str__(self):
        return f"{self.participant} — {self.url}"

    @classmethod
    def _resolve_one(cls, pk, now):
        with transaction.atomic():
            s = cls.objects.select_for_update().select_related("participant").filter(pk=pk).first()
            if s is None or s.status != cls.PENDING or s.created_at > now - VOTING_PERIOD:
                return None
            votes = list(s.votes.values_list("user_id", "is_real"))
            yes = sum(1 for _user_id, real in votes if real)
            if len(votes) < MIN_VOTES:
                return None
            if is_published_outcome(yes, len(votes)):
                s.status = cls.PUBLISHED
                s.previous_photo_url = s.participant.photo_url
                s.participant.photo_url = s.url
                s.participant.save(update_fields=["photo_url"])
            else:
                s.status = cls.REJECTED
            s.resolved_at = now
            s.save(update_fields=["status", "resolved_at", "previous_photo_url"])
            ScoreEvent.objects.bulk_create(ScoreEvent.events_for(s, votes))
            return s.status


class PhotoVote(models.Model):
    suggestion = models.ForeignKey(
        PhotoSuggestion, verbose_name="sugestão", on_delete=models.CASCADE, related_name="votes"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="usuário", on_delete=models.CASCADE, related_name="photo_votes"
    )
    is_real = models.BooleanField("é a pessoa")
    created_at = models.DateTimeField("criado em", default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["suggestion", "user"], name="unique_vote_per_user")]
        verbose_name = "voto em foto"
        verbose_name_plural = "votos em fotos"

    def __str__(self):
        return f"{self.user} — {'sim' if self.is_real else 'não'}"


class ScoreEvent(models.Model):
    SUGGESTION_PUBLISHED = "suggestion_published"
    SUGGESTION_REJECTED = "suggestion_rejected"
    VOTE_RIGHT = "vote_right"
    VOTE_WRONG = "vote_wrong"
    REASON_CHOICES = [
        (SUGGESTION_PUBLISHED, "sugestão publicada"),
        (SUGGESTION_REJECTED, "sugestão rejeitada"),
        (VOTE_RIGHT, "voto certo"),
        (VOTE_WRONG, "voto errado"),
    ]
    # Pontos por resultado: (autor, voto "sim", voto "não").
    POINTS = {
        PhotoSuggestion.PUBLISHED: (5, 1, -1),
        PhotoSuggestion.REJECTED: (-5, -1, 1),
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="usuário", on_delete=models.CASCADE, related_name="score_events"
    )
    suggestion = models.ForeignKey(
        PhotoSuggestion, verbose_name="sugestão", on_delete=models.CASCADE, related_name="score_events"
    )
    points = models.SmallIntegerField("pontos")
    reason = models.CharField("motivo", max_length=24, choices=REASON_CHOICES)
    created_at = models.DateTimeField("criado em", default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "suggestion", "reason"], name="unique_score_per_reason"),
        ]
        verbose_name = "ponto"
        verbose_name_plural = "pontos"

    def __str__(self):
        return f"{self.user}: {self.points:+d} ({self.get_reason_display()})"

    @classmethod
    def events_for(cls, suggestion, votes):
        """Linhas de pontuação de uma sugestão resolvida; `votes` é [(user_id, is_real), ...]."""
        author, yes_points, no_points = cls.POINTS[suggestion.status]
        published = suggestion.status == PhotoSuggestion.PUBLISHED
        events = [cls(
            user_id=suggestion.user_id, suggestion=suggestion, points=author,
            reason=cls.SUGGESTION_PUBLISHED if published else cls.SUGGESTION_REJECTED,
        )]
        for user_id, is_real in votes:
            points = yes_points if is_real else no_points
            events.append(cls(
                user_id=user_id, suggestion=suggestion, points=points,
                reason=cls.VOTE_RIGHT if points > 0 else cls.VOTE_WRONG,
            ))
        return events

    @classmethod
    def total_for(cls, user):
        return cls.objects.filter(user=user).aggregate(total=Sum("points"))["total"] or 0
