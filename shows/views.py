import json
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, TemplateView

from accounts.models import user_is_confirmed

from .forms import PhotoSuggestionForm
from .models import (
    Episode,
    Participant,
    PhotoSuggestion,
    PhotoVote,
    RealityShow,
    Series,
    UserShowProgress,
    attach_pending_photos,
)


def progress_map_for(user):
    """{slug: número do episódio atual} do usuário logado (vazio para anônimos)."""
    if not user.is_authenticated:
        return {}
    qs = UserShowProgress.objects.filter(user=user).select_related("show", "current_episode")
    return {p.show.slug: p.current_episode.number for p in qs}


def shows_with_counts():
    return RealityShow.objects.annotate(
        episode_count=Count("episodes", distinct=True),
        participant_count=Count("participants", distinct=True),
    )


class ShowListView(TemplateView):
    """Catálogo: shows avulsos, séries de 1 temporada (como o próprio show) e séries de 2+ temporadas."""

    template_name = "shows/show_list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        progress = progress_map_for(self.request.user)
        shows = list(shows_with_counts())
        following = []
        by_series = {}
        for show in shows:
            show.current = progress.get(show.slug)
            if show.current:
                show.pct = round(100 * show.current / max(1, show.episode_count))
                following.append(show)
            by_series.setdefault(show.series_id, []).append(show)
        entries = list(by_series.pop(None, []))
        series_list = Series.objects.filter(pk__in=by_series.keys())
        for series in series_list:
            seasons = by_series[series.pk]
            if len(seasons) == 1:
                entries.append(seasons[0])
            else:
                series.is_series = True
                series.season_count = len(seasons)
                entries.append(series)
        entries.sort(key=lambda e: e.localized_name.casefold())
        ctx["entries"] = entries
        ctx["following"] = following
        ctx["show_index"] = {
            s.slug: {"name": s.localized_name, "url": s.get_absolute_url(), "total": s.episode_count} for s in shows
        }
        return ctx


def series_detail(request, slug):
    """Seletor de temporadas; com uma só temporada vai direto ao show, sem nenhuma volta ao catálogo."""
    series = get_object_or_404(Series, slug=slug)
    seasons = list(shows_with_counts().filter(series=series).order_by("season_number", "name"))
    if not seasons:
        return redirect("shows:show_list")
    if len(seasons) == 1:
        return redirect(seasons[0])
    progress = progress_map_for(request.user)
    for season in seasons:
        season.current = progress.get(season.slug)
    return render(request, "shows/series_detail.html", {"series": series, "seasons": seasons})


def show_detail(request, slug):
    """Entrada do show: vai para o episódio salvo (logado) ou para o primeiro.

    Para anônimos o JS já reescreve o link com o episódio salvo no navegador.
    """
    show = get_object_or_404(RealityShow, slug=slug)
    if request.user.is_authenticated:
        progress = (
            UserShowProgress.objects.filter(user=request.user, show=show)
            .select_related("current_episode")
            .first()
        )
        if progress:
            return redirect(progress.current_episode)
    first = show.episodes.order_by("number").first()
    if first is None:
        return redirect("shows:show_list")
    return redirect(first)


class EpisodeDetailView(TemplateView):
    template_name = "shows/episode_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        PhotoSuggestion.objects.resolve_due()
        show = get_object_or_404(RealityShow.objects.select_related("series"), slug=kwargs["slug"])
        episode = get_object_or_404(Episode, show=show, number=kwargs["number"])
        # O progresso não é gravado aqui: o JS primeiro confirma o aviso de spoiler
        # e então grava no localStorage e (se logado) via set_progress.
        episodes = list(show.episodes.all())
        people = show.participants_at(episode)
        # Depois do resolve_due(): a foto pendente do próprio usuário aparece esmaecida só para ele.
        attach_pending_photos(self.request.user, people)
        out_count = sum(p.is_out for p in people)
        index = episodes.index(episode)
        series_link = None
        if show.series_id and show.series.seasons.count() > 1:
            series_link = show.series
        ctx.update(
            series_link=series_link,
            show=show,
            episode=episode,
            episodes=episodes,
            people=people,
            in_count=len(people) - out_count,
            out_count=out_count,
            prev_episode=episodes[index - 1] if index > 0 else None,
            next_episode=episodes[index + 1] if index + 1 < len(episodes) else None,
        )
        return ctx


class ParticipantDetailView(DetailView):
    """Versão em página do modal de participante (sem JS / link direto)."""

    model = Participant
    template_name = "shows/participant_detail.html"
    context_object_name = "participant"

    def get(self, request, *args, **kwargs):
        # Antes de carregar o participante, para a foto recém-publicada já aparecer.
        PhotoSuggestion.objects.resolve_due()
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        p = self.object
        # Status mostrado apenas até o episódio que o usuário está vendo (?ep=N), evitando spoilers.
        try:
            ep_number = int(self.request.GET.get("ep", 1))
        except ValueError:
            ep_number = 1
        episode = p.show.episodes.filter(number=ep_number).first()
        ctx["episode"] = episode
        ctx["eliminated"] = bool(episode and p.is_eliminated_at(episode))
        attach_pending_photos(self.request.user, [p])
        return ctx


def _read_json(request):
    try:
        data = json.loads(request.body or "{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _episode_for(slug, number):
    if not isinstance(number, int):
        return None
    return Episode.objects.filter(show__slug=slug, number=number).select_related("show").first()


@login_required
@require_POST
def set_progress(request):
    """Grava o episódio atual de um show: {"show": slug, "episode": n}."""
    data = _read_json(request)
    if data is None:
        return HttpResponseBadRequest("JSON inválido")
    episode = _episode_for(data.get("show"), data.get("episode"))
    if episode is None:
        return HttpResponseBadRequest("Episódio inexistente")
    UserShowProgress.objects.update_or_create(
        user=request.user, show=episode.show, defaults={"current_episode": episode}
    )
    return JsonResponse({"progress": progress_map_for(request.user)})


@login_required
@require_POST
def sync_progress(request):
    """Copia para a conta o progresso do navegador: {slug: n, ...}.

    Shows que a conta já acompanha mantêm o progresso da conta.
    """
    data = _read_json(request)
    if data is None:
        return HttpResponseBadRequest("JSON inválido")
    followed = set(
        UserShowProgress.objects.filter(user=request.user).values_list("show__slug", flat=True)
    )
    for slug, number in data.items():
        if slug in followed:
            continue
        episode = _episode_for(slug, number)
        if episode:
            UserShowProgress.objects.create(user=request.user, show=episode.show, current_episode=episode)
    return JsonResponse({"progress": progress_map_for(request.user)})


# --- Sugestões de foto -------------------------------------------------------------------------


def _episode_number(request):
    """`?ep=N` só se for um número; senão None."""
    value = request.GET.get("ep", "")
    return int(value) if value.isdigit() else None


def confirmed_required(view):
    """Login obrigatório (302 para o login) e e-mail confirmado (senão 403 com o link de confirmação)."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not user_is_confirmed(request.user):
            return render(request, "shows/confirm_required.html", status=403)
        return view(request, *args, **kwargs)

    return wrapper


@confirmed_required
def suggest_photo(request, pk):
    participant = get_object_or_404(Participant.objects.select_related("show"), pk=pk)
    ep = _episode_number(request)
    back = reverse("shows:participant_detail", args=[participant.pk]) + (f"?ep={ep}" if ep else "")
    form = PhotoSuggestionForm(request.POST or None, participant=participant, user=request.user)
    if request.method == "POST":
        if form.is_valid() and form.save():
            messages.success(request, _("Thanks! Other users will review your photo for at least 3 days."))
            return redirect(back)
        status = 400
    else:
        status = 200
    return render(
        request, "shows/suggest_photo.html", {"p": participant, "form": form, "back": back}, status=status
    )


@confirmed_required
def photo_review(request):
    PhotoSuggestion.objects.resolve_due()
    voted = PhotoVote.objects.filter(suggestion=OuterRef("pk"), user=request.user)
    suggestions = (
        PhotoSuggestion.objects.filter(status=PhotoSuggestion.PENDING)
        .exclude(user=request.user)
        .exclude(Exists(voted))
        .select_related("participant__show")
        .order_by("created_at", "pk")
    )
    return render(request, "shows/photo_review.html", {"suggestions": suggestions})


def _vote_error(request, message, status):
    return render(request, "shows/photo_message.html", {"message": message}, status=status)


@require_POST
@confirmed_required
def vote_photo(request, pk):
    suggestion = get_object_or_404(PhotoSuggestion, pk=pk)
    if suggestion.user_id == request.user.pk:
        return _vote_error(request, _("You can't vote on your own suggestion."), 403)
    if suggestion.status != PhotoSuggestion.PENDING:
        return _vote_error(request, _("Voting on this photo is closed."), 409)
    choice = request.POST.get("vote")
    if choice not in ("yes", "no"):
        return HttpResponseBadRequest("vote precisa ser yes ou no")
    try:
        with transaction.atomic():
            # Trava a sugestão para não votar numa que está sendo resolvida agora.
            locked = PhotoSuggestion.objects.select_for_update().get(pk=pk)
            if locked.status != PhotoSuggestion.PENDING:
                return _vote_error(request, _("Voting on this photo is closed."), 409)
            PhotoVote.objects.create(suggestion=locked, user=request.user, is_real=choice == "yes")
    except IntegrityError:
        return _vote_error(request, _("You already voted on this photo."), 409)
    return redirect("shows:photo_review")
