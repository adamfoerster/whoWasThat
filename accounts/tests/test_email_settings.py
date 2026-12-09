from django.test import SimpleTestCase, override_settings

from accounts.checks import email_configured
from config.email import email_settings

CONSOLE = "django.core.mail.backends.console.EmailBackend"


class EmailSettingsTests(SimpleTestCase):
    def cfg(self, host, port):
        return email_settings(host=host, port=port, user="u", password="p", from_email="x")

    def test_no_host_uses_console(self):
        c = email_settings(host="", port=587, user="", password="", from_email="x")
        self.assertEqual(c["EMAIL_BACKEND"], CONSOLE)
        self.assertEqual(c["DEFAULT_FROM_EMAIL"], "x")
        self.assertEqual(c["SERVER_EMAIL"], "x")

    def test_port_465_is_ssl(self):
        c = self.cfg("smtp.dreamhost.com", 465)
        self.assertTrue(c["EMAIL_USE_SSL"])
        self.assertFalse(c["EMAIL_USE_TLS"])

    def test_port_587_is_starttls(self):
        c = self.cfg("smtp.dreamhost.com", 587)
        self.assertTrue(c["EMAIL_USE_TLS"])
        self.assertFalse(c["EMAIL_USE_SSL"])
        self.assertEqual(c["EMAIL_HOST"], "smtp.dreamhost.com")
        self.assertEqual(c["EMAIL_TIMEOUT"], 10)

    def test_deploy_check_warns_without_host(self):
        with override_settings(DEBUG=False, EMAIL_HOST=""):
            res = email_configured(None)
        self.assertEqual([w.id for w in res], ["accounts.W001"])

    def test_deploy_check_quiet_with_host_or_debug(self):
        with override_settings(DEBUG=False, EMAIL_HOST="smtp.x"):
            self.assertEqual(email_configured(None), [])
        with override_settings(DEBUG=True, EMAIL_HOST=""):
            self.assertEqual(email_configured(None), [])
