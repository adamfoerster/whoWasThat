from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import Profile
from accounts.tokens import email_verification_token

from .base import PASSWORD, AccountsTestCase


def link(user, token=None):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = token or email_verification_token.make_token(user)
    return f"/accounts/verify/{uid}/{token}/"


class VerifyEmailTests(AccountsTestCase):
    def verified_at(self):
        return Profile.objects.get(user=self.user).email_verified_at

    def test_valid_link_verifies(self):
        r = self.client.get(link(self.user))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "E-mail confirmado")
        self.assertIsNotNone(self.verified_at())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_reused_link_400(self):
        url = link(self.user)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(url).status_code, 400)

    def test_tampered_400(self):
        url = link(self.user)[:-3] + "zz/"
        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertIsNone(self.verified_at())

    def test_unknown_uid_400(self):
        uid = urlsafe_base64_encode(force_bytes(999999))
        token = email_verification_token.make_token(self.user)
        r = self.client.get(f"/accounts/verify/{uid}/{token}/")
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "inválido ou expirou", status_code=400)
        self.assertIsNone(self.verified_at())

    def test_email_changed_400(self):
        url = link(self.user)
        self.user.email = "novo@example.com"
        self.user.save()
        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertIsNone(self.verified_at())


class ResendTests(AccountsTestCase):
    def test_unverified_resend_and_throttle(self):
        self.client.login(username="joao", password=PASSWORD)
        r = self.client.post("/accounts/verify/resend/")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/verify/sent/")
        self.assertEqual(len(mail.outbox), 1)
        self.client.post("/accounts/verify/resend/")
        self.assertEqual(len(mail.outbox), 1)
        profile = Profile.objects.get(user=self.user)
        profile.verification_sent_at = timezone.now() - timedelta(seconds=61)
        profile.save()
        self.client.post("/accounts/verify/resend/")
        self.assertEqual(len(mail.outbox), 2)

    def test_verified_user_gets_nothing(self):
        Profile.objects.filter(user=self.user).update(email_verified_at=timezone.now())
        self.client.login(username="joao", password=PASSWORD)
        self.client.post("/accounts/verify/resend/")
        self.assertEqual(len(mail.outbox), 0)

    def test_anonymous_redirected_to_login(self):
        r = self.client.post("/accounts/verify/resend/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/accounts/login/"))

    def test_get_405(self):
        self.client.login(username="joao", password=PASSWORD)
        self.assertEqual(self.client.get("/accounts/verify/resend/").status_code, 405)


class ResendFollowupTests(AccountsTestCase):
    def test_failed_send_also_throttles(self):
        from django.test import override_settings

        self.client.login(username="joao", password=PASSWORD)
        with override_settings(EMAIL_BACKEND="accounts.tests.backends.FailingBackend"):
            with self.assertLogs("accounts", "WARNING") as cm:
                r = self.client.post("/accounts/verify/resend/")
                self.assertEqual(r["Location"], "/accounts/verify/sent/?sent=0")
                r = self.client.post("/accounts/verify/resend/")
            self.assertEqual(len(cm.records), 1)  # second click never tried to send
        self.assertEqual(r["Location"], "/accounts/verify/sent/?throttled=1")

    def test_throttled_click_shows_message(self):
        self.client.login(username="joao", password=PASSWORD)
        self.client.post("/accounts/verify/resend/")
        r = self.client.post("/accounts/verify/resend/")
        self.assertEqual(r["Location"], "/accounts/verify/sent/?throttled=1")
        page = self.client.get(r["Location"])
        self.assertContains(page, "Aguarde um minuto")
        self.assertNotContains(self.client.get("/accounts/verify/sent/"), "Aguarde um minuto")


class ProviderFailureThrottleTests(AccountsTestCase):
    def test_relay_failed_send_also_throttles(self):
        from django.test import override_settings

        self.client.login(username="joao", password=PASSWORD)
        with override_settings(EMAIL_BACKEND="accounts.tests.backends.RelayFailingBackend"):
            with self.assertLogs("accounts", "WARNING") as cm:
                r = self.client.post("/accounts/verify/resend/")
                self.assertEqual(r["Location"], "/accounts/verify/sent/?sent=0")
                r = self.client.post("/accounts/verify/resend/")
            self.assertEqual(len(cm.records), 1)
        self.assertEqual(r["Location"], "/accounts/verify/sent/?throttled=1")
