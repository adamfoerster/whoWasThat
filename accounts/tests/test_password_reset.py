from django.core import mail

from .base import AccountsTestCase


class PasswordResetTests(AccountsTestCase):
    def test_form_in_site_layout(self):
        r = self.client.get("/accounts/password_reset/")
        self.assertContains(r, 'class="form-card"')
        self.assertNotContains(r, 'id="branding"')

    def test_registered_email_sends_link(self):
        r = self.client.post("/accounts/password_reset/", {"email": "joao@example.com"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/password_reset/done/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["joao@example.com"])
        self.assertIn("http://testserver/accounts/reset/", mail.outbox[0].body)

    def test_unknown_email_same_redirect_no_mail(self):
        r = self.client.post("/accounts/password_reset/", {"email": "ninguem@example.com"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/password_reset/done/")
        self.assertEqual(len(mail.outbox), 0)

    def test_login_links_to_reset(self):
        self.assertContains(
            self.client.get("/accounts/login/"), 'href="/accounts/password_reset/"'
        )

    def test_shared_email_refused(self):
        from django.contrib.auth.models import User

        User.objects.create_user("outro", email="joao@example.com", password="x-y-z-12345")
        r = self.client.post("/accounts/password_reset/", {"email": "joao@example.com"})
        self.assertEqual(r["Location"], "/accounts/password_reset/done/")
        self.assertEqual(len(mail.outbox), 0)

    def test_provider_failure_still_redirects(self):
        from django.test import override_settings

        with override_settings(EMAIL_BACKEND="accounts.tests.backends.RelayFailingBackend"):
            with self.assertLogs("django.contrib.auth", "ERROR") as cm:
                r = self.client.post("/accounts/password_reset/", {"email": "joao@example.com"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/password_reset/done/")
        self.assertEqual(len(cm.records), 1)
