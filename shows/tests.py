import json
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Episode, Participant, RealityShow, UserShowProgress

TEMP_MEDIA = tempfile.mkdtemp()
# GIF 1x1 válido para o ImageField.
TINY_GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x00\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class BaseShowTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.show = RealityShow.objects.create(name="Ilha", slug="ilha")
        cls.ep1, cls.ep2, cls.ep3 = (
            Episode.objects.create(show=cls.show, number=n) for n in (1, 2, 3)
        )
        cls.ana = cls.make_participant("Ana")
        cls.bia = cls.make_participant("Bia", eliminated_in=cls.ep1)
        cls.caio = cls.make_participant("Caio", eliminated_in=cls.ep2)
        cls.user = User.objects.create_user("joao", password="senha-forte-123")

    @classmethod
    def make_participant(cls, name, show=None, **kwargs):
        return Participant.objects.create(
            show=show or cls.show,
            name=name,
            photo=SimpleUploadedFile(f"{name}.gif", TINY_GIF, content_type="image/gif"),
            short_description="curta",
            long_description="longa",
            **kwargs,
        )


class ModelTests(BaseShowTestCase):
    def out_names(self, episode):
        return [p.name for p in self.show.participants_at(episode) if p.is_out]

    def test_eliminated_in_episode_n_is_out_from_n_plus_1(self):
        self.assertEqual(self.out_names(self.ep1), [])
        self.assertEqual(self.out_names(self.ep2), ["Bia"])
        self.assertEqual(self.out_names(self.ep3), ["Bia", "Caio"])

    def test_participants_at_lists_everyone_in_game_first(self):
        names = [p.name for p in self.show.participants_at(self.ep3)]
        self.assertEqual(names, ["Ana", "Bia", "Caio"])
        names = [p.name for p in self.show.participants_at(self.ep2)]
        self.assertEqual(names, ["Ana", "Caio", "Bia"])

    def test_initials(self):
        self.assertEqual(Participant(name="Bruna Toledo Lima").initials, "BT")

    def test_eliminated_in_must_belong_to_same_show(self):
        other = RealityShow.objects.create(name="Outro", slug="outro")
        p = Participant(show=other, name="X", short_description="a", long_description="b", eliminated_in=self.ep1)
        with self.assertRaises(ValidationError):
            p.clean()


class ViewTests(BaseShowTestCase):
    def test_show_list(self):
        resp = self.client.get(reverse("shows:show_list"))
        self.assertContains(resp, "Ilha")

    def test_show_detail_redirects_anonymous_to_first_episode(self):
        resp = self.client.get(reverse("shows:show_detail", args=["ilha"]))
        self.assertRedirects(resp, self.ep1.get_absolute_url())

    def test_show_detail_redirects_logged_user_to_saved_episode(self):
        UserShowProgress.objects.create(user=self.user, show=self.show, current_episode=self.ep2)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("shows:show_detail", args=["ilha"]))
        self.assertRedirects(resp, self.ep2.get_absolute_url())

    def test_episode_detail_counts_and_navigation(self):
        resp = self.client.get(self.ep2.get_absolute_url())
        self.assertEqual((resp.context["in_count"], resp.context["out_count"]), (2, 1))
        self.assertEqual(resp.context["prev_episode"], self.ep1)
        self.assertEqual(resp.context["next_episode"], self.ep3)

    def test_show_list_marks_followed_shows_for_logged_user(self):
        UserShowProgress.objects.create(user=self.user, show=self.show, current_episode=self.ep2)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("shows:show_list"))
        [show] = resp.context["following"]
        self.assertEqual((show.current, show.pct), (2, 67))

    def test_language_switch(self):
        resp = self.client.post(reverse("set_language"), {"language": "en", "next": "/"}, follow=True)
        self.assertContains(resp, "All shows")

    def test_episode_visit_does_not_save_progress_before_js_confirmation(self):
        self.client.force_login(self.user)
        self.client.get(self.ep3.get_absolute_url())
        self.assertFalse(UserShowProgress.objects.exists())

    def test_participant_detail_hides_future_elimination(self):
        url = reverse("shows:participant_detail", args=[self.caio.pk])
        self.assertFalse(self.client.get(url + "?ep=2").context["eliminated"])
        self.assertTrue(self.client.get(url + "?ep=3").context["eliminated"])


class SetProgressTests(BaseShowTestCase):
    url = reverse("shows:set_progress")

    def post(self, data):
        return self.client.post(self.url, json.dumps(data), content_type="application/json")

    def test_requires_login(self):
        self.assertEqual(self.post({"show": "ilha", "episode": 2}).status_code, 302)

    def test_sets_current_episode_even_backwards(self):
        UserShowProgress.objects.create(user=self.user, show=self.show, current_episode=self.ep3)
        self.client.force_login(self.user)
        self.assertEqual(self.post({"show": "ilha", "episode": 1}).json(), {"progress": {"ilha": 1}})

    def test_rejects_unknown_episode(self):
        self.client.force_login(self.user)
        self.assertEqual(self.post({"show": "ilha", "episode": 9}).status_code, 400)


class SyncProgressTests(BaseShowTestCase):
    url = reverse("shows:sync_progress")

    def post(self, data):
        return self.client.post(self.url, json.dumps(data), content_type="application/json")

    def test_requires_login(self):
        resp = self.post({"ilha": 2})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(UserShowProgress.objects.exists())

    def test_creates_progress(self):
        self.client.force_login(self.user)
        resp = self.post({"ilha": 2})
        self.assertEqual(resp.json(), {"progress": {"ilha": 2}})

    def test_account_progress_wins_over_browser(self):
        UserShowProgress.objects.create(user=self.user, show=self.show, current_episode=self.ep1)
        self.client.force_login(self.user)
        self.assertEqual(self.post({"ilha": 3}).json(), {"progress": {"ilha": 1}})

    def test_ignores_unknown_show_and_episode(self):
        self.client.force_login(self.user)
        self.assertEqual(self.post({"nope": 1, "ilha": 99}).json(), {"progress": {}})

    def test_rejects_invalid_json(self):
        self.client.force_login(self.user)
        resp = self.client.post(self.url, "not json", content_type="application/json")
        self.assertEqual(resp.status_code, 400)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ImportShowTests(TestCase):
    def data(self):
        with open("docs/example_show.json", encoding="utf-8") as f:
            return json.load(f)

    def test_imports_example_file(self):
        from .importers import import_show

        result = import_show(self.data(), download_photos=False)
        show = result.show
        self.assertTrue(result.created)
        self.assertEqual(show.episodes.count(), 4)
        self.assertEqual(Participant.objects.get(name="Enzo Rocha").eliminated_in.number, 1)
        self.assertIsNone(Participant.objects.get(name="Bruna Toledo").eliminated_in)

    def test_reimport_updates_instead_of_duplicating(self):
        from .importers import import_show

        import_show(self.data(), download_photos=False)
        data = self.data()
        data["episodes"][0]["eliminated"] = []
        data["episodes"][3]["eliminated"] = ["Enzo Rocha"]
        result = import_show(data, download_photos=False)
        self.assertFalse(result.created)
        self.assertEqual(RealityShow.objects.count(), 1)
        self.assertEqual(Participant.objects.count(), 4)
        self.assertEqual(Participant.objects.get(name="Enzo Rocha").eliminated_in.number, 4)

    def test_invalid_json_lists_errors_and_saves_nothing(self):
        from .importers import ShowImportError, import_show

        data = self.data()
        data["episodes"][1]["eliminated"] = ["Ninguém", "Enzo Rocha"]
        with self.assertRaises(ShowImportError) as ctx:
            import_show(data, download_photos=False)
        self.assertIn("'Ninguém' não está em 'participants'", str(ctx.exception))
        self.assertIn("'Enzo Rocha' aparece eliminado nos episódios 1 e 2", str(ctx.exception))
        self.assertFalse(RealityShow.objects.exists())

    def test_photo_download_failure_is_a_warning(self):
        from .importers import import_show

        data = self.data()
        data["participants"][0]["photo_url"] = "https://example.com/a.jpg"
        data["participants"][1]["photo_url"] = "https://example.com/b.jpg"

        def fetch(url):
            if url.endswith("b.jpg"):
                raise ValueError("404")
            return "photo.gif", TINY_GIF

        result = import_show(data, fetch=fetch)
        self.assertEqual(result.photos, 1)
        self.assertTrue(Participant.objects.get(name="Bruna Toledo").photo)
        self.assertIn("foto de Caio Mendes: 404", result.warnings)

    def test_admin_import_page(self):
        admin = User.objects.create_superuser("root", password="x-pass-123")
        self.client.force_login(admin)
        url = reverse("admin:shows_realityshow_import")
        resp = self.client.post(url, {"text": json.dumps(self.data())})
        show = RealityShow.objects.get(slug="ilha-zero")
        self.assertRedirects(resp, reverse("admin:shows_realityshow_change", args=[show.pk]))

    def test_management_command(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("import_show", "docs/example_show.json", "--no-photos", stdout=out)
        self.assertIn("Ilha Zero criado", out.getvalue())

    def test_management_command_check_saves_nothing(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("import_show", "docs/example_show.json", "--check", stdout=out)
        self.assertIn("JSON válido: 4 participantes, 4 episódios", out.getvalue())
        self.assertFalse(RealityShow.objects.exists())
