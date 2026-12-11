import json

from django.contrib.auth.models import User
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, override_settings

from accounts.emails import send_verification_email
from accounts.models import Profile
from config.emailrelay import EmailRelayBackend, EmailRelayError, message_payload

from .base import AccountsTestCase
from .fake_relay import FakeRelay, free_port

FROM = "whoWasThat <noreply@reinoeterno.online>"
RELAY = override_settings(
    EMAIL_BACKEND="config.emailrelay.EmailRelayBackend",
    EMAILRELAY_KEY="k-test",
    DEFAULT_FROM_EMAIL=FROM,
    EMAIL_TIMEOUT=2,
)


class MessagePayloadTests(SimpleTestCase):
    def test_plain_text_payload(self):
        m = EmailMessage("Assunto", "Corpo", FROM, ["joao@example.com"])
        self.assertEqual(
            message_payload(m),
            {
                "from": {"email": "noreply@reinoeterno.online", "name": "whoWasThat"},
                "to": ["joao@example.com"],
                "subject": "Assunto",
                "text": "Corpo",
            },
        )

    def test_display_name_recipient(self):
        m = EmailMessage("A", "C", FROM, ["Ana <ana@example.com>"])
        self.assertEqual(
            message_payload(m)["to"], [{"email": "ana@example.com", "name": "Ana"}]
        )

    def test_html_alternative(self):
        m = EmailMultiAlternatives("A", "C", FROM, ["joao@example.com"])
        m.attach_alternative("<p>x</p>", "text/html")
        p = message_payload(m)
        self.assertEqual(p["html"], "<p>x</p>")
        self.assertEqual(p["text"], "C")

    def test_cc(self):
        m = EmailMessage("A", "C", FROM, ["joao@example.com"], cc=["c@example.com"])
        self.assertEqual(message_payload(m)["cc"], ["c@example.com"])

    def test_attachment_raises(self):
        m = EmailMessage("A", "C", FROM, ["joao@example.com"])
        m.attach("a.txt", "data", "text/plain")
        with self.assertRaises(EmailRelayError):
            message_payload(m)


@RELAY
class RelaySuccessTests(AccountsTestCase):
    def test_verification_posts_expected_request(self):
        with FakeRelay() as fake, override_settings(EMAILRELAY_URL=fake.url):
            with self.assertLogs("accounts", "INFO") as cm:
                ok = send_verification_email(RequestFactory().get("/"), self.user)
        self.assertTrue(ok)
        self.assertEqual(len(fake.requests), 1)
        r = fake.requests[0]
        self.assertEqual(r["method"], "POST")
        self.assertEqual(r["path"], "/mail-api/")
        self.assertEqual(r["headers"]["x-api-key"], "k-test")
        self.assertNotIn("authorization", r["headers"])
        self.assertEqual(r["headers"]["user-agent"], "whoWasThat-mailer")
        self.assertTrue(r["headers"]["content-type"].startswith("application/json"))
        p = json.loads(r["body"])
        self.assertEqual(p["to"], ["joao@example.com"])
        self.assertEqual(
            p["from"], {"email": "noreply@reinoeterno.online", "name": "whoWasThat"}
        )
        subject = render_to_string(
            "accounts/email/verify_subject.txt", {"user": self.user, "link": "", "site_url": ""}
        ).strip()
        self.assertEqual(p["subject"], subject)
        self.assertIn("/accounts/verify/", p["text"])
        self.assertTrue(any("<m1@x>" in m for m in cm.output))

    def test_password_reset_over_relay(self):
        with FakeRelay() as fake, override_settings(EMAILRELAY_URL=fake.url):
            r = self.client.post("/accounts/password_reset/", {"email": "joao@example.com"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/password_reset/done/")
        self.assertEqual(len(fake.requests), 1)
        p = json.loads(fake.requests[0]["body"])
        self.assertEqual(p["to"], ["joao@example.com"])
        self.assertIn("/accounts/reset/", p["text"])


@RELAY
class RelayFailureTests(AccountsTestCase):
    def attempt(self, relay_kwargs=None, url=None, **settings_kw):
        """Send once against a fake relay; return (ok, log output, relay)."""
        with FakeRelay(**(relay_kwargs or {})) as fake:
            with override_settings(EMAILRELAY_URL=url or fake.url, **settings_kw):
                with self.assertLogs("accounts", "WARNING") as cm:
                    ok = send_verification_email(RequestFactory().get("/"), self.user)
        self.assertFalse(ok)
        self.assertEqual(len(cm.records), 1)
        self.assertIsNotNone(Profile.objects.get(user=self.user).verification_sent_at)
        out = "\n".join(cm.output)
        self.assertNotIn("k-test", out)
        return out, fake

    def test_401(self):
        self.attempt(dict(status=401, body='{"ok":false,"error":"API key inválida"}'.encode()))

    def test_403(self):
        self.attempt(
            dict(status=403, body='{"ok":false,"error":"Remetente não autorizado para esta fonte"}'.encode())
        )

    def test_429_retry_after(self):
        self.attempt(
            dict(status=429, body=b'{"ok":false,"error":"limite"}', headers={"Retry-After": "120"})
        )

    def test_502_text_has_detail(self):
        out, _ = self.attempt(
            dict(
                status=502,
                body='{"ok":false,"error":"Falha no envio SMTP","detail":"550 rejected"}'.encode(),
            )
        )
        self.assertIn("502", out)
        self.assertIn("Falha no envio SMTP", out)
        self.assertIn("550 rejected", out)

    def test_500_non_json(self):
        self.attempt(dict(status=500, body=b"<html>oops</html>"))

    def test_200_ok_false(self):
        self.attempt(dict(status=200, body=b'{"ok":false}'))

    def test_200_non_json(self):
        self.attempt(dict(status=200, body=b"hello"))

    def test_read_timeout(self):
        self.attempt(dict(delay=1.0), EMAIL_TIMEOUT=0.2)

    def test_connection_refused(self):
        self.attempt(url=f"http://127.0.0.1:{free_port()}/mail-api/")

    def test_redirect_not_followed(self):
        with FakeRelay() as target:
            self.attempt(
                dict(status=301, body=b"", headers={"Location": target.url + "steal"})
            )
        self.assertEqual(len(target.requests), 0)

    def test_signup_survives_relay_error(self):
        with FakeRelay(status=502, body=b'{"ok":false,"error":"x"}') as fake:
            with override_settings(EMAILRELAY_URL=fake.url):
                with self.assertLogs("accounts", "WARNING"):
                    r = self.signup()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/accounts/verify/sent/?sent=0")
        maria = User.objects.get(username="maria")
        self.assertEqual(int(self.client.session["_auth_user_id"]), maria.pk)


class BackendContractTests(SimpleTestCase):
    def test_retry_after_kept(self):
        with FakeRelay(status=429, body=b'{"ok":false,"error":"x"}', headers={"Retry-After": "120"}) as fake:
            b = EmailRelayBackend(url=fake.url, key="k", timeout=2)
            with self.assertRaises(EmailRelayError) as cm:
                b.send_messages([self.msg()])
        self.assertEqual(cm.exception.retry_after, "120")

    def test_key_with_newline_never_leaks(self):
        import traceback

        with FakeRelay() as fake:
            b = EmailRelayBackend(url=fake.url, key="k-test\n", timeout=2)
            with self.assertRaises(EmailRelayError) as cm:
                b.send_messages([self.msg()])
        text = str(cm.exception) + "".join(traceback.format_exception(cm.exception))
        self.assertNotIn("k-test", text)
        self.assertEqual(fake.requests, [])

    def msg(self):
        return EmailMessage("A", "C", FROM, ["joao@example.com"])

    def test_fail_silently_returns_zero(self):
        with FakeRelay(status=502, body=b'{"ok":false,"error":"x"}') as fake:
            b = EmailRelayBackend(url=fake.url, key="k", timeout=2, fail_silently=True)
            self.assertEqual(b.send_messages([self.msg()]), 0)

    def test_empty_list_makes_no_request(self):
        with FakeRelay() as fake:
            b = EmailRelayBackend(url=fake.url, key="k", timeout=2)
            self.assertEqual(b.send_messages([]), 0)
        self.assertEqual(fake.requests, [])

    def test_two_messages_two_requests(self):
        with FakeRelay() as fake:
            b = EmailRelayBackend(url=fake.url, key="k", timeout=2)
            self.assertEqual(b.send_messages([self.msg(), self.msg()]), 2)
        self.assertEqual(len(fake.requests), 2)
