from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.test import override_settings
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.forms import SignUpForm
from accounts.models import Profile

from .base import AccountsTestCase


class SignUpFormTests(AccountsTestCase):
    def test_fields_in_order_and_email_required(self):
        form = SignUpForm()
        self.assertEqual(list(form.fields), ["email", "username", "password1", "password2"])
        self.assertTrue(form.fields["email"].required)

    def test_get_signup_renders_fields(self):
        r = self.client.get("/accounts/signup/")
        self.assertContains(r, 'name="email"')


class SignUpTests(AccountsTestCase):
    def test_creates_user_and_logs_in(self):
        r = self.signup()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/verify/sent/")
        maria = User.objects.get(username="maria")
        self.assertEqual(maria.email, "maria@example.com")
        self.assertIsNone(Profile.objects.get(user=maria).email_verified_at)
        self.assertEqual(int(self.client.session["_auth_user_id"]), maria.pk)

    def test_sends_verification_email(self):
        self.signup()
        maria = User.objects.get(username="maria")
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["maria@example.com"])
        self.assertEqual(m.from_email, settings.DEFAULT_FROM_EMAIL)
        self.assertEqual(m.subject, "Confirme seu e-mail no whoWasThat")
        uid = urlsafe_base64_encode(force_bytes(maria.pk))
        self.assertIn(f"http://testserver/accounts/verify/{uid}/", m.body)

    def test_verification_subject_in_spanish(self):
        self.client.post(
            "/accounts/signup/", {**self._payload()}, HTTP_ACCEPT_LANGUAGE="es"
        )
        self.assertEqual(mail.outbox[0].subject, "Confirma tu correo en whoWasThat")

    def _payload(self):
        return {
            "email": "maria@example.com",
            "username": "maria",
            "password1": "outra-senha-456",
            "password2": "outra-senha-456",
        }

    def test_duplicate_email_case_insensitive(self):
        r = self.signup(email="JOAO@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertIn("email", r.context["form"].errors)
        self.assertFalse(User.objects.filter(username="maria").exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_username_with_at_rejected(self):
        r = self.signup(username="ma@ria")
        self.assertEqual(r.status_code, 200)
        self.assertIn("username", r.context["form"].errors)
        self.assertFalse(User.objects.filter(username="ma@ria").exists())

    def test_username_case_insensitive_duplicate(self):
        r = self.signup(username="JOAO")
        self.assertEqual(r.status_code, 200)
        self.assertIn("username", r.context["form"].errors)
        self.assertFalse(User.objects.filter(email="maria@example.com").exists())

    @override_settings(EMAIL_BACKEND="accounts.tests.backends.FailingBackend")
    def test_mail_failure_still_signs_up(self):
        with self.assertLogs("accounts", "WARNING"):
            r = self.signup()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/verify/sent/?sent=0")
        maria = User.objects.get(username="maria")
        page = self.client.get(r["Location"])
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "não conseguimos enviar o e-mail de confirmação")
        self.assertContains(page, 'action="/accounts/verify/resend/"')
        self.assertEqual(int(self.client.session["_auth_user_id"]), maria.pk)

    def test_logged_in_flag_after_signup(self):
        self.signup()
        self.assertContains(self.client.get("/"), 'data-logged-in="true"')
