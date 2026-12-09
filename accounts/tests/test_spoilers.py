from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.tokens import email_verification_token

from .base import PASSWORD, AccountsTestCase

WORDS = ("Ilha", "Ana", "Bia", "Caio")


class SpoilerTests(AccountsTestCase):
    def test_emails_reveal_nothing(self):
        self.signup()
        self.client.post("/accounts/password_reset/", {"email": "joao@example.com"})
        self.assertEqual(len(mail.outbox), 2)
        for m in mail.outbox:
            for w in WORDS:
                self.assertNotIn(w, m.subject + m.body)

    def test_account_pages_reveal_nothing(self):
        self.client.login(username="joao", password=PASSWORD)
        sent = self.client.get("/accounts/verify/sent/")
        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        done = self.client.get(
            f"/accounts/verify/{uid}/{email_verification_token.make_token(self.user)}/"
        )
        for r in (sent, done):
            self.assertEqual(r.status_code, 200)
            for bad in ("Bia", "Caio", "data-episode-number"):
                self.assertNotContains(r, bad)
