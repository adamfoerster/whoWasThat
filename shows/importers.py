"""Importação de um reality show a partir de JSON.

Formato (ver docs/import_format.md):
{
  "show": {"name": "...", "slug": "opcional", "description": "...", "year": 2024},
  "participants": [
    {"name": "...", "short_description": "...", "long_description": "...", "photo_url": "https://... (opcional)"}
  ],
  "episodes": [
    {"number": 1, "title": "...", "air_date": "2024-01-31 (opcional)", "eliminated": ["Nome do participante"]}
  ]
}

A importação é idempotente: show por slug, episódio por número e participante por nome.
"""

import datetime
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlparse

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import slugify

from .models import Episode, Participant, RealityShow

MAX_PHOTO_BYTES = 5 * 1024 * 1024
PHOTO_TIMEOUT = 10


class ShowImportError(ValueError):
    """JSON inválido; a mensagem lista todos os problemas encontrados."""


@dataclass
class ImportResult:
    show: RealityShow
    created: bool
    episodes: int = 0
    participants: int = 0
    photos: int = 0
    warnings: list = field(default_factory=list)

    def summary(self):
        verb = "criado" if self.created else "atualizado"
        text = (
            f"{self.show.name} {verb}: {self.episodes} episódios, "
            f"{self.participants} participantes, {self.photos} fotos baixadas."
        )
        if self.warnings:
            text += " Avisos: " + "; ".join(self.warnings)
        return text


def _text(value, limit=None):
    value = "" if value is None else str(value).strip()
    return value[:limit] if limit else value


def validate(data):
    """Confere a estrutura e devolve a lista de erros (vazia se estiver ok)."""
    errors = []
    if not isinstance(data, dict):
        return ["O JSON precisa ser um objeto com 'show', 'participants' e 'episodes'."]

    show = data.get("show")
    if not isinstance(show, dict) or not _text(show.get("name")):
        errors.append("'show.name' é obrigatório.")
    elif show.get("year") not in (None, "") and not str(show.get("year")).isdigit():
        errors.append("'show.year' precisa ser um número.")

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


def _download_photo(url):
    """Baixa uma imagem http(s) pequena. Devolve (nome, bytes) ou levanta ValueError."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL precisa ser http(s)")
    request = urllib.request.Request(url, headers={"User-Agent": "whoWasThat-importer/1.0"})
    with urllib.request.urlopen(request, timeout=PHOTO_TIMEOUT) as resp:
        content_type = resp.headers.get("Content-Type", "")
        if not content_type.startswith("image/"):
            raise ValueError(f"não é imagem ({content_type or 'sem tipo'})")
        body = resp.read(MAX_PHOTO_BYTES + 1)
    if len(body) > MAX_PHOTO_BYTES:
        raise ValueError("imagem maior que 5 MB")
    extension = content_type.split("/")[-1].split(";")[0].replace("jpeg", "jpg") or "jpg"
    return f"photo.{extension}", body


@transaction.atomic
def import_show(data, download_photos=True, fetch=_download_photo):
    """Cria ou atualiza o show descrito em `data`. Levanta ShowImportError se o JSON for inválido."""
    errors = validate(data)
    if errors:
        raise ShowImportError("\n".join(errors))

    show_data = data["show"]
    name = _text(show_data["name"], 150)
    slug = slugify(show_data.get("slug") or name)[:50]
    year = show_data.get("year")
    show, created = RealityShow.objects.update_or_create(
        slug=slug,
        defaults={
            "name": name,
            "description": _text(show_data.get("description")),
            "year": int(year) if year not in (None, "") else None,
        },
    )
    result = ImportResult(show=show, created=created)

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
        participant, _ = Participant.objects.update_or_create(
            show=show,
            name=person_name,
            defaults={
                "short_description": _text(p.get("short_description"), 200),
                "long_description": _text(p.get("long_description")),
                "eliminated_in": eliminated_in.get(person_name),
            },
        )
        result.participants += 1
        url = _text(p.get("photo_url"))
        if download_photos and url and not participant.photo:
            try:
                filename, body = fetch(url)
            except Exception as exc:  # foto é opcional: não derruba a importação
                result.warnings.append(f"foto de {person_name}: {exc}")
            else:
                participant.photo.save(f"{slugify(person_name)}-{filename}", ContentFile(body), save=True)
                result.photos += 1
    return result
