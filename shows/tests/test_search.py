import re

from django.urls import reverse

from shows.models import RealityShow

from .base import BaseShowTestCase
from .test_seasons import SeasonTestCase

HOME = "/"


def search_values(html):
    return re.findall(r'data-search="([^"]*)"', html)


def input_tag(html, input_id):
    m = re.search(r'<input[^>]*id="%s"[^>]*>' % input_id, html)
    return m.group(0) if m else ""


class HomeSearchTests(BaseShowTestCase):
    def test_search_input_rendered_hidden(self):
        resp = self.client.get(HOME, HTTP_ACCEPT_LANGUAGE="en")
        html = resp.content.decode()
        self.assertContains(resp, 'id="show-grid"')
        self.assertContains(resp, 'for="show-search"')
        self.assertContains(resp, "Search shows")
        tag = input_tag(html, "show-search")
        self.assertIn('type="search"', tag)
        self.assertIn("data-search-input", tag)
        self.assertIn('aria-controls="show-grid"', tag)
        self.assertRegex(tag, r"\shidden[\s>]")

    def test_no_input_without_shows(self):
        RealityShow.objects.all().delete()
        resp = self.client.get(HOME, HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "No reality shows yet.")
        self.assertNotContains(resp, "data-search-input")

    def test_cards_carry_search_text(self):
        resp = self.client.get(HOME)
        self.assertEqual(search_values(resp.content.decode()), ["Ilha"])

    def test_search_text_includes_description(self):
        RealityShow.objects.filter(pk=self.show.pk).update(description="Doze na ilha")
        resp = self.client.get(HOME)
        self.assertEqual(search_values(resp.content.decode()), ["Ilha Doze na ilha"])

    def test_search_text_escaped(self):
        RealityShow.objects.filter(pk=self.show.pk).update(name="Devil's Plan")
        resp = self.client.get(HOME)
        self.assertEqual(search_values(resp.content.decode()), ["Devil&#x27;s Plan"])

    def test_empty_message_hidden(self):
        resp = self.client.get(HOME, HTTP_ACCEPT_LANGUAGE="en")
        html = resp.content.decode()
        self.assertEqual(len(re.findall(r"<p[^>]*data-search-empty[^>]*hidden", html)), 1)
        self.assertContains(resp, "No matches.")


class HomeSeriesSearchTests(SeasonTestCase):
    def test_series_card_search_text(self):
        resp = self.client.get(HOME)
        values = search_values(resp.content.decode())
        self.assertEqual(values, ["Ilha", "Plano", "Solo 1"])
        self.assertNotIn("Plano 1", values)
        self.assertNotIn("Plano 2", values)

    def test_season_picker_has_no_search(self):
        resp = self.client.get("/series/plano/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "data-search-input")


class EpisodeSearchTests(BaseShowTestCase):
    def get_ep(self, ep):
        return self.client.get(ep.get_absolute_url(), HTTP_ACCEPT_LANGUAGE="en")

    def test_search_input_rendered_hidden(self):
        resp = self.get_ep(self.ep1)
        html = resp.content.decode()
        self.assertContains(resp, 'id="people-grid"')
        self.assertContains(resp, 'for="people-search"')
        self.assertContains(resp, "Search participants")
        tag = input_tag(html, "people-search")
        self.assertIn('type="search"', tag)
        self.assertIn("data-search-input", tag)
        self.assertIn('aria-controls="people-grid"', tag)
        self.assertRegex(tag, r"\shidden[\s>]")

    def test_search_text_same_at_every_episode(self):
        for ep in (self.ep1, self.ep2, self.ep3):
            with self.subTest(ep=ep.number):
                html = self.get_ep(ep).content.decode()
                # Order follows participants_at (in-game first); the set must not change.
                self.assertEqual(sorted(search_values(html)), ["Ana curta", "Bia curta", "Caio curta"])

    def test_search_text_excludes_long_description_and_status(self):
        values = search_values(self.get_ep(self.ep3).content.decode())
        self.assertEqual(len(values), 3)
        for v in values:
            for banned in ("longa", "Eliminated", "In the game", "EP"):
                self.assertNotIn(banned, v)

    def test_no_elimination_attributes(self):
        for ep in (self.ep1, self.ep3):
            with self.subTest(ep=ep.number):
                resp = self.get_ep(ep)
                self.assertContains(resp, "data-search-input")
                self.assertNotContains(resp, "data-out")
                self.assertNotContains(resp, "data-eliminated")
        resp = self.get_ep(self.ep2)
        self.assertEqual((resp.context["in_count"], resp.context["out_count"]), (2, 1))

    def test_empty_message_hidden(self):
        resp = self.get_ep(self.ep1)
        html = resp.content.decode()
        self.assertEqual(len(re.findall(r"<p[^>]*data-search-empty[^>]*hidden", html)), 1)
        self.assertContains(resp, "No matches.")


class SearchI18nTests(BaseShowTestCase):
    def test_strings_translated(self):
        for lang in ("pt-br", "es"):
            with self.subTest(lang=lang):
                self.client.post(reverse("set_language"), {"language": lang})
                self.assertContains(self.client.get(HOME), "Buscar programas")
                self.assertContains(
                    self.client.get(self.ep1.get_absolute_url()), "Buscar participantes"
                )
