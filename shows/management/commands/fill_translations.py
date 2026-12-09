import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from shows.importers import (
    PARTICIPANT_LIMITS,
    PARTICIPANT_TRANSLATED,
    SHOW_LIMITS,
    SHOW_TRANSLATED,
    _check_texts,
    _text,
    series_slug,
    show_slug,
)
from shows.models import Participant, RealityShow, Series

# Ordem de saída: PT em branco primeiro, depois as traduções.
SHOW_FIELDS = ("description",) + SHOW_TRANSLATED
PARTICIPANT_FIELDS = ("short_description", "long_description") + PARTICIPANT_TRANSLATED
PT_FIELDS = {"description", "short_description", "long_description"}
LIMITS = {**SHOW_LIMITS, **PARTICIPANT_LIMITS, "short_description": 200}
GAP_SHOW_FIELDS = ("name", "name_en", "name_es", "description", "description_en", "description_es")


def _expand(paths):
    files = []
    for raw in paths:
        p = Path(raw)
        files.extend(sorted(p.glob("*.json")) if p.is_dir() else [p])
    return files


def _validate(data):
    errors = []
    if not isinstance(data, dict) or not isinstance(data.get("show"), dict):
        return ["'show' precisa ser um objeto."]
    show = data["show"]
    if not isinstance(show.get("name"), str) or not show["name"].strip():
        errors.append("'show.name' é obrigatório.")
    _check_texts(show, ("description",) + SHOW_TRANSLATED, "'show.{}'", errors)
    series = show.get("series")
    if series is not None:
        if not isinstance(series, dict) or not isinstance(series.get("name"), str) or not series["name"].strip():
            errors.append("'show.series.name' é obrigatório.")
        else:
            _check_texts(series, ("description",) + SHOW_TRANSLATED, "'show.series.{}'", errors)
    participants = data.get("participants") or []
    if not isinstance(participants, list):
        errors.append("'participants' precisa ser uma lista.")
        participants = []
    for i, p in enumerate(participants):
        if not isinstance(p, dict) or not isinstance(p.get("name"), str) or not p["name"].strip():
            errors.append(f"participants[{i}]: 'name' é obrigatório.")
            continue
        _check_texts(p, PARTICIPANT_FIELDS, f"participants[{i}]: '{{}}'", errors)
    return errors


def _apply(obj, block, fields, overwrite):
    """Copia os valores não vazios de `block` para `obj`; devolve os campos alterados."""
    changed = []
    for f in fields:
        value = _text(block.get(f), LIMITS.get(f))
        if not value:
            continue
        current = getattr(obj, f) or ""
        if current.strip() and not (overwrite and f not in PT_FIELDS):
            continue
        if current != value:
            setattr(obj, f, value)
            changed.append(f)
    return changed


class Command(BaseCommand):
    help = (
        "Preenche traduções (EN/ES) e textos PT em branco de shows, séries e participantes a partir de "
        "arquivos JSON de importação. Nunca altera nomes, episódios, eliminações nem cria participantes."
    )

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="+", help="Arquivos JSON ou pastas (todos os *.json da pasta)")
        parser.add_argument("--check", action="store_true", help="Mostra o que mudaria, sem gravar nada")
        parser.add_argument("--overwrite", action="store_true", help="Substitui traduções EN/ES já preenchidas")

    def handle(self, paths, check, overwrite, **options):
        loaded = []
        problems = []
        for path in _expand(paths):
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as exc:
                problems.append(f"Não consegui ler {path}: {exc}")
                continue
            errors = _validate(data)
            if errors:
                problems.append(f"JSON inválido em {path}:\n" + "\n".join(errors))
            loaded.append(data)
        if problems:
            raise CommandError("\n".join(problems))

        shows = {s.slug: s for s in RealityShow.objects.all()}
        series_all = {s.slug: s for s in Series.objects.all()}
        people = {}
        for p in Participant.objects.all():
            people.setdefault(p.show_id, {})[p.name] = p

        counts = {"shows": set(), "series": set(), "participants": set()}
        to_save = []
        for data in loaded:
            show_data = data["show"]
            series_data = show_data.get("series")
            if isinstance(series_data, dict):
                s_slug = series_slug(series_data)
                series = series_all.get(s_slug)
                if series is None:
                    self.stdout.write(self.style.WARNING(f"ignorado: série '{s_slug}' não existe no banco."))
                else:
                    changed = _apply(series, series_data, SHOW_FIELDS, overwrite)
                    if changed:
                        to_save.append((series, changed))
                        counts["series"].add(series.pk)
                        self.stdout.write(f"série '{s_slug}': {', '.join(changed)}")
            slug = show_slug(show_data)
            show = shows.get(slug)
            if show is None:
                self.stdout.write(self.style.WARNING(f"ignorado: show '{slug}' não existe no banco."))
                continue
            changed = _apply(show, show_data, SHOW_FIELDS, overwrite)
            if changed:
                to_save.append((show, changed))
                counts["shows"].add(show.pk)
                self.stdout.write(f"show '{slug}': {', '.join(changed)}")
            by_name = people.get(show.pk, {})
            updated = 0
            for p in data.get("participants") or []:
                name = _text(p["name"], 150)
                person = by_name.get(name)
                if person is None:
                    self.stdout.write(self.style.WARNING(f"ignorado: participante '{name}' não existe em '{slug}'."))
                    continue
                changed = _apply(person, p, PARTICIPANT_FIELDS, overwrite)
                if changed:
                    to_save.append((person, changed))
                    counts["participants"].add(person.pk)
                    updated += 1
            if updated:
                self.stdout.write(f"participantes de '{slug}': {updated} atualizados")

        if not check:
            with transaction.atomic():
                for obj, fields in to_save:
                    obj.save(update_fields=fields)

        self.stdout.write(self.style.SUCCESS(
            f"{len(counts['shows'])} shows, {len(counts['series'])} séries e "
            f"{len(counts['participants'])} participantes atualizados."
        ))
        if check:
            self.stdout.write("(--check: nada foi gravado)")
        self.report_gaps(shows, series_all, people)

    def report_gaps(self, shows, series_all, people):
        gaps = []
        for label, objects in (("série", series_all), ("show", shows)):
            for slug in sorted(objects):
                missing = [f for f in GAP_SHOW_FIELDS if not (getattr(objects[slug], f) or "").strip()]
                if missing:
                    gaps.append(f"Faltando tradução: {label} '{slug}' ({', '.join(missing)})")
        for slug in sorted(shows):
            group = people.get(shows[slug].pk, {}).values()
            incomplete = sum(
                1 for p in group if any(not (getattr(p, f) or "").strip() for f in PARTICIPANT_FIELDS)
            )
            if incomplete:
                gaps.append(f"Faltando tradução: participantes de '{slug}' ({incomplete} de {len(group)})")
        if gaps:
            for line in gaps:
                self.stdout.write(self.style.WARNING(line))
        else:
            self.stdout.write(self.style.SUCCESS("Todos os shows, séries e participantes têm textos em PT, EN e ES."))
