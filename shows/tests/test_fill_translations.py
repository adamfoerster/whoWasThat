"""Comando fill_translations e dados de tradução do repositório (plano 20261208-feature-show-translations)."""

import copy
import io
import json
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils.text import slugify

from shows.models import Episode, Participant, RealityShow, Series

from .base import BaseShowTestCase

ALL_COMPLETE = "Todos os shows, séries e participantes têm textos em PT, EN e ES."


def participant(name, **extra):
    return {
        "name": name,
        "short_description_en": f"{name} EN",
        "short_description_es": f"{name} ES",
        "long_description_en": f"{name} long EN",
        "long_description_es": f"{name} larga ES",
        **extra,
    }


FILE_A = {
    "show": {
        "name": "Ilha", "slug": "ilha", "name_en": "Island", "name_es": "Isla", "description": "PT nova",
        "description_en": "EN desc", "description_es": "ES desc",
    },
    # Ordem diferente do banco (Ana, Bia, Caio): o casamento é por nome.
    "participants": [
        participant("Caio"),
        participant("Ana", short_description="curta nova"),
        participant("Bia"),
    ],
    "episodes": [{"number": 1}],
}


class FillTranslationsCommandTests(BaseShowTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def write(self, name, data, folder=None):
        folder = folder or self.tmp
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return path

    def fill(self, *args):
        out = io.StringIO()
        call_command("fill_translations", *args, stdout=out, stderr=out)
        return out.getvalue()

    def file_a(self):
        return copy.deepcopy(FILE_A)

    def test_fills_blanks_and_reports_complete(self):
        self.assertEqual(RealityShow.objects.get(slug="ilha").description, "")
        output = self.fill(self.write("a.json", self.file_a()))
        show = RealityShow.objects.get(slug="ilha")
        self.assertEqual(show.name, "Ilha")
        self.assertEqual(show.description, "PT nova")
        self.assertEqual((show.name_en, show.name_es), ("Island", "Isla"))
        self.assertEqual((show.description_en, show.description_es), ("EN desc", "ES desc"))
        self.ana.refresh_from_db()
        self.caio.refresh_from_db()
        self.bia.refresh_from_db()
        self.assertEqual(self.ana.short_description_en, "Ana EN")
        self.assertEqual(self.ana.long_description_es, "Ana larga ES")
        self.assertEqual(self.caio.short_description_en, "Caio EN")
        self.assertEqual(self.bia.long_description_en, "Bia long EN")
        # PT não vazio não é preenchido.
        self.assertEqual(self.ana.short_description, "curta")
        self.assertIn("show 'ilha': description, name_en, name_es, description_en, description_es", output)
        self.assertIn("participantes de 'ilha': 3 atualizados", output)
        self.assertIn("1 shows, 0 séries e 3 participantes atualizados.", output)
        self.assertIn(ALL_COMPLETE, output)

    def test_keeps_existing_translations_unless_overwrite(self):
        RealityShow.objects.filter(slug="ilha").update(name_en="Ilha EN manual", description="PT antiga")
        Participant.objects.filter(pk=self.ana.pk).update(short_description_en="manual")
        path = self.write("a.json", self.file_a())
        self.fill(path)
        show = RealityShow.objects.get(slug="ilha")
        self.ana.refresh_from_db()
        self.assertEqual(show.name_en, "Ilha EN manual")
        self.assertEqual(self.ana.short_description_en, "manual")
        self.assertEqual(show.name_es, "Isla")

        self.fill(path, "--overwrite")
        show.refresh_from_db()
        self.ana.refresh_from_db()
        self.assertEqual(show.name_en, "Island")
        self.assertEqual(self.ana.short_description_en, "Ana EN")
        # --overwrite nunca troca PT nem o nome.
        self.assertEqual(show.name, "Ilha")
        self.assertEqual(show.description, "PT antiga")
        self.assertEqual(self.ana.short_description, "curta")

    def test_check_writes_nothing(self):
        output = self.fill(self.write("a.json", self.file_a()), "--check")
        show = RealityShow.objects.get(slug="ilha")
        self.ana.refresh_from_db()
        self.assertEqual(show.name_en, "")
        self.assertEqual(show.description, "")
        self.assertEqual(self.ana.short_description_en, "")
        self.assertIn("(--check: nada foi gravado)", output)
        self.assertIn("show 'ilha': ", output)

    def test_unknown_show_is_warning(self):
        data = self.file_a()
        data["show"]["slug"] = "nao-existe"
        output = self.fill(self.write("b.json", data))
        self.assertIn("ignorado: show 'nao-existe' não existe no banco.", output)
        self.assertEqual(RealityShow.objects.get(slug="ilha").name_en, "")

    def test_safety_reordered_extra_participant_and_different_episodes(self):
        data = self.file_a()
        data["participants"].append({"name": "Zeca", "short_description_en": "Z"})
        data["episodes"] = [{"number": 1, "title": "Novo", "eliminated": ["Ana"]}, {"number": 9}]
        output = self.fill(self.write("a.json", data))
        for p in (self.ana, self.bia, self.caio):
            p.refresh_from_db()
        self.assertIsNone(self.ana.eliminated_in)
        self.assertEqual(self.bia.eliminated_in, self.ep1)
        self.assertEqual(self.caio.eliminated_in, self.ep2)
        self.assertEqual(Participant.objects.count(), 3)
        self.assertEqual(Episode.objects.count(), 3)
        self.assertEqual(Episode.objects.get(pk=self.ep1.pk).title, "")
        self.assertEqual(self.ana.short_description_en, "Ana EN")
        self.assertEqual(self.bia.short_description_en, "Bia EN")
        self.assertEqual(self.caio.short_description_en, "Caio EN")
        self.assertIn("ignorado: participante 'Zeca' não existe em 'ilha'.", output)

    def test_directory_argument_processes_every_json(self):
        series = Series.objects.create(name="Ilhas", slug="ilhas")
        RealityShow.objects.create(
            name="Ilhas 1", slug="ilhas-1", series=series, season_number=1, description="PT",
            name_en="Isles 1", name_es="Islas 1", description_en="EN", description_es="ES",
        )
        folder = os.path.join(self.tmp, "dir")
        self.write("a.json", self.file_a(), folder)
        self.write("c.json", {
            "show": {
                "name": "Ilhas 1", "slug": "ilhas-1", "name_en": "Isles 1", "name_es": "Islas 1",
                "description": "PT", "description_en": "EN", "description_es": "ES", "season": 1,
                "series": {"name": "Ilhas", "slug": "ilhas", "name_en": "Isles", "name_es": "Islas",
                           "description": "Série PT", "description_en": "Series EN", "description_es": "Serie ES"},
            },
            "participants": [],
            "episodes": [{"number": 1}],
        }, folder)
        output = self.fill(folder)
        series.refresh_from_db()
        self.assertEqual((series.name, series.name_en, series.name_es), ("Ilhas", "Isles", "Islas"))
        self.assertEqual(series.description_es, "Serie ES")
        self.assertEqual(RealityShow.objects.get(slug="ilha").name_en, "Island")
        self.assertIn("1 shows, 1 séries e 3 participantes atualizados.", output)

    def test_invalid_file_aborts_whole_run(self):
        folder = os.path.join(self.tmp, "dir")
        self.write("a.json", self.file_a(), folder)
        bad = self.file_a()
        bad["participants"][0]["short_description_en"] = 5
        self.write("d.json", bad, folder)
        with self.assertRaises(CommandError):
            self.fill(folder)
        self.ana.refresh_from_db()
        self.assertEqual(RealityShow.objects.get(slug="ilha").name_en, "")
        self.assertEqual(self.ana.short_description_en, "")

    def test_gap_report(self):
        solo = RealityShow.objects.create(name="Solo", slug="solo")
        self.make_participant("Solo A", show=solo)
        self.make_participant("Solo B", show=solo)
        output = self.fill(self.write("a.json", self.file_a()))
        self.assertIn(
            "Faltando tradução: show 'solo' (name_en, name_es, description, description_en, description_es)",
            output,
        )
        self.assertIn("Faltando tradução: participantes de 'solo' (2 de 2)", output)
        self.assertNotIn("Faltando tradução: show 'ilha'", output)
        self.assertNotIn(ALL_COMPLETE, output)


# --- AC13 --------------------------------------------------------------------
SHOW_KEYS = ("name_en", "name_es", "description_en", "description_es")
PARTICIPANT_KEYS = {
    "short_description_en": "short_description",
    "short_description_es": "short_description",
    "long_description_en": "long_description",
    "long_description_es": "long_description",
}
SPOILER_WORDS = {
    "winner": ("venc",), "won the": ("venc",), "ganador": ("venc",),
    "champion": ("campeã", "campeão"), "campeón": ("campeã", "campeão"), "campeona": ("campeã", "campeão"),
    "finalist": ("final",), "finale": ("final",), "finalista": ("final",),
    "eliminated": ("eliminad",), "eliminad": ("eliminad",),
}


def _blank(value):
    return not isinstance(value, str) or not value.strip()


class RepoTranslationDataTests(TestCase):
    @classmethod
    def files(cls):
        base = Path(settings.BASE_DIR)
        return sorted((base / "imports").glob("*.json")) + [base / "docs" / "example_show.json"]

    def test_repo_files_carry_translations(self):
        from shows.importers import validate

        files = self.files()
        self.assertGreaterEqual(len(files), 13)
        failures = []
        series_values = {}
        for path in files:
            data = json.loads(path.read_text(encoding="utf-8"))
            errors = validate(data)
            if errors:
                failures.append(f"{path.name} / validate: {errors}")
            show = data.get("show", {})
            blocks = [("show", show)]
            if isinstance(show.get("series"), dict):
                blocks.append(("show.series", show["series"]))
                series = show["series"]
                slug = series.get("slug") or slugify(series.get("name") or "")
                series_values.setdefault(slug, {})[path.name] = tuple(series.get(k) for k in SHOW_KEYS)
            for label, block in blocks:
                for key in SHOW_KEYS:
                    if _blank(block.get(key)):
                        failures.append(f"{path.name} / {label} / {key}")
            for p in data.get("participants", []):
                for key, pt_key in PARTICIPANT_KEYS.items():
                    pt = p.get(pt_key) or ""
                    value = p.get(key)
                    if pt.strip() and _blank(value):
                        failures.append(f"{path.name} / {p.get('name')} / {key}")
                        continue
                    if isinstance(value, str):
                        lower, pt_lower = value.lower(), pt.lower()
                        for word, pt_equivalents in SPOILER_WORDS.items():
                            if word in lower and not any(eq in pt_lower for eq in pt_equivalents):
                                failures.append(f"{path.name} / {p.get('name')} / {key} / spoiler '{word}'")
        for slug, per_file in series_values.items():
            if len(set(per_file.values())) > 1:
                failures.append(f"series '{slug}' differs across files: {per_file}")
        self.assertEqual(failures, [], f"{len(failures)} problems:\n" + "\n".join(failures[:300]))
