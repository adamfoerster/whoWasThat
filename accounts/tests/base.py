from django.contrib.auth.models import User
from django.core import mail

from accounts.models import Profile
from shows.tests.base import BaseShowTestCase

NEW_USER = {
    "email": " Maria@Example.com ",
    "username": "maria",
    "password1": "outra-senha-456",
    "password2": "outra-senha-456",
}
PASSWORD = "senha-forte-123"


class AccountsTestCase(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.user.email = "joao@example.com"
        cls.user.save()
        cls.profile = Profile.objects.create(user=cls.user)
        cls.legacy = User.objects.create_user("legado", password=PASSWORD)

    def signup(self, **overrides):
        return self.client.post("/accounts/signup/", {**NEW_USER, **overrides})
