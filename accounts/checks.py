from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def email_configured(app_configs, **kwargs):
    if not settings.DEBUG and not getattr(settings, "EMAIL_HOST", ""):
        return [
            Warning(
                "EMAIL_HOST is not set: verification and password-reset emails are only logged.",
                hint="Set EMAIL_HOST (and EMAIL_HOST_USER / EMAIL_HOST_PASSWORD).",
                id="accounts.W001",
            )
        ]
    return []
