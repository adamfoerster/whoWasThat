"""Página de perfil privada com a pontuação (plano 20261210-feature-photo-url-suggestions-voting, AC20/AC21)."""

from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth.models import User
from django.utils import timezone

from accounts.models import Profile
from shows.models import Participant, RealityShow

from .base import PASSWORD, AccountsTestCase

URL = "/accounts/profile/"
EN = {"HTTP_ACCEPT_LANGUAGE": "en"}
VERIFIED_AT = datetime(2026, 12, 1, 9, 0, tzinfo=dt_timezone.utc)
CAIO_NEW = "https://img.example.com/caio-new.jpg"
ANA_NEW = "https://img.example.com/ana-new.jpg"
BIA_NEW = "https://img.example.com/bia-new.jpg"


class ProfileTests(AccountsTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        RealityShow.objects.filter(pk=cls.show.pk).update(name_en="Island")
        cls.maria = cls.confirmed("maria")
        cls.v1, cls.v2, cls.v3, cls.v4, cls.v5, cls.v6, cls.v7 = (
            cls.confirmed(f"v{n}") for n in range(1, 8)
        )

    @classmethod
    def confirmed(cls, username):
        user = User.objects.create_user(username, password=PASSWORD)
        Profile.objects.create(user=user, email_verified_at=VERIFIED_AT)
        return user

    def suggest(self, user, participant, url, days=4):
        from shows.models import PhotoSuggestion

        s = PhotoSuggestion.objects.create(user=user, participant=participant, url=url)
        PhotoSuggestion.objects.filter(pk=s.pk).update(created_at=timezone.now() - timedelta(days=days))
        return s

    def vote(self, suggestion, users, is_real):
        from shows.models import PhotoVote

        for u in users:
            PhotoVote.objects.create(suggestion=suggestion, user=u, is_real=is_real)

    def get(self, user):
        self.client.force_login(user)
        return self.client.get(URL, **EN)

    def test_requires_login(self):
        resp = self.client.get(URL)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].startswith("/accounts/login/?next="), resp["Location"])

    def test_user_without_events_scores_zero(self):
        resp = self.get(self.user)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "joao")
        self.assertContains(resp, "Score: 0")

    def test_header_links_to_profile(self):
        resp = self.get(self.user)
        self.assertContains(resp, 'href="/accounts/profile/"')
        self.client.force_login(self.user)
        self.assertContains(self.client.get("/", **EN), 'href="/accounts/profile/"')

    def test_header_has_no_profile_link_for_anonymous(self):
        self.assertNotContains(self.client.get("/", **EN), 'href="/accounts/profile/"')

    def test_shows_email_confirmation_state(self):
        unconfirmed = self.get(self.user).content.decode()
        confirmed = self.get(self.maria).content.decode()
        self.assertNotEqual(
            unconfirmed.replace("joao", "X").replace("maria", "X"),
            confirmed.replace("joao", "X").replace("maria", "X"),
        )

    def test_lists_own_suggestions_with_status(self):
        self.suggest(self.maria, self.caio, CAIO_NEW, days=1)
        resp = self.get(self.maria)
        self.assertContains(resp, "Caio")
        self.assertContains(resp, "Island")
        self.assertContains(resp, "Pending")

    def test_only_own_data(self):
        s = self.suggest(self.maria, self.caio, CAIO_NEW)
        self.vote(s, (self.v1, self.v2, self.v3, self.v4), True)
        resp = self.get(self.user)
        self.assertContains(resp, "Score: 0")
        self.assertNotContains(resp, "Caio")
        self.assertNotContains(resp, "maria")
        self.assertNotContains(resp, "Score: 5")

    def test_score_sum(self):
        from shows.models import PhotoSuggestion

        a = self.suggest(self.maria, self.caio, CAIO_NEW)
        self.vote(a, (self.v1, self.v2, self.v3, self.v4), True)
        b = self.suggest(self.v1, self.ana, ANA_NEW)
        self.vote(b, (self.maria, self.v2, self.v3, self.v4), True)
        c = self.suggest(self.v5, self.bia, BIA_NEW)
        self.vote(c, (self.v6, self.v7, self.v1, self.v2), False)
        resp = self.get(self.maria)
        self.assertContains(resp, "Score: 6")
        self.assertContains(resp, "Published")
        self.assertEqual(PhotoSuggestion.objects.get(pk=c.pk).status, "rejected")
        resp = self.get(self.v5)
        self.assertContains(resp, "Score: -5")
        self.assertContains(resp, "Rejected")
        self.assertEqual(Participant.objects.get(pk=self.bia.pk).photo_url, "")
