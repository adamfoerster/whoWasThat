from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from accounts.checks import email_configured
from config.email import email_settings

CONSOLE = "django.core.mail.backends.console.EmailBackend"
RELAY = "config.emailrelay.EmailRelayBackend"
FROM = "whoWasThat <noreply@reinoeterno.online>"
URL = "https://relay.example/mail-api/"


class EmailSettingsTests(SimpleTestCase):
    def test_relay_selected(self):
        c = email_settings(from_email=FROM, relay_url=URL, relay_key="k1")
        self.assertEqual(
            c,
            {
                "DEFAULT_FROM_EMAIL": FROM,
                "SERVER_EMAIL": FROM,
                "EMAIL_BACKEND": RELAY,
                "EMAILRELAY_URL": URL,
                "EMAILRELAY_KEY": "k1",
                "EMAIL_TIMEOUT": 10,
            },
        )
        c = email_settings(from_email=FROM, relay_url=URL, relay_key="k1", timeout=7)
        self.assertEqual(c["EMAIL_TIMEOUT"], 7)

    def test_no_relay_uses_console(self):
        c = email_settings(from_email="x@y.z")
        self.assertEqual(c["EMAIL_BACKEND"], CONSOLE)
        self.assertEqual(c["DEFAULT_FROM_EMAIL"], "x@y.z")
        self.assertEqual(c["SERVER_EMAIL"], "x@y.z")

    def test_half_configured_raises(self):
        with self.assertRaises(ImproperlyConfigured):
            email_settings(from_email=FROM, relay_url=URL)
        with self.assertRaises(ImproperlyConfigured):
            email_settings(from_email=FROM, relay_key="k1")

    def test_non_https_raises(self):
        for url in ("http://relay.example/", "ftp://relay.example/"):
            with self.assertRaises(ImproperlyConfigured):
                email_settings(from_email=FROM, relay_url=url, relay_key="k1")

    def test_bad_key_raises_without_echo(self):
        for key in ("k-test\n", "a b", "k\u00e9y"):
            with self.assertRaises(ImproperlyConfigured) as cm:
                email_settings(from_email=FROM, relay_url=URL, relay_key=key)
            self.assertNotIn("k-test", str(cm.exception))

    def test_url_without_host_raises(self):
        for url in ("https://", "https:///x"):
            with self.assertRaises(ImproperlyConfigured):
                email_settings(from_email=FROM, relay_url=url, relay_key="k1")

    def test_bad_from_raises(self):
        with self.assertRaises(ImproperlyConfigured):
            email_settings(from_email="not an address", relay_url=URL, relay_key="k1")

    def test_localhost_http_allowed(self):
        for url in ("http://127.0.0.1:8025/", "http://localhost:8025/"):
            c = email_settings(from_email=FROM, relay_url=url, relay_key="k1")
            self.assertEqual(c["EMAIL_BACKEND"], RELAY)

    def test_w001_fires_for_console_in_production(self):
        with override_settings(DEBUG=False, EMAIL_BACKEND=CONSOLE):
            res = email_configured(None)
        self.assertEqual([w.id for w in res], ["accounts.W001"])
        self.assertIn("EMAILRELAY_URL", res[0].hint)
        self.assertIn("EMAILRELAY_KEY", res[0].hint)
        self.assertNotIn("RESEND", res[0].msg + res[0].hint)

    def test_w001_quiet_for_relay(self):
        with override_settings(DEBUG=False, EMAIL_BACKEND=RELAY):
            self.assertEqual(email_configured(None), [])

    def test_w001_quiet_in_debug(self):
        with override_settings(DEBUG=True, EMAIL_BACKEND=CONSOLE):
            self.assertEqual(email_configured(None), [])
