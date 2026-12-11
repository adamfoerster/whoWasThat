"""Email settings derived from plain values (kept pure so it can be tested).

Both relay values set -> emailrelay HTTPS backend; both empty -> console; one -> error.
"""

import re
from email.utils import parseaddr
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

CONSOLE_BACKEND = "django.core.mail.backends.console.EmailBackend"
RELAY_BACKEND = "config.emailrelay.EmailRelayBackend"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def email_settings(from_email, relay_url="", relay_key="", timeout=10):
    if "@" not in parseaddr(from_email)[1]:
        raise ImproperlyConfigured("DEFAULT_FROM_EMAIL has no valid address.")
    if bool(relay_url) != bool(relay_key):
        raise ImproperlyConfigured("Set both EMAILRELAY_URL and EMAILRELAY_KEY, or neither.")
    if relay_key and not re.fullmatch(r"[\x21-\x7e]+", relay_key):
        # Never echo the key.
        raise ImproperlyConfigured("EMAILRELAY_KEY contains invalid characters.")
    cfg = {
        "DEFAULT_FROM_EMAIL": from_email,
        "SERVER_EMAIL": from_email,
        "EMAILRELAY_URL": relay_url,
        "EMAILRELAY_KEY": relay_key,
        "EMAIL_TIMEOUT": timeout,
        "EMAIL_BACKEND": CONSOLE_BACKEND,
    }
    if not relay_url:
        # No relay: messages are only printed to the console/log, never sent.
        return cfg
    parts = urlsplit(relay_url)
    if not parts.hostname or not (parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS)):
        raise ImproperlyConfigured("EMAILRELAY_URL must use https://")
    cfg["EMAIL_BACKEND"] = RELAY_BACKEND
    return cfg
