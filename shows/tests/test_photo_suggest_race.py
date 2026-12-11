"""Round 2 (review SHOULD): the D8 duplicate rules hold at creation time, not only in the form.

A double-click can send two POSTs that both pass form validation before either row exists. The
creation helper re-checks under a participant lock, so the second one becomes a form error.
SQLite ignores select_for_update(); these tests cover the re-check, not the lock itself.
"""

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from shows.forms import PhotoSuggestionForm
from shows.models import PhotoSuggestion

from .base import BaseShowTestCase

URL_A = "https://img.example.com/caio-a.jpg"
URL_B = "https://img.example.com/caio-b.jpg"


class SuggestCreationRecheckTests(BaseShowTestCase):
    def pending(self):
        return PhotoSuggestion.objects.filter(participant=self.caio, status=PhotoSuggestion.PENDING)

    def test_helper_twice_same_user_creates_one_pending(self):
        PhotoSuggestion.objects.suggest(self.caio, self.user, URL_A)
        with self.assertRaises(ValidationError):
            PhotoSuggestion.objects.suggest(self.caio, self.user, URL_B)
        self.assertEqual(self.pending().count(), 1)

    def test_helper_same_url_other_user_refused(self):
        other = User.objects.create_user("outra", password="senha-forte-123")
        PhotoSuggestion.objects.suggest(self.caio, self.user, URL_A)
        with self.assertRaises(ValidationError):
            PhotoSuggestion.objects.suggest(self.caio, other, URL_A)
        self.assertEqual(self.pending().count(), 1)

    def test_raced_forms_both_valid_only_first_saves(self):
        """Both forms validate before either saves, as two concurrent requests would."""
        first = PhotoSuggestionForm({"url": URL_A}, participant=self.caio, user=self.user)
        second = PhotoSuggestionForm({"url": URL_B}, participant=self.caio, user=self.user)
        self.assertTrue(first.is_valid())
        self.assertTrue(second.is_valid())
        self.assertIsNotNone(first.save())
        self.assertIsNone(second.save())
        self.assertIn("url", second.errors)
        self.assertEqual(list(self.pending().values_list("url", flat=True)), [URL_A])
