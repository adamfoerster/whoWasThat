from django.conf import settings
from django.core.checks import Tags, Warning, register

from config.email import CONSOLE_BACKEND


@register(Tags.security, deploy=True)
def email_configured(app_configs, **kwargs):
    if not settings.DEBUG and settings.EMAIL_BACKEND == CONSOLE_BACKEND:
        return [
            Warning(
                "No email relay configured: verification and password-reset emails are only logged.",
                hint="Set EMAILRELAY_URL and EMAILRELAY_KEY.",
                id="accounts.W001",
            )
        ]
    return []
