import re

from django.conf import settings
from django.urls import reverse

from .base import BaseShowTestCase


class HeaderTests(BaseShowTestCase):
    def _get_home_en(self):
        self.client.post(reverse("set_language"), {"language": "en"})
        return self.client.get(reverse("shows:show_list"))

    def test_language_options_carry_short_code_and_name(self):
        resp = self._get_home_en()
        self.assertContains(
            resp,
            '<option value="en" data-short="EN" aria-label="English" selected>EN · English</option>'
        )
        self.assertContains(
            resp,
            '<option value="pt-br" data-short="PT" aria-label="Português">PT · Português</option>',
        )
        self.assertContains(
            resp,
            '<option value="es" data-short="ES" aria-label="Español">ES · Español</option>',
        )

    def test_language_switch_selects_new_language(self):
        resp = self.client.post(
            reverse("set_language"), {"language": "es", "next": "/"}, follow=True
        )
        self.assertContains(
            resp,
            '<option value="es" data-short="ES" aria-label="Español" selected>ES · Español</option>',
        )

    def test_progress_note_has_mobile_hide_class_for_anonymous(self):
        resp = self._get_home_en()
        self.assertContains(
            resp,
            '<span class="mono muted site-nav__note">Progress saved in this browser</span>',
        )

    def test_progress_note_absent_when_logged_in(self):
        self.client.force_login(self.user)
        resp = self._get_home_en()
        self.assertNotContains(resp, "Progress saved in this browser")
        self.assertContains(resp, "joao")

    def test_css_hides_progress_note_on_mobile(self):
        css = (settings.BASE_DIR / "shows/static/shows/css/app.css").read_text(encoding="utf-8")
        self.assertIsNotNone(
            re.search(
                r"@media \(max-width: 600px\) \{[^@]*\.site-nav__note \{ display: none; \}", css
            )
        )

    def test_js_uses_same_breakpoint_as_css(self):
        js = (settings.BASE_DIR / "shows/static/shows/js/progress.js").read_text(encoding="utf-8")
        self.assertTrue('matchMedia("(max-width: 600px)")' in js, "matchMedia breakpoint missing")
        self.assertTrue("dataset.short" in js, "dataset.short missing")
