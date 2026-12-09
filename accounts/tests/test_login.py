from django.contrib.auth.models import User

from .base import PASSWORD, AccountsTestCase


class LoginTests(AccountsTestCase):
    def login(self, username, password=PASSWORD):
        return self.client.post("/accounts/login/", {"username": username, "password": password})

    def test_form_is_email_field(self):
        r = self.client.get("/accounts/login/")
        self.assertContains(r, "E-mail")
        self.assertContains(r, 'type="email"')
        self.assertContains(r, 'autocomplete="email"')

    def test_login_by_email_case_insensitive(self):
        r = self.login("JOAO@example.com")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_username_refused_even_with_right_password(self):
        for name in ("joao", "legado"):
            r = self.login(name)
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.context["form"].errors)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_shared_email_does_not_authenticate(self):
        User.objects.create_user("a1", "dup@example.com", PASSWORD)
        User.objects.create_user("a2", "dup@example.com", PASSWORD)
        r = self.login("dup@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_empty_email_user_cannot_authenticate(self):
        for ident in ("", "@", "legado@"):
            r = self.login(ident)
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password(self):
        r = self.login("joao@example.com", "errada-123")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].non_field_errors())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_login_by_username(self):
        User.objects.create_superuser("chefe", "c@example.com", PASSWORD)
        r = self.client.post("/admin/login/?next=/admin/", {"username": "chefe", "password": PASSWORD})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/admin/")

    def test_admin_login_by_username_without_email(self):
        User.objects.create_superuser("velho", "", PASSWORD)
        r = self.client.post("/admin/login/?next=/admin/", {"username": "velho", "password": PASSWORD})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/admin/")

    def test_wrong_password_message_says_email(self):
        r = self.login("joao@example.com", "errada")
        self.assertContains(r, "um e-mail e uma senha corretos")
        self.assertNotContains(r, "usuário")
