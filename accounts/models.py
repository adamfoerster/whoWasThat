from django.conf import settings
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    email_verified_at = models.DateTimeField(null=True, blank=True)
    verification_sent_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Profile({self.user_id})"

    @classmethod
    def for_user(cls, user):
        # Accounts created before 0.5.0 have no row.
        return cls.objects.get_or_create(user=user)[0]


def user_is_confirmed(user):
    """Logged in and the email is confirmed. Staff get no bypass."""
    if not getattr(user, "is_authenticated", False):
        return False
    return Profile.objects.filter(user=user, email_verified_at__isnull=False).exists()
