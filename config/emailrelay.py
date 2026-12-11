"""Django email backend for the owner's emailrelay HTTPS API (stdlib only).

Protocol (see the emailrelay README): POST JSON to the relay URL with an X-API-Key header.
Success is 200 {"ok":true,"message_id":...}; errors are {"ok":false,"error":...,"detail":...}
with status 400/401/403/429/500/502 (500 may be a non-JSON host page).

Uses http.client directly (not urllib) so redirects are never followed (urllib would replay
the API key to the target and turn the POST into a GET) and the header case is kept. There are no retries: they would hold the request open and could send
duplicates. The timeout is the per-socket-operation timeout; DNS resolution is not
bounded by it. Every failure is raised as EmailRelayError, whose text never holds the key.
"""

import http.client
import json
import logging
import re
from email.utils import parseaddr
from urllib.parse import urlsplit

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger("accounts")


class EmailRelayError(Exception):
    def __init__(self, status=None, error="", detail=None, retry_after=None):
        self.status, self.error, self.detail, self.retry_after = status, error, detail, retry_after
        if status is None:
            text = f"emailrelay: {error}"
        else:
            text = f"emailrelay HTTP {status}: {error}"
        if detail:
            text += f" ({detail})"
        super().__init__(text)


def _addr(value):
    name, addr = parseaddr(value)
    return {"email": addr, "name": name} if name else addr


def message_payload(message):
    if message.extra_headers:
        raise EmailRelayError(None, "unsupported: extra headers")
    if message.attachments:
        raise EmailRelayError(None, "unsupported: attachments")
    name, addr = parseaddr(message.from_email)
    payload = {"from": {"email": addr, "name": name}}
    for field, values in (
        ("to", message.to),
        ("cc", message.cc),
        ("bcc", message.bcc),
        ("reply_to", message.reply_to),
    ):
        if values:
            payload[field] = [_addr(v) for v in values]
    payload["subject"] = message.subject
    if message.content_subtype == "html":
        payload["html"] = message.body
    else:
        payload["text"] = message.body
    for content, mimetype in getattr(message, "alternatives", []):
        if mimetype != "text/html":
            raise EmailRelayError(None, f"unsupported: alternative {mimetype}")
        payload["html"] = content
    return payload


class EmailRelayBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, url=None, key=None, timeout=None, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.url = url if url is not None else settings.EMAILRELAY_URL
        self.key = key if key is not None else settings.EMAILRELAY_KEY
        self.timeout = timeout if timeout is not None else settings.EMAIL_TIMEOUT

    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            try:
                self._send(message)
            except EmailRelayError:
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent

    def _send(self, message):
        data = json.dumps(message_payload(message)).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
            "X-API-Key": self.key,
            "User-Agent": "whoWasThat-mailer",
        }
        parts = urlsplit(self.url)
        conn_class = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        # http.client's ValueError for a bad header value quotes the value (the key), so
        # validate before sending and never chain it.
        if not re.fullmatch(r"[\x21-\x7e]+", self.key or ""):
            raise EmailRelayError(None, "invalid request header")
        conn = None
        try:
            conn = conn_class(parts.hostname, parts.port, timeout=self.timeout)
            conn.request("POST", path, body=data, headers=headers)
            resp = conn.getresponse()
            status, raw = resp.status, resp.read(65536)
            if status >= 300:
                raise self._http_error(status, resp, raw)
        except (UnicodeError, ValueError):
            raise EmailRelayError(None, "invalid request") from None
        except (OSError, http.client.HTTPException) as exc:
            raise EmailRelayError(None, str(exc)) from exc
        finally:
            if conn is not None:
                conn.close()
        try:
            body = json.loads(raw.decode("utf-8"))
        except ValueError:
            body = None
        if not isinstance(body, dict) or body.get("ok") is not True:
            raise EmailRelayError(status, "invalid response")
        logger.info("emailrelay accepted %s", body.get("message_id"))

    @staticmethod
    def _http_error(status, resp, raw):
        try:
            body = json.loads(raw[:4096].decode("utf-8"))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            body = {}
        error = body.get("error")
        if not error:
            location = resp.getheader("Location")
            if status < 400 and location:
                error = f"unexpected redirect to {location}"
            else:
                error = resp.reason
        return EmailRelayError(status, error, body.get("detail"), resp.getheader("Retry-After"))
