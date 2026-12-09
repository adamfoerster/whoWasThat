import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import Profile
from .tokens import email_verification_token

logger = logging.getLogger("accounts")


def send_verification_email(request, user):
    """Email a confirmation link. Returns False (and logs) if sending fails."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    ctx = {
        "user": user,
        "link": request.build_absolute_uri(reverse("verify_email", args=[uid, token])),
        "site_url": request.build_absolute_uri("/"),
    }
    subject = render_to_string("accounts/email/verify_subject.txt", ctx).strip()
    body = render_to_string("accounts/email/verify_body.txt", ctx)
    # Record the attempt first so the resend throttle also covers failures.
    profile = Profile.for_user(user)
    profile.verification_sent_at = timezone.now()
    profile.save(update_fields=["verification_sent_at"])
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
    except (SMTPException, OSError):
        logger.warning("Could not send verification email to user %s", user.pk, exc_info=True)
        return False
    return True
