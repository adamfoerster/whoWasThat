"""Textos de show/série/participante em PT-BR, EN e ES (plano 20261208-feature-show-translations)."""

import copy
import json
import os
import re
import tempfile

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from shows.models import Episode, Participant, RealityShow, Series, UserShowProgress

from .base import BaseShowTestCase
from .test_search import search_values

HOME = "/"


def show_index(html):
    m = re.search(r'<script id="show-index" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1)) if m else {}


def person_search(html, name):
    return [v for v in search_values(html) if v.startswith(name + " ") or v == name]


# --- AC1/AC2 -----------------------------------------------------------------
class LocalizedFieldTests(TestCase):
    def setUp(self):
        self.show = RealityShow(
            name="Ilha", slug="ilha", description="Doze na ilha", name_en="Island",
            name_es="Isla", description_en="Twelve on the island", description_es="",
        )

    def test_english_uses_en(self):
        with translation.override("en"):
            self.assertEqual(self.show.localized_name, "Island")
            self.assertEqual(self.show.localized_description, "Twelve on the island")

    def test_en_us_uses_primary_subtag(self):
        with translation.override("en-us"):
            self.assertEqual(self.show.localized_name, "Island")

    def test_spanish_falls_back_to_english(self):
        with translation.override("es"):
            self.assertEqual(self.show.localized_name, "Isla")
            self.assertEqual(self.show.localized_description, "Twelve on the island")

    def test_portuguese_and_none_use_base(self):
        for lang in ("pt-br", None):
            with self.subTest(lang=lang), translation.override(lang):
                self.assertEqual(self.show.localized_name, "Ilha")
                self.assertEqual(self.show.localized_description, "Doze na ilha")

    def test_whitespace_counts_as_blank(self):
        self.show.name_es = "   "
        with translation.override("es"):
            self.assertEqual(self.show.localized_name, "Island")
        self.show.name_en = ""
        with translation.override("es"):
            self.assertEqual(self.show.localized_name, "Ilha")

    def test_series_localized(self):
        series = Series(name="Ilhas", slug="ilhas", name_en="Islands", description="Série PT")
        with translation.override("es"):
            self.assertEqual(series.localized_name, "Islands")
            self.assertEqual(series.localized_description, "Série PT")
        with translation.override("pt-br"):
            self.assertEqual(series.localized_name, "Ilhas")

    def test_participant_localized(self):
        p = Participant(
            name="Ana", short_description="Bombeira, 29", short_description_en="Firefighter, 29",
            short_description_es="", long_description="PT longa", long_description_es="ES larga",
            long_description_en="",
        )
        with translation.override("es"):
            self.assertEqual(p.localized_short_description, "Firefighter, 29")
            self.assertEqual(p.localized_long_description, "ES larga")
        with translation.override("en"):
            self.assertEqual(p.localized_short_description, "Firefighter, 29")
            self.assertEqual(p.localized_long_description, "PT longa")
        with translation.override("pt-br"):
            self.assertEqual(p.localized_short_description, "Bombeira, 29")
            self.assertEqual(p.localized_long_description, "PT longa")

    def test_existing_rows_default_blank(self):
        show = RealityShow.objects.create(name="X", slug="x")
        p = Participant.objects.create(show=show, name="P")
        show.refresh_from_db()
        p.refresh_from_db()
        self.assertEqual(
            (show.name_en, show.name_es, show.description_en, show.description_es), ("", "", "", "")
        )
        self.assertEqual(
            (p.short_description_en, p.short_description_es, p.long_description_en, p.long_description_es),
            ("", "", "", ""),
        )
        self.assertEqual(Participant._meta.get_field("short_description_en").max_length, 200)
        self.assertEqual(Participant._meta.get_field("short_description_es").max_length, 200)


# --- AC3/AC4/AC7 -------------------------------------------------------------
class TranslatedHomeTests(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        RealityShow.objects.filter(pk=cls.show.pk).update(
            description="Doze na ilha", name_en="Island", name_es="Isla",
            description_en="Twelve on the island",
        )

    def get(self, lang):
        return self.client.get(HOME, HTTP_ACCEPT_LANGUAGE=lang)

    def test_english_card_name_description_search_and_index(self):
        resp = self.get("en")
        html = resp.content.decode()
        self.assertContains(resp, ">Island<")
        self.assertContains(resp, "Twelve on the island")
        self.assertContains(resp, 'data-show-name="Island"')
        self.assertContains(resp, 'data-search="Island Ilha Twelve on the island"')
        self.assertEqual(show_index(html)["ilha"]["name"], "Island")
        self.assertNotContains(resp, "Doze na ilha")

    def test_spanish_falls_back_to_english_description(self):
        resp = self.get("es")
        self.assertContains(resp, ">Isla<")
        self.assertContains(resp, 'data-search="Isla Ilha Twelve on the island"')

    def test_portuguese_keeps_pt(self):
        resp = self.get("pt-br")
        self.assertContains(resp, 'data-search="Ilha Doze na ilha"')
        self.assertNotContains(resp, "Island")

    def test_following_card_localized(self):
        UserShowProgress.objects.create(user=self.user, show=self.show, current_episode=self.ep2)
        self.client.force_login(self.user)
        resp = self.get("en")
        self.assertContains(resp, '<span class="follow-card__name">Island</span>')

    def test_sorted_by_localized_name(self):
        for name, slug, en in (("Abacate", "abacate", "Zucchini"), ("Bola", "bola", "Ball")):
            s = RealityShow.objects.create(name=name, slug=slug, name_en=en)
            Episode.objects.create(show=s, number=1)
        pt = self.get("pt-br").content.decode()
        self.assertLess(pt.index("Abacate"), pt.index("Bola"))
        en = self.get("en").content.decode()
        self.assertLess(en.index(">Ball<"), en.index(">Zucchini<"))

    def test_series_card_localized(self):
        series = Series.objects.create(
            name="Ilhas", slug="ilhas", name_en="Islands EN", description="PT série",
            description_en="Series EN",
        )
        for n in (1, 2):
            s = RealityShow.objects.create(name=f"Ilhas {n}", slug=f"ilhas-{n}", series=series, season_number=n)
            Episode.objects.create(show=s, number=1)
        resp = self.get("en")
        self.assertContains(resp, ">Islands EN<")
        self.assertContains(resp, 'data-search="Islands EN Ilhas Series EN"')


# --- AC5/AC6/AC7 -------------------------------------------------------------
class TranslatedPagesTests(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        RealityShow.objects.filter(pk=cls.show.pk).update(
            description="Doze na ilha", name_en="Island", description_en="Twelve on the island",
        )
        Participant.objects.filter(pk=cls.ana.pk).update(
            short_description_en="Short EN", long_description_en="Long EN", short_description_es="Corta ES",
        )

    def get_ep1(self, lang):
        return self.client.get("/shows/ilha/ep/1/", HTTP_ACCEPT_LANGUAGE=lang)

    def test_english_episode_page(self):
        resp = self.get_ep1("en")
        html = resp.content.decode()
        self.assertContains(resp, "<title>Island — EP 1</title>")
        self.assertContains(resp, '<h1 class="title">Island</h1>')
        self.assertContains(resp, "Twelve on the island")
        self.assertContains(resp, "Short EN")
        self.assertContains(resp, '<p class="detail__long">Long EN</p>')
        self.assertEqual(person_search(html, "Ana"), ["Ana Short EN"])
        for value in search_values(html):
            self.assertNotIn("Long EN", value)
            self.assertNotIn("Eliminated", value)

    def test_spanish_episode_page_falls_back(self):
        resp = self.get_ep1("es")
        self.assertContains(resp, "Corta ES")
        self.assertContains(resp, '<p class="detail__long">Long EN</p>')
        self.assertEqual(person_search(resp.content.decode(), "Ana"), ["Ana Corta ES"])

    def test_portuguese_episode_page(self):
        resp = self.get_ep1("pt-br")
        self.assertContains(resp, '<h1 class="title">Ilha</h1>')
        self.assertNotContains(resp, "Short EN")
        self.assertNotContains(resp, "Long EN")
        self.assertEqual(person_search(resp.content.decode(), "Ana"), ["Ana curta"])

    def test_participant_page_english(self):
        resp = self.client.get(f"/participants/{self.ana.pk}/?ep=1", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Short EN")
        self.assertContains(resp, '<p class="detail__long">Long EN</p>')
        self.assertContains(resp, '<h1 class="detail__name">Ana</h1>')

    def test_series_picker_and_back_link_spanish(self):
        series = Series.objects.create(name="Ilhas", slug="ilhas", name_es="Islas", description="PT série",
                                       description_es="Serie ES")
        for n in (1, 2):
            s = RealityShow.objects.create(name=f"Ilhas {n}", slug=f"ilhas-{n}", series=series, season_number=n)
            Episode.objects.create(show=s, number=1)
        resp = self.client.get("/series/ilhas/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(resp, '<h1 class="title">Islas</h1>')
        self.assertContains(resp, "<title>Islas · ")
        self.assertContains(resp, "Serie ES")
        resp = self.client.get("/shows/ilhas-1/ep/1/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(resp, "← Islas</a>")


# --- AC8 ---------------------------------------------------------------------
class TranslatedSpoilerTests(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        RealityShow.objects.filter(pk=cls.show.pk).update(name_en="Island", name_es="Isla")
        Participant.objects.filter(show=cls.show).update(
            short_description_en="Short EN", long_description_en="Long EN",
            short_description_es="Corta ES", long_description_es="Larga ES",
        )

    def test_english_ep1_has_no_elimination(self):
        resp = self.client.get("/shows/ilha/ep/1/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Island")
        self.assertNotContains(resp, "Eliminated · EP")

    def test_spanish_ep1_has_no_elimination(self):
        resp = self.client.get("/shows/ilha/ep/1/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(resp, "Isla")
        self.assertNotContains(resp, "Eliminado · EP")

    def test_english_ep2_shows_only_ep1_elimination(self):
        resp = self.client.get("/shows/ilha/ep/2/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Island")
        # Card + modal <template> for Bia.
        self.assertContains(resp, "Eliminated · EP 1", count=2)
        self.assertNotContains(resp, "Eliminated · EP 2")

    def test_participant_page_hides_later_elimination(self):
        resp = self.client.get(f"/participants/{self.caio.pk}/?ep=1", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Long EN")
        self.assertNotContains(resp, "Eliminated")


# --- AC9 ---------------------------------------------------------------------
BASE_IMPORT = {
    "show": {
        "name": "Ilha T", "name_en": "Island T", "description_en": "EN", "name_es": "Isla T",
        "description_es": "ES", "series": {"name": "Ilhas", "name_en": "Islands", "description_es": "Serie ES"},
        "season": 1,
    },
    "participants": [
        {"name": "Ana", "short_description": "curta", "long_description": "longa",
         "short_description_en": "short", "long_description_es": "larga"}
    ],
    "episodes": [{"number": 1}],
}


class TranslationImportTests(TestCase):
    def data(self):
        return copy.deepcopy(BASE_IMPORT)

    def run_import(self, data):
        from shows.importers import import_show

        return import_show(data, with_images=False).show

    def assert_stored(self):
        show = RealityShow.objects.get()
        self.assertEqual(
            (show.name, show.name_en, show.name_es, show.description_en, show.description_es),
            ("Ilha T", "Island T", "Isla T", "EN", "ES"),
        )
        series = Series.objects.get()
        self.assertEqual((series.name_en, series.description_es), ("Islands", "Serie ES"))
        ana = Participant.objects.get()
        self.assertEqual((ana.short_description_en, ana.long_description_es), ("short", "larga"))

    def test_translations_stored(self):
        self.run_import(self.data())
        self.assert_stored()

    def test_reimport_without_keys_keeps_values(self):
        self.run_import(self.data())
        data = self.data()
        for key in ("name_en", "name_es", "description_en", "description_es"):
            data["show"].pop(key)
        data["show"]["series"] = {"name": "Ilhas"}
        data["participants"][0] = {"name": "Ana", "short_description": "curta", "long_description": "longa"}
        self.run_import(data)
        self.assert_stored()

    def test_reimport_with_null_or_empty_keeps_values(self):
        self.run_import(self.data())
        for empty in (None, ""):
            with self.subTest(empty=empty):
                data = self.data()
                for key in ("name_en", "name_es", "description_en", "description_es"):
                    data["show"][key] = empty
                data["show"]["series"]["name_en"] = empty
                data["show"]["series"]["description_es"] = empty
                data["participants"][0]["short_description_en"] = empty
                data["participants"][0]["long_description_es"] = empty
                self.run_import(data)
                self.assert_stored()

    def test_reimport_with_value_replaces(self):
        self.run_import(self.data())
        data = self.data()
        data["participants"][0]["short_description_en"] = "short 2"
        self.run_import(data)
        self.assertEqual(Participant.objects.get().short_description_en, "short 2")

    def test_long_values_are_cut(self):
        data = self.data()
        data["show"]["name_en"] = "x" * 200
        data["participants"][0]["short_description_es"] = "y" * 250
        self.run_import(data)
        self.assertEqual(RealityShow.objects.get().name_en, "x" * 150)
        self.assertEqual(Participant.objects.get().short_description_es, "y" * 200)

    def test_non_string_values_rejected(self):
        from shows.importers import ShowImportError

        cases = {
            "'show.name_en' precisa ser um texto.": lambda d: d["show"].__setitem__("name_en", 123),
            "'show.series.description_es' precisa ser um texto.":
                lambda d: d["show"]["series"].__setitem__("description_es", []),
            "participants[0]: 'long_description_es' precisa ser um texto.":
                lambda d: d["participants"][0].__setitem__("long_description_es", {}),
        }
        for message, mutate in cases.items():
            with self.subTest(message):
                data = self.data()
                mutate(data)
                with self.assertRaises(ShowImportError) as ctx:
                    self.run_import(data)
                self.assertIn(message, str(ctx.exception))
                self.assertEqual(RealityShow.objects.count(), 0)
                self.assertEqual(Series.objects.count(), 0)

    def test_import_command_check_reports_error(self):
        data = self.data()
        data["show"]["name_en"] = 123
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            with self.assertRaises(CommandError) as ctx:
                call_command("import_show", path, "--check")
        self.assertIn("'show.name_en' precisa ser um texto.", str(ctx.exception))
        self.assertEqual(RealityShow.objects.count(), 0)


# --- AC15 --------------------------------------------------------------------
class TranslatedAdminTests(BaseShowTestCase):
    def setUp(self):
        admin = User.objects.create_superuser("admin", "a@example.com", "senha-forte-123")
        self.client.force_login(admin)

    def test_show_change_form_has_fields(self):
        resp = self.client.get(reverse("admin:shows_realityshow_change", args=[self.show.pk]))
        self.assertContains(resp, 'name="name_en"')
        self.assertContains(resp, 'name="description_es"')
        self.assertContains(resp, 'name="participants-0-long_description_es"')

    def test_series_change_form_has_fields(self):
        series = Series.objects.create(name="Ilhas", slug="ilhas")
        resp = self.client.get(reverse("admin:shows_series_change", args=[series.pk]))
        self.assertContains(resp, 'name="name_es"')

    def test_participant_change_form_has_fields(self):
        resp = self.client.get(reverse("admin:shows_participant_change", args=[self.ana.pk]))
        self.assertContains(resp, 'name="short_description_en"')

    def test_changelist_searches_translated_names(self):
        RealityShow.objects.filter(pk=self.show.pk).update(name_en="Island")
        resp = self.client.get(reverse("admin:shows_realityshow_changelist"), {"q": "Island"})
        self.assertContains(resp, ">Ilha<")
        Series.objects.create(name="Ilhas", slug="ilhas", name_es="Islas")
        resp = self.client.get(reverse("admin:shows_series_changelist"), {"q": "Islas"})
        self.assertContains(resp, ">Ilhas<")


# --- Sugestões de foto (plano 20261210-feature-photo-url-suggestions-voting, AC37) ---
class PhotoSuggestionTranslationTests(TestCase):
    def test_photo_strings_translated(self):
        for msgid, pt, es in (
            ("Suggest a photo", "Sugerir uma foto", "Sugerir una foto"),
            ("Review photos", "Revisar fotos", "Revisar fotos"),
            ("Score", "Pontuação", "Puntuación"),
        ):
            for lang, text in (("pt-br", pt), ("es", es), ("en", msgid)):
                with self.subTest(msgid=msgid, lang=lang), translation.override(lang):
                    self.assertEqual(translation.gettext(msgid), text)


# --- Pré-visualização e foto pendente esmaecida (plano 20261211-feature-photo-suggestion-preview-ghost, AC18) ---
class PhotoGhostTranslationTests(TestCase):
    def test_preview_and_ghost_strings_translated(self):
        for msgid, pt, es in (
            ("Your suggestion", "Sua sugestão", "Tu sugerencia"),
            ("Preview", "Pré-visualização", "Vista previa"),
            (
                "This link didn't load an image. Check that it is a direct link to a photo.",
                "Este link não carregou uma imagem. Confira se é o link direto de uma foto.",
                "Este enlace no cargó una imagen. Comprueba que sea el enlace directo a una foto.",
            ),
            (
                "Until then, only you will see it, faded, on the episode pages.",
                "Até lá, só você a verá, esmaecida, nas páginas dos episódios.",
                "Hasta entonces, solo tú la verás, atenuada, en las páginas de los episodios.",
            ),
        ):
            for lang, text in (("pt-br", pt), ("es", es), ("en", msgid)):
                with self.subTest(msgid=msgid, lang=lang), translation.override(lang):
                    self.assertEqual(translation.gettext(msgid), text)
