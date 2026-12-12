"""Indicador de carregamento entre páginas (plano 20261212-feature-page-loading-indicator)."""

import re
from pathlib import Path

from django.conf import settings
from django.urls import reverse

from .base import BaseShowTestCase

APP_CSS = Path(settings.BASE_DIR) / "shows" / "static" / "shows" / "css" / "app.css"
PROGRESS_JS = Path(settings.BASE_DIR) / "shows" / "static" / "shows" / "js" / "progress.js"

EXPECTED_EN_HTML = (
    '<div class="page-loading" role="status" data-page-loading data-label="Loading…">'
    '<span class="page-loading__bar" aria-hidden="true"></span>'
    '<span class="page-loading__spinner" aria-hidden="true"></span>'
    '<span class="visually-hidden" data-page-loading-text></span>'
    "</div>"
)


def loader_fragment(html):
    m = re.search(r'<div class="page-loading".*?</div>', html, re.S)
    return m.group(0) if m else None


class PageLoadingBase(BaseShowTestCase):
    def set_lang(self, code):
        self.client.post(reverse("set_language"), {"language": code})

    def get_html(self, url):
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def ep_url(self, number):
        return reverse("shows:episode_detail", args=["ilha", number])


# --- AC1 ---------------------------------------------------------------------
class PageLoadingMarkupTests(PageLoadingBase):
    def setUp(self):
        self.set_lang("en")

    def test_present_on_home_anonymous(self):
        resp = self.client.get("/")
        self.assertContains(resp, EXPECTED_EN_HTML, count=1, html=True)

    def test_present_on_episode_logged_in(self):
        self.client.force_login(self.user)
        resp = self.client.get(self.ep_url(1))
        self.assertContains(resp, EXPECTED_EN_HTML, count=1, html=True)

    def test_present_on_participant_page(self):
        resp = self.client.get(reverse("shows:participant_detail", args=[self.ana.pk]) + "?ep=1")
        self.assertContains(resp, EXPECTED_EN_HTML, count=1, html=True)

    def test_present_on_login_page(self):
        resp = self.client.get(reverse("login"))
        self.assertContains(resp, EXPECTED_EN_HTML, count=1, html=True)

    def test_present_on_profile_page_logged_in(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("profile"))
        self.assertContains(resp, EXPECTED_EN_HTML, count=1, html=True)

    def test_text_span_empty_and_after_main(self):
        html = self.get_html("/")
        self.assertRegex(html, r'</main>\s*<div class="page-loading"')
        self.assertIn('<span class="visually-hidden" data-page-loading-text></span>', html)


# --- AC2 ---------------------------------------------------------------------
class PageLoadingTranslationTests(PageLoadingBase):
    def test_pt_br(self):
        self.set_lang("pt-br")
        self.assertContains(self.client.get("/"), 'data-label="Carregando…"', count=1)

    def test_es(self):
        self.set_lang("es")
        self.assertContains(self.client.get("/"), 'data-label="Cargando…"', count=1)

    def test_en(self):
        self.set_lang("en")
        self.assertContains(self.client.get("/"), 'data-label="Loading…"', count=1)


# --- AC3 (spoiler) -----------------------------------------------------------
class PageLoadingSpoilerTests(PageLoadingBase):
    def setUp(self):
        self.set_lang("en")

    def test_fragment_identical_across_episodes_and_home(self):
        home = loader_fragment(self.get_html("/"))
        ep1 = loader_fragment(self.get_html(self.ep_url(1)))
        ep3 = loader_fragment(self.get_html(self.ep_url(3)))
        self.assertIsNotNone(home)
        self.assertEqual(home, ep1)
        self.assertEqual(ep1, ep3)

    def test_fragment_has_no_show_data(self):
        frag = loader_fragment(self.get_html(self.ep_url(1)))
        self.assertIsNotNone(frag)
        for needle in ("Bia", "Caio", "Ana", "ilha", "/ep/", "EP"):
            self.assertNotIn(needle, frag)

    def test_ep1_still_hides_caio_elimination(self):
        # Guarda de regressão: passa no código atual de propósito.
        resp = self.client.get(self.ep_url(1))
        self.assertContains(resp, "Caio")
        self.assertNotContains(resp, "Eliminated · EP 2")
        self.assertNotContains(resp, "Eliminated · EP")


# --- AC4 / AC5 (assets) ------------------------------------------------------
class PageLoadingAssetTests(BaseShowTestCase):
    longMessage = False  # não despejar o CSS/JS inteiro em cada falha

    def assertHas(self, needle, text, where):
        self.assertTrue(needle in text, f"{needle!r} not found in {where}")

    def assertMatches(self, pattern, text, where):
        self.assertTrue(re.search(pattern, text), f"/{pattern}/ not found in {where}")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.css = APP_CSS.read_text(encoding="utf-8")
        cls.js = PROGRESS_JS.read_text(encoding="utf-8")

    def loading_blocks(self):
        return [
            (sel, body)
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css)
            if ".page-loading" in sel
        ]

    def test_css_tokens_only(self):
        blocks = self.loading_blocks()
        self.assertTrue(blocks, "no .page-loading rules in app.css")
        for sel, body in blocks:
            self.assertIsNone(re.search(r"#[0-9A-Fa-f]{3,8}\b", body), sel)
            self.assertNotIn("rgb(", body, sel)
        self.assertIn("var(--accent)", "".join(body for _, body in blocks))

    def test_css_fixed_and_non_blocking(self):
        m = re.search(r"\.page-loading \{([^}]*)\}", self.css)
        self.assertIsNotNone(m)
        self.assertIn("position: fixed;", m.group(1))
        self.assertIn("pointer-events: none", m.group(1))

    def test_css_reduced_motion(self):
        self.assertMatches(
            r"@media \(prefers-reduced-motion: reduce\) \{[^@]*\.page-loading__bar[^@]*animation: none",
            self.css, "app.css",
        )
        self.assertMatches(
            r"@media \(prefers-reduced-motion: reduce\) \{[^@]*\.page-loading__spinner[^@]*animation: none",
            self.css, "app.css",
        )

    def test_css_hidden_until_loading(self):
        self.assertHas("html.is-page-loading", self.css, "app.css")
        hidden = r"(opacity: 0;|display: none;|visibility: hidden;)"
        self.assertMatches(r"\.page-loading__bar \{[^}]*" + hidden, self.css, "app.css")
        self.assertMatches(r"\.page-loading__spinner \{[^}]*" + hidden, self.css, "app.css")

    def test_js_hooks(self):
        for needle in (
            "LOADING_DELAY_MS = 150",
            '"pageshow"',
            '"pagehide"',
            "defaultPrevented",
            "metaKey",
            "ctrlKey",
            "shiftKey",
            "altKey",
            "button",
            '"dialog"',
            "download",
            "target",
            "data-no-loading",
            "[data-page-loading]",
        ):
            self.assertHas(needle, self.js, "progress.js")
        self.assertMatches(r'addEventListener\("pageshow", hideLoading\)', self.js, "progress.js")
        self.assertMatches(r'addEventListener\("pagehide", hideLoading\)', self.js, "progress.js")

    def test_js_shows_before_programmatic_navigation(self):
        self.assertMatches(r"showLoading\(\);\s*window\.location\.href = a\.href", self.js, "progress.js")
        self.assertMatches(r"showLoading\(\);\s*s\.form\.submit\(\)", self.js, "progress.js")
