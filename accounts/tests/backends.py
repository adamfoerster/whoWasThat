import smtplib

from django.core.mail.backends.base import BaseEmailBackend


class FailingBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise smtplib.SMTPException("boom")


class RelayFailingBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        from config.emailrelay import EmailRelayError

        raise EmailRelayError(502, "boom")
