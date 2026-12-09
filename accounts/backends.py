from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """Authenticate by email (case-insensitive); ambiguous or missing emails never match."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password or "@" not in username:
            return None
        UserModel = get_user_model()
        matches = list(UserModel.objects.filter(email__iexact=username.strip())[:2])
        if len(matches) != 1:
            UserModel().set_password(password)  # timing parity
            return None
        user = matches[0]
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
