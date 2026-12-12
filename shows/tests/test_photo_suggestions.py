"""Sugestões de foto com votação e pontuação (plano 20261210-feature-photo-url-suggestions-voting).

Os modelos novos são importados dentro das funções (como o importador em test_core), para que cada
teste falhe sozinho enquanto a implementação não existe.
"""

import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from accounts.models import Profile
from shows.models import Participant, RealityShow

from .base import CAIO_URL, TEMP_MEDIA, BaseShowTestCase

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=dt_timezone.utc)
VERIFIED_AT = datetime(2026, 12, 1, 9, 0, tzinfo=dt_timezone.utc)
NEW_URL = "https://img.example.com/caio-new.jpg"
EN = {"HTTP_ACCEPT_LANGUAGE": "en"}
SPOILERS = ("Eliminated", "In the game", "status--", "is-out", "EP ", "data-episode-number")


def models():
    from shows.models import PhotoSuggestion, PhotoVote, ScoreEvent

    return PhotoSuggestion, PhotoVote, ScoreEvent


class PhotoSuggestionTestCase(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        RealityShow.objects.filter(pk=cls.show.pk).update(name_en="Island", name_es="Isla")
        Participant.objects.filter(pk=cls.caio.pk).update(photo_url=CAIO_URL)
        cls.caio.refresh_from_db()
        Profile.objects.create(user=cls.user)  # joao: e-mail não confirmado
        cls.maria = cls.confirmed("maria")
        cls.v1, cls.v2, cls.v3, cls.v4, cls.v5, cls.v6, cls.v7 = (
            cls.confirmed(f"v{n}") for n in range(1, 8)
        )

    @classmethod
    def confirmed(cls, username):
        user = User.objects.create_user(username, password="senha-forte-123")
        Profile.objects.create(user=user, email_verified_at=VERIFIED_AT)
        return user

    # --- helpers ---

    def make_suggestion(self, user, participant, url=NEW_URL, age=timedelta(days=3), now=NOW):
        PhotoSuggestion, _, _ = models()
        s = PhotoSuggestion.objects.create(user=user, participant=participant, url=url)
        PhotoSuggestion.objects.filter(pk=s.pk).update(created_at=now - age)
        s.refresh_from_db()
        return s

    def vote(self, suggestion, users, is_real):
        _, PhotoVote, _ = models()
        for u in users:
            PhotoVote.objects.create(suggestion=suggestion, user=u, is_real=is_real)

    def score(self, user):
        _, _, ScoreEvent = models()
        return ScoreEvent.total_for(user)

    def resolve(self, now=NOW):
        PhotoSuggestion, _, _ = models()
        return PhotoSuggestion.objects.resolve_due(now=now)

    def status(self, suggestion):
        suggestion.refresh_from_db()
        return suggestion.status

    def caio_photo(self):
        return Participant.objects.get(pk=self.caio.pk).photo_url

    def suggest_url(self, pk=None, ep=None):
        url = f"/participants/{pk or self.caio.pk}/suggest-photo/"
        return f"{url}?ep={ep}" if ep is not None else url

    def vote_url(self, pk):
        return f"/photos/suggestions/{pk}/vote/"


# --- AC1 ---------------------------------------------------------------------
class SuggestLinkTests(PhotoSuggestionTestCase):
    def pages(self):
        return ("/shows/ilha/ep/1/", f"/participants/{self.caio.pk}/?ep=1")

    def test_link_hidden_for_anonymous(self):
        for url in self.pages():
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url, **EN), "suggest-photo")

    def test_link_hidden_for_unconfirmed(self):
        self.client.force_login(self.user)
        for url in self.pages():
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url, **EN), "suggest-photo")

    def test_link_shown_for_confirmed(self):
        self.client.force_login(self.maria)
        for url in self.pages():
            with self.subTest(url=url):
                resp = self.client.get(url, **EN)
                self.assertContains(resp, f"/participants/{self.caio.pk}/suggest-photo/?ep=1")
                self.assertContains(resp, "Suggest a photo")


# --- AC2-AC5 -----------------------------------------------------------------
class SuggestViewTests(PhotoSuggestionTestCase):
    def count(self):
        PhotoSuggestion, _, _ = models()
        return PhotoSuggestion.objects.count()

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(self.suggest_url())
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].startswith("/accounts/login/?next="), resp["Location"])

    def test_unconfirmed_gets_403_with_verify_link(self):
        self.client.force_login(self.user)
        resp = self.client.get(self.suggest_url(), **EN)
        self.assertEqual(resp.status_code, 403)
        self.assertContains(resp, "/accounts/verify/sent/", status_code=403)

    def test_confirmed_gets_form(self):
        self.client.force_login(self.maria)
        resp = self.client.get(self.suggest_url(ep=1), **EN)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'name="url"')
        self.assertContains(resp, "Caio")
        self.assertContains(resp, f'src="{CAIO_URL}"')

    def test_unknown_participant_404(self):
        self.client.force_login(self.maria)
        self.assertEqual(self.client.get(self.suggest_url(pk=99999)).status_code, 404)

    def test_creates_pending(self):
        PhotoSuggestion, _, _ = models()
        self.client.force_login(self.maria)
        resp = self.client.post(self.suggest_url(ep=1), {"url": NEW_URL})
        self.assertRedirects(resp, f"/participants/{self.caio.pk}/?ep=1", fetch_redirect_response=False)
        s = PhotoSuggestion.objects.get()
        self.assertEqual(s.status, "pending")
        self.assertEqual(s.user, self.maria)
        self.assertEqual(s.participant, self.caio)
        self.assertEqual(s.url, NEW_URL)
        self.assertIsNotNone(s.created_at)

    def test_success_message_shown(self):
        self.client.force_login(self.maria)
        resp = self.client.post(self.suggest_url(ep=1), {"url": NEW_URL}, follow=True, **EN)
        self.assertContains(resp, "Thanks! Other users will review your photo for at least 3 days.")

    def test_redirect_drops_non_numeric_ep(self):
        self.client.force_login(self.maria)
        resp = self.client.post(self.suggest_url(ep="abc"), {"url": NEW_URL})
        self.assertRedirects(resp, f"/participants/{self.caio.pk}/", fetch_redirect_response=False)

    def test_rejects_bad_urls(self):
        long_url = "https://a.com/" + "a" * 490
        self.assertEqual(len(long_url), 504)
        self.client.force_login(self.maria)
        for value in ("http://x.com/a.jpg", "not a url", "", long_url):
            with self.subTest(value=value):
                resp = self.client.post(self.suggest_url(), {"url": value})
                self.assertEqual(resp.status_code, 400)
                self.assertContains(resp, 'name="url"', status_code=400)
                self.assertEqual(self.count(), 0)

    def test_rejects_current_photo_url(self):
        self.client.force_login(self.maria)
        resp = self.client.post(self.suggest_url(), {"url": CAIO_URL})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(self.count(), 0)

    def test_rejects_same_url_already_pending(self):
        self.make_suggestion(self.maria, self.caio, NEW_URL)
        self.client.force_login(self.v1)
        resp = self.client.post(self.suggest_url(), {"url": NEW_URL})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(self.count(), 1)

    def test_rejects_second_pending_from_same_user(self):
        self.make_suggestion(self.maria, self.caio, NEW_URL)
        self.client.force_login(self.maria)
        resp = self.client.post(self.suggest_url(), {"url": "https://img.example.com/caio-other.jpg"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(self.count(), 1)

    def test_unconfirmed_post_creates_nothing(self):
        self.client.force_login(self.user)
        resp = self.client.post(self.suggest_url(), {"url": NEW_URL})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.count(), 0)


# --- AC6 ---------------------------------------------------------------------
class NoNetworkTests(PhotoSuggestionTestCase):
    def test_no_outbound_calls(self):
        PhotoSuggestion, PhotoVote, _ = models()
        boom = AssertionError("network")
        with mock.patch("urllib.request.urlopen", side_effect=boom), \
                mock.patch("socket.create_connection", side_effect=boom):
            self.client.force_login(self.maria)
            self.assertEqual(self.client.post(self.suggest_url(), {"url": NEW_URL}).status_code, 302)
            s = PhotoSuggestion.objects.get()
            self.client.force_login(self.v1)
            self.assertEqual(self.client.get("/photos/review/").status_code, 200)
            self.assertEqual(self.client.post(self.vote_url(s.pk), {"vote": "yes"}).status_code, 302)
            PhotoSuggestion.objects.filter(pk=s.pk).update(created_at=NOW - timedelta(days=3))
            self.vote(s, (self.v2, self.v3, self.v4), True)
            self.assertEqual(self.resolve(), (1, 0))
        self.assertEqual(self.status(s), "published")


# --- AC7 ---------------------------------------------------------------------
class ReviewPageTests(PhotoSuggestionTestCase):
    url = "/photos/review/"

    def test_anonymous_redirected(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].startswith("/accounts/login/"), resp["Location"])

    def test_unconfirmed_403(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_lists_others_unvoted(self):
        s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=1))
        self.client.force_login(self.maria)
        self.assertNotContains(self.client.get(self.url, **EN), NEW_URL)
        self.client.force_login(self.v1)
        self.assertContains(self.client.get(self.url, **EN), NEW_URL)
        self.vote(s, (self.v1,), True)
        self.assertNotContains(self.client.get(self.url, **EN), NEW_URL)
        self.client.force_login(self.v2)
        self.assertContains(self.client.get(self.url, **EN), NEW_URL)

    def test_resolved_not_listed(self):
        s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=1))
        PhotoSuggestion, _, _ = models()
        PhotoSuggestion.objects.filter(pk=s.pk).update(status="rejected")
        self.client.force_login(self.v1)
        self.assertNotContains(self.client.get(self.url, **EN), NEW_URL)

    def test_entry_content(self):
        self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=1))
        self.client.force_login(self.v1)
        resp = self.client.get(self.url, **EN)
        html = resp.content.decode()
        self.assertContains(resp, "Caio")
        self.assertContains(resp, "Island")
        self.assertContains(resp, f'src="{CAIO_URL}"')
        tags = re.findall(r"<img [^>]*>", html)
        suggested = [t for t in tags if f'src="{NEW_URL}"' in t]
        self.assertEqual(len(suggested), 1, tags)
        self.assertIn('alt=""', suggested[0])
        self.assertIn('referrerpolicy="no-referrer"', suggested[0])
        self.assertIn("data-img-fallback", suggested[0])
        self.assertRegex(html, r"Yes, it(&#x27;|&#39;|')s them")
        self.assertRegex(html, r"No, it isn(&#x27;|&#39;|')t")

    def test_oldest_first(self):
        old_url = "https://img.example.com/ana-old.jpg"
        self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(hours=5))
        self.make_suggestion(self.v2, self.ana, old_url, age=timedelta(days=2))
        self.client.force_login(self.v1)
        html = self.client.get(self.url, **EN).content.decode()
        self.assertIn(old_url, html)
        self.assertIn(NEW_URL, html)
        self.assertLess(html.index(old_url), html.index(NEW_URL))


# --- AC8-AC10 ----------------------------------------------------------------
class VoteTests(PhotoSuggestionTestCase):
    def setUp(self):
        self.s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=1))

    def post(self, user, vote="yes", pk=None):
        if user is not None:
            self.client.force_login(user)
        data = {} if vote is None else {"vote": vote}
        return self.client.post(self.vote_url(pk or self.s.pk), data)

    def votes(self):
        _, PhotoVote, _ = models()
        return PhotoVote.objects.filter(suggestion=self.s)

    def test_vote_yes_and_no(self):
        resp = self.post(self.v1, "yes")
        self.assertRedirects(resp, "/photos/review/", fetch_redirect_response=False)
        resp = self.post(self.v2, "no")
        self.assertRedirects(resp, "/photos/review/", fetch_redirect_response=False)
        self.assertTrue(self.votes().get(user=self.v1).is_real)
        self.assertFalse(self.votes().get(user=self.v2).is_real)
        self.assertEqual(self.votes().count(), 2)

    def test_duplicate_vote_409(self):
        self.post(self.v1, "yes")
        self.assertEqual(self.post(self.v1, "no").status_code, 409)
        self.assertEqual(self.votes().count(), 1)
        self.assertTrue(self.votes().get().is_real)

    def test_own_suggestion_403(self):
        self.assertEqual(self.post(self.maria, "yes").status_code, 403)
        self.assertEqual(self.votes().count(), 0)

    def test_resolved_suggestion_409(self):
        PhotoSuggestion, _, _ = models()
        PhotoSuggestion.objects.filter(pk=self.s.pk).update(status="published")
        self.assertEqual(self.post(self.v1, "yes").status_code, 409)
        self.assertEqual(self.votes().count(), 0)

    def test_invalid_or_missing_vote_400(self):
        for value in ("maybe", None):
            with self.subTest(vote=value):
                self.assertEqual(self.post(self.v1, value).status_code, 400)
        self.assertEqual(self.votes().count(), 0)

    def test_anonymous_redirected(self):
        resp = self.post(None, "yes")
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].startswith("/accounts/login/"), resp["Location"])
        self.assertEqual(self.votes().count(), 0)

    def test_unconfirmed_403(self):
        self.assertEqual(self.post(self.user, "yes").status_code, 403)
        self.assertEqual(self.votes().count(), 0)

    def test_unknown_id_404(self):
        self.assertEqual(self.post(self.v1, "yes", pk=99999).status_code, 404)

    def test_get_405(self):
        self.client.force_login(self.v1)
        self.assertEqual(self.client.get(self.vote_url(self.s.pk)).status_code, 405)

    def test_late_vote_allowed(self):
        PhotoSuggestion, _, _ = models()
        PhotoSuggestion.objects.filter(pk=self.s.pk).update(created_at=timezone.now() - timedelta(days=5))
        self.vote(self.s, (self.v1, self.v2), True)
        resp = self.post(self.v3, "yes")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.votes().count(), 3)
        self.assertEqual(self.status(self.s), "pending")


# --- AC11-AC17 ---------------------------------------------------------------
class ResolveTests(PhotoSuggestionTestCase):
    def setUp(self):
        self.s = self.make_suggestion(self.maria, self.caio, NEW_URL)

    def assertScores(self, expected):
        for user, points in expected:
            with self.subTest(user=user.username):
                self.assertEqual(self.score(user), points)

    def test_threshold_function(self):
        from shows.models import is_published_outcome

        self.assertTrue(is_published_outcome(3, 4))
        self.assertTrue(is_published_outcome(6, 8))
        self.assertFalse(is_published_outcome(5, 7))
        self.assertFalse(is_published_outcome(3, 3))

    def test_not_due(self):
        PhotoSuggestion, _, ScoreEvent = models()
        PhotoSuggestion.objects.filter(pk=self.s.pk).update(created_at=NOW - timedelta(hours=71))
        self.vote(self.s, (self.v1, self.v2, self.v3, self.v4), True)
        self.assertEqual(self.resolve(), (0, 0))
        self.assertEqual(self.status(self.s), "pending")
        self.assertEqual(ScoreEvent.objects.count(), 0)
        self.assertEqual(self.caio_photo(), CAIO_URL)

    def test_too_few_votes(self):
        _, _, ScoreEvent = models()
        self.vote(self.s, (self.v1, self.v2, self.v3), True)
        self.assertEqual(self.resolve(), (0, 0))
        self.assertEqual(self.status(self.s), "pending")
        self.assertEqual(ScoreEvent.objects.count(), 0)

    def test_publish_unanimous(self):
        self.vote(self.s, (self.v1, self.v2, self.v3, self.v4), True)
        self.assertEqual(self.resolve(), (1, 0))
        self.s.refresh_from_db()
        self.assertEqual(self.s.status, "published")
        self.assertEqual(self.s.previous_photo_url, CAIO_URL)
        self.assertIsNotNone(self.s.resolved_at)
        self.assertEqual(self.caio_photo(), NEW_URL)
        self.assertScores([(self.maria, 5), (self.v1, 1), (self.v2, 1), (self.v3, 1), (self.v4, 1)])

    def test_publish_80_percent(self):
        self.vote(self.s, (self.v1, self.v2, self.v3, self.v4), True)
        self.vote(self.s, (self.v5,), False)
        self.assertEqual(self.resolve(), (1, 0))
        self.assertEqual(self.status(self.s), "published")
        self.assertEqual(self.caio_photo(), NEW_URL)
        self.assertScores([(self.maria, 5), (self.v1, 1), (self.v2, 1), (self.v3, 1), (self.v4, 1), (self.v5, -1)])

    def test_publish_exactly_75_percent(self):
        self.vote(self.s, (self.v1, self.v2, self.v3), True)
        self.vote(self.s, (self.v4,), False)
        self.assertEqual(self.resolve(), (1, 0))
        self.assertEqual(self.status(self.s), "published")
        self.assertEqual(self.caio_photo(), NEW_URL)
        self.assertScores([(self.maria, 5), (self.v1, 1), (self.v2, 1), (self.v3, 1), (self.v4, -1)])

    def test_reject_half(self):
        self.vote(self.s, (self.v1, self.v2), True)
        self.vote(self.s, (self.v3, self.v4), False)
        self.assertEqual(self.resolve(), (0, 1))
        self.s.refresh_from_db()
        self.assertEqual(self.s.status, "rejected")
        self.assertIsNotNone(self.s.resolved_at)
        self.assertEqual(self.caio_photo(), CAIO_URL)
        self.assertScores([(self.maria, -5), (self.v1, -1), (self.v2, -1), (self.v3, 1), (self.v4, 1)])

    def test_reject_71_percent(self):
        # 5 * 4 = 20 < 7 * 3 = 21
        self.vote(self.s, (self.v1, self.v2, self.v3, self.v4, self.v5), True)
        self.vote(self.s, (self.v6, self.v7), False)
        self.assertEqual(self.resolve(), (0, 1))
        self.assertEqual(self.status(self.s), "rejected")
        self.assertEqual(self.caio_photo(), CAIO_URL)
        self.assertScores([
            (self.maria, -5), (self.v1, -1), (self.v2, -1), (self.v3, -1), (self.v4, -1), (self.v5, -1),
            (self.v6, 1), (self.v7, 1),
        ])

    def test_reject_minority(self):
        self.vote(self.s, (self.v1,), True)
        self.vote(self.s, (self.v2, self.v3, self.v4), False)
        self.assertEqual(self.resolve(), (0, 1))
        self.assertEqual(self.status(self.s), "rejected")
        self.assertEqual(self.caio_photo(), CAIO_URL)
        self.assertScores([(self.maria, -5), (self.v1, -1), (self.v2, 1), (self.v3, 1), (self.v4, 1)])

    def test_idempotent(self):
        _, _, ScoreEvent = models()
        self.vote(self.s, (self.v1, self.v2, self.v3, self.v4), True)
        self.assertEqual(self.resolve(), (1, 0))
        self.assertEqual(ScoreEvent.objects.count(), 5)
        self.assertEqual(self.resolve(), (0, 0))
        self.assertEqual(ScoreEvent.objects.count(), 5)
        self.assertEqual(self.score(self.maria), 5)

    def test_no_events_score_zero(self):
        self.assertEqual(self.score(self.v7), 0)


# --- AC18 --------------------------------------------------------------------
class LazyResolveTests(PhotoSuggestionTestCase):
    def test_pages_trigger_resolution(self):
        pages = (
            "/photos/review/",
            "/accounts/profile/",
            "/shows/ilha/ep/1/",
            f"/participants/{self.caio.pk}/?ep=1",
        )
        for page in pages:
            with self.subTest(page=page):
                PhotoSuggestion, PhotoVote, ScoreEvent = models()
                ScoreEvent.objects.all().delete()
                PhotoSuggestion.objects.all().delete()
                Participant.objects.filter(pk=self.caio.pk).update(photo_url=CAIO_URL)
                s = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=4), now=timezone.now())
                self.vote(s, (self.v1, self.v2, self.v3, self.v4), True)
                self.client.force_login(self.maria)
                self.assertEqual(self.client.get(page).status_code, 200)
                self.assertEqual(self.status(s), "published")


# --- AC19 --------------------------------------------------------------------
class CommandTests(PhotoSuggestionTestCase):
    def test_command(self):
        now = timezone.now()
        good = self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=4), now=now)
        self.vote(good, (self.v1, self.v2, self.v3, self.v4), True)
        bad = self.make_suggestion(self.maria, self.ana, "https://img.example.com/ana-x.jpg",
                                   age=timedelta(days=4), now=now)
        self.vote(bad, (self.v1, self.v2), True)
        self.vote(bad, (self.v3, self.v4), False)
        out = StringIO()
        call_command("resolve_photo_suggestions", stdout=out)
        self.assertIn("1 published, 1 rejected", out.getvalue())
        self.assertEqual(self.status(good), "published")
        self.assertEqual(self.status(bad), "rejected")


# --- AC22-AC25 ---------------------------------------------------------------
class PhotoSpoilerTests(PhotoSuggestionTestCase):
    def test_review_suggest_profile_hide_status(self):
        self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=1), now=timezone.now())
        pages = (
            (self.v1, "/photos/review/"),
            (self.maria, self.suggest_url(ep=1)),
            (self.maria, "/accounts/profile/"),
        )
        for user, url in pages:
            with self.subTest(url=url):
                self.client.force_login(user)
                resp = self.client.get(url, **EN)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, "Caio")
                for bad in SPOILERS:
                    self.assertNotContains(resp, bad)

    def test_suggest_page_links_only_current_episode(self):
        self.client.force_login(self.maria)
        resp = self.client.get(self.suggest_url(ep=1), **EN)
        html = resp.content.decode()
        self.assertTrue(
            f"/participants/{self.caio.pk}/?ep=1" in html or "/shows/ilha/ep/1/" in html,
            "no link back to episode 1",
        )
        for bad in ("/ep/2/", "/ep/3/", "?ep=2", "?ep=3"):
            self.assertNotIn(bad, html)

    def test_published_photo_same_at_all_episodes(self):
        s = self.make_suggestion(self.maria, self.caio, NEW_URL)
        self.vote(s, (self.v1, self.v2, self.v3, self.v4), True)
        self.assertEqual(self.resolve(), (1, 0))
        tag = (
            f'<img src="{NEW_URL}" alt="" loading="lazy" referrerpolicy="no-referrer" data-img-fallback>'
        )
        ep1 = self.client.get("/shows/ilha/ep/1/", **EN)
        ep3 = self.client.get("/shows/ilha/ep/3/", **EN)
        self.assertContains(ep1, tag)
        self.assertContains(ep3, tag)
        self.assertNotContains(ep1, CAIO_URL)
        self.assertNotContains(ep3, CAIO_URL)

    def test_pending_url_never_rendered_for_others(self):
        # O próprio autor vê a sua sugestão esmaecida (plano 20261211, coberto em test_photo_ghost).
        self.make_suggestion(self.maria, self.caio, NEW_URL, age=timedelta(days=1), now=timezone.now())
        pages = ("/shows/ilha/ep/1/", "/shows/ilha/ep/3/", f"/participants/{self.caio.pk}/?ep=1")
        for user in (None, self.v1, self.user):
            if user:
                self.client.force_login(user)
            for url in pages:
                with self.subTest(user=user and user.username, url=url):
                    resp = self.client.get(url, **EN)
                    self.assertContains(resp, CAIO_URL)
                    self.assertNotContains(resp, NEW_URL)


# --- AC34-AC36 ---------------------------------------------------------------
@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class PhotoSuggestionImportTests(PhotoSuggestionTestCase):
    BRUNA_1 = "https://img.example.com/bruna-1.jpg"
    BRUNA_2 = "https://img.example.com/bruna-2.jpg"
    COMMUNITY = "https://img.example.com/bruna-community.jpg"

    def data(self, bruna_url=None, flag=None):
        with open("docs/example_show.json", encoding="utf-8") as f:
            data = json.load(f)
        data["participants"][0]["photo_url"] = bruna_url
        if flag is not None:
            data["overwrite_photos"] = flag
        return data

    def bruna(self):
        return Participant.objects.get(show__slug="ilha-zero", name="Bruna Toledo")

    def test_published_photo_survives_reimport(self):
        from shows.importers import import_show

        import_show(self.data(self.BRUNA_1))
        s = self.make_suggestion(self.maria, self.bruna(), self.COMMUNITY)
        self.vote(s, (self.v1, self.v2, self.v3, self.v4), True)
        self.assertEqual(self.resolve(), (1, 0))
        self.assertEqual(self.bruna().photo_url, self.COMMUNITY)
        import_show(self.data(self.BRUNA_1))
        self.assertEqual(self.bruna().photo_url, self.COMMUNITY)
        import_show(self.data(self.BRUNA_1, flag=True))
        self.assertEqual(self.bruna().photo_url, self.BRUNA_1)

    def test_fill_translations_accepts_flag(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data(self.BRUNA_1, flag=True), f)
        try:
            call_command("fill_translations", path, "--check", stdout=StringIO())
        finally:
            os.remove(path)

    def test_admin_import_respects_flag(self):
        admin = User.objects.create_superuser("root", password="x-pass-123")
        self.client.force_login(admin)
        url = "/admin/shows/realityshow/import/"
        for data, expected in (
            (self.data(self.BRUNA_1), self.BRUNA_1),
            (self.data(self.BRUNA_2), self.BRUNA_1),
            (self.data(self.BRUNA_2, flag=True), self.BRUNA_2),
        ):
            resp = self.client.post(url, {"text": json.dumps(data), "with_images": "on"})
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(self.bruna().photo_url, expected)
