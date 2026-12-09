from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "accounts.tokens.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        profile = getattr(user, "profile", None) if user.pk else None
        verified_at = profile.email_verified_at if profile else None
        return f"{user.pk}{user.email}{verified_at or ''}{timestamp}"


email_verification_token = EmailVerificationTokenGenerator()
