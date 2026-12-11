"""Importação de um reality show a partir de JSON.

Formato (ver docs/import_format.md):
{
  "overwrite_photos": false (opcional; true substitui as fotos já gravadas),
  "show": {"name": "...", "slug": "opcional", "description": "...", "year": 2024, "cover_url": "https://... (opcional)",
           "series": {"name": "...", "slug": "opcional", "description": "...", "year": 2023, "cover_url": "https://..."}
                     (opcional),
           "season": 2 (inteiro >= 1; obrigatório quando há "series")},
  "participants": [
    {"name": "...", "short_description": "...", "long_description": "...", "photo_url": "https://... (opcional)"}
  ],
  "episodes": [
    {"number": 1, "title": "...", "air_date": "2024-01-31 (opcional)", "eliminated": ["Nome do participante"]}
  ]
}

A importação é idempotente: show por slug, episódio por número e participante por nome.
As imagens são URLs externas (https, até 500 caracteres) gravadas como estão — nada é baixado.
Na reimportação, "cover_url" não vazio substitui a capa atual. "photo_url" não vazio só é gravado em
participante novo ou sem foto; uma foto já gravada (por exemplo, publicada pela votação da comunidade)
é mantida, a não ser que o JSON tenha "overwrite_photos": true. Em todos os casos null/""/ausente
mantém o valor atual, e with_images=False (--no-photos) ignora todas as imagens, mesmo com o flag.
A série é criada/atualizada por slug; sem "series" na reimportação, o vínculo atual é mantido.

Traduções (opcionais): "name_en", "name_es", "description_en", "description_es" em "show" e em
"show.series"; "short_description_en/_es" e "long_description_en/_es" em cada participante.
Como as URLs de imagem, um valor não vazio substitui o atual; null/""/ausente mantém o atual.
"""

import datetime
from dataclasses import dataclass, field
from django.core.exceptions import ValidationError

from django.db import transaction
from django.utils.text import slugify

from .models import HTTPS_ONLY, Episode, Participant, RealityShow, Series

MAX_URL_LENGTH = 500

SHOW_TRANSLATED = ("name_en", "name_es", "description_en", "description_es")
PARTICIPANT_TRANSLATED = ("short_description_en", "short_description_es", "long_description_en", "long_description_es")
SHOW_LIMITS = {"name_en": 150, "name_es": 150}
PARTICIPANT_LIMITS = {"short_description_en": 200, "short_description_es": 200}


class ShowImportError(ValueError):
    """JSON inválido; a mensagem lista todos os problemas encontrados."""


@dataclass
class ImportResult:
    show: RealityShow
    created: bool
    episodes: int = 0
    participants: int = 0
    images: int = 0
    photos_kept: int = 0
    warnings: list = field(default_factory=list)

    def summary(self):
        verb = "criado" if self.created else "atualizado"
        text = (
            f"{self.show.name} {verb}: {self.episodes} episódios, "
            f"{self.participants} participantes, {self.images} imagens."
        )
        if self.photos_kept:
            text += f' Fotos mantidas: {self.photos_kept} (use "overwrite_photos": true para substituir).'
        if self.warnings:
            text += " Avisos: " + "; ".join(self.warnings)
        return text


def _text(value, limit=None):
    value = "" if value is None else str(value).strip()
    return value[:limit] if limit else value


def show_slug(show_data):
    return slugify(show_data.get("slug") or _text(show_data.get("name")))[:50]


def series_slug(series_data):
    return slugify(series_data.get("slug") or _text(series_data.get("name")))[:50]


def _check_text(value, label, errors):
    """Texto opcional: string ou null."""
    if value is not None and not isinstance(value, str):
        errors.append(f"{label} precisa ser um texto.")


def _check_texts(block, fields, prefix, errors):
    for f in fields:
        _check_text(block.get(f), prefix.format(f), errors)


def _translations(block, fields, limits):
    """Só os valores não vazios, cortados no limite do campo."""
    out = {}
    for f in fields:
        value = _text(block.get(f), limits.get(f))
        if value:
            out[f] = value
    return out


def _check_image_url(value, label, errors):
    """URL de imagem opcional: se vier, precisa ser https com host e caber em 500 caracteres."""
    if value is None or value == "":
        return
    if not isinstance(value, str):
        errors.append(f"{label} precisa ser uma URL https.")
        return
    try:
        HTTPS_ONLY(value.strip())
    except ValidationError:
        errors.append(f"{label} precisa ser uma URL https.")
        return
    if len(value.strip()) > MAX_URL_LENGTH:
        errors.append(f"{label} passa de {MAX_URL_LENGTH} caracteres.")


def _validate_series(show, errors):
    series = show.get("series")
    season = show.get("season")
    if series is None:
        if season is not None:
            errors.append("'show.season' só pode ser usado junto com 'show.series'.")
        return
    if not isinstance(series, dict) or not _text(series.get("name")):
        errors.append("'show.series.name' é obrigatório.")
    else:
        if series.get("year") not in (None, "") and not str(series.get("year")).isdigit():
            errors.append("'show.series.year' precisa ser um número.")
        _check_image_url(series.get("cover_url"), "'show.series.cover_url'", errors)
        _check_texts(series, SHOW_TRANSLATED, "'show.series.{}'", errors)
        s_slug = series_slug(series)
        if not s_slug:
            errors.append("'show.series.slug' ficou vazio: use letras ou números no nome ou no slug.")
    if season is None:
        errors.append("'show.season' é obrigatório quando há 'show.series'.")
    elif isinstance(season, bool) or not isinstance(season, int) or season < 1:
        errors.append("'show.season' precisa ser um inteiro >= 1.")
    elif isinstance(series, dict) and _text(series.get("name")) and s_slug:
        taken = (
            RealityShow.objects.filter(series__slug=s_slug, season_number=season)
            .exclude(slug=show_slug(show))
            .first()
        )
        if taken:
            errors.append(
                f"'show.season': a temporada {season} já existe na série '{s_slug}' (show '{taken.slug}')."
            )


def validate(data):
    """Confere a estrutura e devolve a lista de erros (vazia se estiver ok)."""
    errors = []
    if not isinstance(data, dict):
        return ["O JSON precisa ser um objeto com 'show', 'participants' e 'episodes'."]

    overwrite = data.get("overwrite_photos")
    if overwrite is not None and not isinstance(overwrite, bool):
        errors.append("'overwrite_photos' precisa ser true ou false.")

    show = data.get("show")
    if not isinstance(show, dict) or not _text(show.get("name")):
        errors.append("'show.name' é obrigatório.")
    elif show.get("year") not in (None, "") and not str(show.get("year")).isdigit():
        errors.append("'show.year' precisa ser um número.")
    if isinstance(show, dict):
        if _text(show.get("name")) and not slugify(show.get("slug") or _text(show.get("name"))):
            errors.append("'show.slug' ficou vazio: use letras ou números no nome ou no slug.")
        _check_image_url(show.get("cover_url"), "'show.cover_url'", errors)
        _check_texts(show, SHOW_TRANSLATED, "'show.{}'", errors)
        _validate_series(show, errors)

    participants = data.get("participants")
    names = set()
    if not isinstance(participants, list) or not participants:
        errors.append("'participants' precisa ser uma lista não vazia.")
        participants = []
    for i, p in enumerate(participants):
        name = _text(p.get("name")) if isinstance(p, dict) else ""
        if not name:
            errors.append(f"participants[{i}]: 'name' é obrigatório.")
        elif name in names:
            errors.append(f"participants[{i}]: nome repetido '{name}'.")
        names.add(name)
        if isinstance(p, dict):
            _check_image_url(p.get("photo_url"), f"participants[{i}]: 'photo_url'", errors)
            _check_texts(p, PARTICIPANT_TRANSLATED, f"participants[{i}]: '{{}}'", errors)

    episodes = data.get("episodes")
    numbers = set()
    eliminated_once = {}
    if not isinstance(episodes, list) or not episodes:
        errors.append("'episodes' precisa ser uma lista não vazia.")
        episodes = []
    for i, e in enumerate(episodes):
        if not isinstance(e, dict):
            errors.append(f"episodes[{i}]: precisa ser um objeto.")
            continue
        number = e.get("number")
        if not isinstance(number, int) or number < 1:
            errors.append(f"episodes[{i}]: 'number' precisa ser um inteiro >= 1.")
        elif number in numbers:
            errors.append(f"episodes[{i}]: número repetido {number}.")
        numbers.add(number)
        air_date = e.get("air_date")
        if air_date:
            try:
                datetime.date.fromisoformat(str(air_date))
            except ValueError:
                errors.append(f"episodes[{i}]: 'air_date' precisa estar no formato AAAA-MM-DD.")
        eliminated = e.get("eliminated") or []
        if not isinstance(eliminated, list):
            errors.append(f"episodes[{i}]: 'eliminated' precisa ser uma lista de nomes.")
            continue
        for name in eliminated:
            name = _text(name)
            if name not in names:
                errors.append(f"episodes[{i}]: eliminado '{name}' não está em 'participants'.")
            elif name in eliminated_once:
                errors.append(f"'{name}' aparece eliminado nos episódios {eliminated_once[name]} e {number}.")
            else:
                eliminated_once[name] = number
    return errors


@transaction.atomic
def import_show(data, with_images=True):
    """Cria ou atualiza o show descrito em `data`. Levanta ShowImportError se o JSON for inválido."""
    errors = validate(data)
    if errors:
        raise ShowImportError("\n".join(errors))

    show_data = data["show"]
    name = _text(show_data["name"], 150)
    slug = show_slug(show_data)
    year = show_data.get("year")
    show_defaults = {
        "name": name,
        "description": _text(show_data.get("description")),
        "year": int(year) if year not in (None, "") else None,
        **_translations(show_data, SHOW_TRANSLATED, SHOW_LIMITS),
    }
    cover_url = _text(show_data.get("cover_url")) if with_images else ""
    if cover_url:
        show_defaults["cover_url"] = cover_url
    series_images = 0
    series_data = show_data.get("series")
    if series_data is not None:
        series_name = _text(series_data["name"], 150)
        series_year = series_data.get("year")
        series_defaults = {
            "name": series_name,
            "description": _text(series_data.get("description")),
            "year": int(series_year) if series_year not in (None, "") else None,
            **_translations(series_data, SHOW_TRANSLATED, SHOW_LIMITS),
        }
        series_cover = _text(series_data.get("cover_url")) if with_images else ""
        if series_cover:
            series_defaults["cover_url"] = series_cover
            series_images = 1
        series, _ = Series.objects.update_or_create(
            slug=series_slug(series_data), defaults=series_defaults
        )
        show_defaults["series"] = series
        show_defaults["season_number"] = show_data["season"]
    show, created = RealityShow.objects.update_or_create(slug=slug, defaults=show_defaults)
    result = ImportResult(show=show, created=created)
    result.images += series_images
    if cover_url:
        result.images += 1

    overwrite_photos = data.get("overwrite_photos") is True
    stored_photos = dict(Participant.objects.filter(show=show).values_list("name", "photo_url"))

    episodes = {}
    eliminated_in = {}
    for e in sorted(data["episodes"], key=lambda e: e["number"]):
        air_date = e.get("air_date")
        episode, _ = Episode.objects.update_or_create(
            show=show,
            number=e["number"],
            defaults={
                "title": _text(e.get("title"), 200),
                "air_date": datetime.date.fromisoformat(str(air_date)) if air_date else None,
            },
        )
        episodes[e["number"]] = episode
        for person in e.get("eliminated") or []:
            eliminated_in[_text(person)] = episode
    result.episodes = len(episodes)

    for p in data["participants"]:
        person_name = _text(p["name"], 150)
        defaults = {
            "short_description": _text(p.get("short_description"), 200),
            "long_description": _text(p.get("long_description")),
            "eliminated_in": eliminated_in.get(person_name),
            **_translations(p, PARTICIPANT_TRANSLATED, PARTICIPANT_LIMITS),
        }
        photo_url = _text(p.get("photo_url")) if with_images else ""
        stored = stored_photos.get(person_name, "")
        if photo_url and (overwrite_photos or not stored):
            defaults["photo_url"] = photo_url
            result.images += 1
        elif photo_url and photo_url != stored:
            result.photos_kept += 1
        Participant.objects.update_or_create(show=show, name=person_name, defaults=defaults)
        result.participants += 1
    return result
