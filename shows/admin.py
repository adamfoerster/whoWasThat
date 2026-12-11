import json

from django import forms
from django.contrib import admin, messages
from django.db.models import Count, Q
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.html import format_html

from .importers import ShowImportError, import_show
from .models import Episode, Participant, PhotoSuggestion, PhotoVote, RealityShow, ScoreEvent, Series, UserShowProgress


class ImportShowForm(forms.Form):
    file = forms.FileField(label="Arquivo JSON", required=False)
    text = forms.CharField(label="…ou cole o JSON", widget=forms.Textarea(attrs={"rows": 12}), required=False)
    with_images = forms.BooleanField(
        label="Gravar URLs de imagem (cover_url / photo_url)", required=False, initial=True,
        help_text='Fotos já gravadas só são substituídas se o JSON tiver "overwrite_photos": true.',
    )

    def clean(self):
        cleaned = super().clean()
        raw = cleaned.get("file").read().decode("utf-8-sig") if cleaned.get("file") else cleaned.get("text")
        if not raw:
            raise forms.ValidationError("Envie um arquivo ou cole o JSON.")
        try:
            cleaned["data"] = json.loads(raw)
        except ValueError as exc:
            raise forms.ValidationError(f"JSON malformado: {exc}")
        return cleaned


class EpisodeInline(admin.TabularInline):
    model = Episode
    extra = 1


class ParticipantInline(admin.StackedInline):
    model = Participant
    extra = 0
    fields = [
        "name", "photo", "photo_url", "short_description", "long_description",
        "short_description_en", "short_description_es", "long_description_en", "long_description_es",
        "eliminated_in",
    ]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Limita "eliminado no episódio" aos episódios do show sendo editado.
        if db_field.name == "eliminated_in":
            show_id = request.resolver_match.kwargs.get("object_id")
            kwargs["queryset"] = Episode.objects.filter(show_id=show_id) if show_id else Episode.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


def _cover_thumb(obj):
    if obj.cover_src:
        return format_html('<img src="{}" alt="" referrerpolicy="no-referrer" style="height:40px;border-radius:4px">', obj.cover_src)
    return "—"


class SeasonInline(admin.TabularInline):
    model = RealityShow
    fk_name = "series"
    fields = ["name", "season_number"]
    readonly_fields = ["name", "season_number"]
    ordering = ["season_number"]
    extra = 0
    can_delete = False
    show_change_link = True
    verbose_name = "temporada"
    verbose_name_plural = "temporadas"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Series)
class SeriesAdmin(admin.ModelAdmin):
    list_display = ["cover_thumb", "name", "slug", "created_at"]
    list_display_links = ["cover_thumb", "name"]
    search_fields = ["name", "name_en", "name_es"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [SeasonInline]

    @admin.display(description="capa")
    def cover_thumb(self, obj):
        return _cover_thumb(obj)


@admin.register(RealityShow)
class RealityShowAdmin(admin.ModelAdmin):
    list_display = ["cover_thumb", "name", "slug", "series", "season_number", "created_at"]
    list_display_links = ["cover_thumb", "name"]
    list_filter = ["series"]
    list_select_related = ["series"]
    search_fields = ["name", "name_en", "name_es"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [EpisodeInline, ParticipantInline]

    @admin.display(description="capa")
    def cover_thumb(self, obj):
        return _cover_thumb(obj)

    def get_urls(self):
        custom = [
            path("import/", self.admin_site.admin_view(self.import_view), name="shows_realityshow_import"),
        ]
        return custom + super().get_urls()

    def import_view(self, request):
        if not self.has_add_permission(request):
            return redirect("admin:shows_realityshow_changelist")
        form = ImportShowForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            try:
                result = import_show(form.cleaned_data["data"], with_images=form.cleaned_data["with_images"])
            except ShowImportError as exc:
                for line in str(exc).splitlines():
                    form.add_error(None, line)
            else:
                level = messages.WARNING if result.warnings else messages.SUCCESS
                self.message_user(request, result.summary(), level)
                return redirect("admin:shows_realityshow_change", result.show.pk)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Importar reality show (JSON)",
            "form": form,
        }
        return TemplateResponse(request, "admin/shows/realityshow/import.html", context)


@admin.register(Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ["thumb", "name", "show", "eliminated_in"]
    list_display_links = ["thumb", "name"]
    list_filter = ["show"]
    search_fields = ["name"]
    list_select_related = ["show", "eliminated_in"]

    @admin.display(description="foto")
    def thumb(self, obj):
        if obj.photo_src:
            return format_html('<img src="{}" alt="" referrerpolicy="no-referrer" style="height:40px;border-radius:4px">', obj.photo_src)
        return "—"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "eliminated_in":
            object_id = request.resolver_match.kwargs.get("object_id")
            if object_id:
                participant = Participant.objects.filter(pk=object_id).first()
                if participant:
                    kwargs["queryset"] = Episode.objects.filter(show=participant.show)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Episode)
class EpisodeAdmin(admin.ModelAdmin):
    list_display = ["show", "number", "title", "air_date"]
    list_filter = ["show"]


@admin.register(UserShowProgress)
class UserShowProgressAdmin(admin.ModelAdmin):
    list_display = ["user", "show", "current_episode", "updated_at"]
    list_filter = ["show"]
    readonly_fields = ["user", "show", "current_episode", "updated_at"]

    def has_add_permission(self, request):
        return False


class PhotoVoteInline(admin.TabularInline):
    model = PhotoVote
    fields = ["user", "is_real", "created_at"]
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(PhotoSuggestion)
class PhotoSuggestionAdmin(admin.ModelAdmin):
    """Apagar uma sugestão apaga também os votos e os pontos dela (CASCADE)."""

    list_display = ["thumb", "participant", "show", "user", "status", "yes_votes", "no_votes", "created_at"]
    list_display_links = ["thumb", "participant"]
    list_filter = ["status"]
    list_select_related = ["participant__show", "user"]
    search_fields = ["participant__name", "user__username", "url"]
    readonly_fields = ["participant", "user", "url", "status", "created_at", "resolved_at", "previous_photo_url"]
    inlines = [PhotoVoteInline]

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            yes_count=Count("votes", filter=Q(votes__is_real=True)),
            no_count=Count("votes", filter=Q(votes__is_real=False)),
        )

    @admin.display(description="foto")
    def thumb(self, obj):
        return format_html('<img src="{}" alt="" referrerpolicy="no-referrer" style="height:40px;border-radius:4px">', obj.url)

    @admin.display(description="show", ordering="participant__show__name")
    def show(self, obj):
        return obj.participant.show

    @admin.display(description="sim", ordering="yes_count")
    def yes_votes(self, obj):
        return obj.yes_count

    @admin.display(description="não", ordering="no_count")
    def no_votes(self, obj):
        return obj.no_count


@admin.register(ScoreEvent)
class ScoreEventAdmin(admin.ModelAdmin):
    list_display = ["user", "points", "reason", "suggestion", "created_at"]
    list_filter = ["reason"]
    list_select_related = ["user", "suggestion__participant"]
    search_fields = ["user__username"]
    readonly_fields = ["user", "points", "reason", "suggestion", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
