"""Pré-visualização da foto sugerida + foto pendente do próprio autor esmaecida ("ghost").

Plano 20261211-feature-photo-suggestion-preview-ghost.
"""

import re
from datetime import timedelta

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from shows.models import Participant

from .base import CAIO_URL
from .test_photo_suggestions import EN, NEW_URL, NOW, PhotoSuggestionTestCase

V1_URL = "https://img.example.com/caio-v1.jpg"
GHOST = (
    f'<img class="photo-ghost" src="{NEW_URL}" alt="" loading="lazy" '
    'referrerpolicy="no-referrer" data-img-fallback>'
)
BADGE = '<span class="photo-ghost__badge">Your suggestion</span>'
EP1 = "/shows/ilha/ep/1/"
EP3 = "/shows/ilha/ep/3/"


class GhostTestCase(PhotoSuggestionTestCase):
    def pending(self, user, participant, url=NEW_URL):
        """Sugestão de 1 dia no relógio real: o resolve_due() das views a deixa pendente."""
        return self.make_suggestion(user, participant, url, age=timedelta(days=1), now=timezone.now())

    def participant_url(self, p=None):
        return f"/participants/{(p or self.caio).pk}/?ep=1"

    def html(self, url, user=None):
        if user is not None:
            self.client.force_login(user)
        else:
            self.client.logout()
        resp = self.client.get(url, **EN)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()


# --- AC1/AC2 -----------------------------------------------------------------
class SuggestPreviewMarkupTests(GhostTestCase):
    def preview_img(self, html):
        m = re.search(r"<img[^>]*data-preview-img[^>]*>", html)
        self.assertIsNotNone(m, "no <img data-preview-img>")
        return m.group(0)

    def test_preview_block(self):
        html = self.html(self.suggest_url(ep=1), self.maria)
        self.assertIn('<div class="photo-compare" data-photo-preview>', html)
        for marker in ("data-photo-preview", "data-preview-img", "data-preview-input", "data-preview-error"):
            self.assertIn(marker, html)
        img = self.preview_img(html)
        self.assertIn('referrerpolicy="no-referrer"', img)
        self.assertIn('alt=""', img)
        self.assertIn("hidden", img)
        self.assertNotIn("src=", img)
        self.assertNotIn("data-img-fallback", img)
        err = re.search(r"<p[^>]*data-preview-error[^>]*>", html)
        self.assertIsNotNone(err)
        self.assertIn('role="status"', err.group(0))
        self.assertIn("hidden", err.group(0))
        self.assertRegex(html, r'<input[^>]*name="url"[^>]*data-preview-input|<input[^>]*data-preview-input[^>]*name="url"')
        self.assertIn("Current photo", html)
        self.assertIn("Preview", html)

    def test_current_photo_not_ghosted(self):
        self.pending(self.maria, self.caio)
        html = self.html(self.suggest_url(ep=1), self.maria)
        self.assertIn("data-photo-preview", html)
        self.assertNotIn("photo-ghost", html)
        self.assertIn(CAIO_URL, html)

    def test_preview_on_400(self):
        self.client.force_login(self.maria)
        resp = self.client.post(self.suggest_url(ep=1), {"url": "http://x.com/a.jpg"}, **EN)
        self.assertEqual(resp.status_code, 400)
        self.assertContains(resp, "data-preview-img", status_code=400)
        self.assertContains(resp, "data-preview-input", status_code=400)
        self.assertContains(resp, 'value="http://x.com/a.jpg"', status_code=400)


# --- AC5/AC6 -----------------------------------------------------------------
class GhostTests(GhostTestCase):
    def test_submitter_sees_ghost(self):
        self.pending(self.maria, self.caio)
        ep1 = self.html(EP1, self.maria)
        self.assertEqual(ep1.count(GHOST + BADGE), 2)
        self.assertIn(f'src="{CAIO_URL}"', ep1)
        page = self.html(self.participant_url(), self.maria)
        self.assertEqual(page.count(GHOST + BADGE), 1)
        self.assertIn(f'src="{CAIO_URL}"', page)

    def test_only_suggested_participant(self):
        self.pending(self.maria, self.caio)
        ep1 = self.html(EP1, self.maria)
        self.assertEqual(ep1.count("photo-ghost"), 4)
        self.assertEqual(ep1.count('class="photo-ghost"'), 2)
        self.assertEqual(ep1.count('class="photo-ghost__badge"'), 2)
        self.assertRegex(ep1, r'<span class="person__photo tint-\d+">A<img [^>]*data-img-fallback></span>')
        self.assertRegex(ep1, r'<span class="person__photo tint-\d+">B<img [^>]*data-img-fallback></span>')


# --- AC7/AC8 -----------------------------------------------------------------
class GhostPrivacyTests(GhostTestCase):
    def test_others_never_see_pending(self):
        self.pending(self.maria, self.caio)
        for user in (None, self.user, self.v1):
            for url in (EP1, EP3, self.participant_url()):
                with self.subTest(user=user and user.username, url=url):
                    html = self.html(url, user)
                    self.assertNotIn(NEW_URL, html)
                    self.assertNotIn("photo-ghost", html)
                    self.assertIn(CAIO_URL, html)

    def test_each_author_sees_only_own(self):
        self.pending(self.maria, self.caio, NEW_URL)
        self.pending(self.v1, self.caio, V1_URL)
        for user, own, other in ((self.maria, NEW_URL, V1_URL), (self.v1, V1_URL, NEW_URL)):
            for url in (EP1, self.participant_url()):
                with self.subTest(user=user.username, url=url):
                    html = self.html(url, user)
                    self.assertIn(f'<img class="photo-ghost" src="{own}"', html)
                    self.assertNotIn(other, html)


# --- AC9/AC10 ----------------------------------------------------------------
class GhostSpoilerTests(GhostTestCase):
    CAIO_SPAN = re.compile(
        r'<span class="person__photo tint-\d+">C<img src="' + re.escape(CAIO_URL) + r'".*?</span></span>'
    )

    def test_ghost_identical_across_episodes(self):
        self.pending(self.maria, self.caio)
        spans = []
        for url in (EP1, EP3):
            m = self.CAIO_SPAN.search(self.html(url, self.maria))
            self.assertIsNotNone(m, url)
            self.assertIn(GHOST + BADGE, m.group(0))
            spans.append(m.group(0))
        self.assertEqual(spans[0], spans[1])

    def test_no_status_leak_at_ep1(self):
        anon = self.html(EP1)
        self.assertEqual(anon.count("status--out"), 0)
        self.pending(self.maria, self.caio)
        html = self.html(EP1, self.maria)
        self.assertIn(GHOST, html)
        self.assertEqual(html.count("status--out"), 0)
        self.assertNotIn("is-out", html)


# --- AC11 --------------------------------------------------------------------
class GhostScopeTests(GhostTestCase):
    def test_not_on_review_suggest_profile(self):
        self.pending(self.v1, self.caio, V1_URL)
        self.pending(self.maria, self.caio, NEW_URL)
        review = self.html("/photos/review/", self.v1)
        self.assertIn(NEW_URL, review)
        self.assertNotIn("photo-ghost", review)
        for url in (self.suggest_url(ep=1), "/accounts/profile/"):
            with self.subTest(url=url):
                self.assertNotIn("photo-ghost", self.html(url, self.maria))


# --- AC12-AC15 ---------------------------------------------------------------
class GhostLifecycleTests(GhostTestCase):
    PUBLISHED = (
        f'<img src="{NEW_URL}" alt="" loading="lazy" referrerpolicy="no-referrer" data-img-fallback>'
    )

    def test_after_publish(self):
        s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=3))
        self.vote(s, (self.v1, self.v2, self.v3, self.v4), True)
        self.assertEqual(self.resolve(NOW), (1, 0))
        html = self.html(EP1, self.maria)
        self.assertNotIn("photo-ghost", html)
        self.assertIn(self.PUBLISHED, html)

    def test_after_reject(self):
        s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=3))
        self.vote(s, (self.v1,), True)
        self.vote(s, (self.v2, self.v3, self.v4), False)
        self.assertEqual(self.resolve(NOW), (0, 1))
        html = self.html(EP1, self.maria)
        self.assertNotIn("photo-ghost", html)
        self.assertNotIn(NEW_URL, html)
        self.assertIn(CAIO_URL, html)

    def test_lazy_resolution_before_lookup(self):
        s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=4), now=timezone.now())
        self.vote(s, (self.v1, self.v2, self.v3, self.v4), True)
        html = self.html(EP1, self.maria)
        self.assertEqual(self.status(s), "published")
        self.assertNotIn("photo-ghost", html)
        self.assertIn(self.PUBLISHED, html)

    def test_equal_url_no_ghost(self):
        self.pending(self.maria, self.caio, NEW_URL)
        Participant.objects.filter(pk=self.caio.pk).update(photo_url=NEW_URL)
        for url in (EP1, self.participant_url()):
            with self.subTest(url=url):
                html = self.html(url, self.maria)
                self.assertNotIn("photo-ghost", html)
                self.assertIn(self.PUBLISHED, html)


# --- AC16 --------------------------------------------------------------------
class GhostQueryTests(GhostTestCase):
    def capture(self, url, user=None):
        if user is not None:
            self.client.force_login(user)
        else:
            self.client.logout()
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get(url, **EN)
        self.assertEqual(resp.status_code, 200)
        n = sum("shows_photosuggestion" in q["sql"] for q in ctx.captured_queries)
        return n, len(ctx.captured_queries), resp.content.decode()

    def test_one_query_no_n_plus_one(self):
        self.pending(self.maria, self.caio)
        n, _, _ = self.capture(EP1)
        self.assertEqual(n, 1)
        n, total_one, html = self.capture(EP1, self.maria)
        self.assertIn(GHOST, html)
        self.assertEqual(n, 2)
        n, _, _ = self.capture(self.participant_url())
        self.assertEqual(n, 1)
        n, _, html = self.capture(self.participant_url(), self.maria)
        self.assertIn(GHOST, html)
        self.assertEqual(n, 2)

        self.pending(self.maria, self.ana, "https://img.example.com/ana-new.jpg")
        self.pending(self.maria, self.bia, "https://img.example.com/bia-new.jpg")
        n, total_three, html = self.capture(EP1, self.maria)
        self.assertEqual(html.count('class="photo-ghost"'), 6)
        self.assertEqual(n, 2)
        self.assertEqual(total_three, total_one)
