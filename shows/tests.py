import json
import re
import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Episode, Participant, RealityShow, UserShowProgress

TEMP_MEDIA = tempfile.mkdtemp()
COVER = "https://img.example.com/ilha-cover.jpg"
CAIO_URL = "https://img.example.com/caio.jpg"
COVER_TAG = (
    '<img class="show-card__cover" src="https://img.example.com/ilha-cover.jpg" alt="" '
    'loading="lazy" referrerpolicy="no-referrer" data-img-fallback>'
)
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

    def test_full_clean_rejects_http_cover_url(self):
        self.show.cover_url = "http://img.example.com/c.jpg"
        with self.assertRaises(ValidationError) as ctx:
            self.show.full_clean()
        self.assertIn("cover_url", ctx.exception.message_dict)

    def test_full_clean_rejects_http_photo_url(self):
        ana = Participant.objects.get(name="Ana")
        ana.photo_url = "http://img.example.com/a.jpg"
        with self.assertRaises(ValidationError) as ctx:
            ana.full_clean()
        self.assertIn("photo_url", ctx.exception.message_dict)

    def test_participants_at_lists_everyone_in_game_first(self):
        names = [p.name for p in self.show.participants_at(self.ep3)]
        self.assertEqual(names, ["Ana", "Bia", "Caio"])
        names = [p.name for p in self.show.participants_at(self.ep2)]
        self.assertEqual(names, ["Ana", "Caio", "Bia"])

    def test_initials(self):
        self.assertEqual(Participant(name="Bruna Toledo Lima").initials, "BT")

    def test_photo_src_prefers_url_over_file(self):
        self.ana.photo_url = "https://img.example.com/ana.jpg"
        self.ana.save()
        self.assertEqual(Participant.objects.get(pk=self.ana.pk).photo_src, "https://img.example.com/ana.jpg")

    def test_photo_src_falls_back_to_uploaded_file(self):
        bia = Participant.objects.get(pk=self.bia.pk)
        self.assertEqual(bia.photo_src, bia.photo.url)
        self.assertTrue(bia.photo_src.startswith("/media/participants/Bia"))

    def test_photo_src_empty_without_images(self):
        duda = Participant.objects.create(show=self.show, name="Duda", short_description="a", long_description="b")
        self.assertEqual(duda.photo_src, "")

    def test_cover_src(self):
        show = RealityShow.objects.get(pk=self.show.pk)
        self.assertEqual(show.cover_src, "")
        show.cover_url = COVER
        show.save()
        self.assertEqual(RealityShow.objects.get(pk=self.show.pk).cover_src, COVER)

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


IMG_SRC_RE = re.compile(r'<img[^>]*\ssrc="([^"]+)"')
IMG_ALT_RE = re.compile(r'<img[^>]*\salt="([^"]*)"')


class CoverImageViewTests(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.show.cover_url = COVER
        cls.show.save()
        cls.caio.photo_url = CAIO_URL
        cls.caio.save()
        cls.other = RealityShow.objects.create(name="Outro", slug="outro")
        cls.other_ep1 = Episode.objects.create(show=cls.other, number=1)

    def html(self, url):
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def caio_detail_url(self):
        return reverse("shows:participant_detail", args=[self.caio.pk]) + "?ep=1"

    def test_show_list_renders_cover(self):
        resp = self.client.get(reverse("shows:show_list"))
        self.assertContains(resp, COVER_TAG, count=1)
        self.assertEqual(resp.content.count(b"show-card__cover"), 1)

    def test_episode_header_renders_cover(self):
        html = self.html(self.ep1.get_absolute_url())
        self.assertIn('class="show-cover"', html)
        self.assertIn(f'src="{COVER}"', html)
        self.assertNotIn("show-cover", self.html(self.other_ep1.get_absolute_url()))

    def test_photo_uses_url_and_keeps_initials(self):
        Participant.objects.create(show=self.show, name="Duda", short_description="a", long_description="b")
        html = self.html(self.ep1.get_absolute_url())
        self.assertIn(
            f'>C<img src="{CAIO_URL}" alt="" loading="lazy" referrerpolicy="no-referrer" data-img-fallback>', html
        )
        self.assertIn(f'src="{Participant.objects.get(pk=self.ana.pk).photo.url}"', html)
        self.assertRegex(html, r'<span class="person__photo tint-\d+">D</span>')

    def test_participant_detail_uses_photo_url(self):
        self.assertIn(f'src="{CAIO_URL}"', self.html(self.caio_detail_url()))

    def test_images_identical_across_episodes(self):
        ep1 = set(IMG_SRC_RE.findall(self.html(self.ep1.get_absolute_url())))
        ep3 = set(IMG_SRC_RE.findall(self.html(self.ep3.get_absolute_url())))
        expected = {
            COVER,
            CAIO_URL,
            Participant.objects.get(pk=self.ana.pk).photo.url,
            Participant.objects.get(pk=self.bia.pk).photo.url,
        }
        self.assertEqual(ep1, expected)
        self.assertEqual(ep3, expected)

    def test_img_alt_is_always_empty(self):
        urls = [
            reverse("shows:show_list"),
            self.ep1.get_absolute_url(),
            self.ep3.get_absolute_url(),
            self.caio_detail_url(),
        ]
        for url in urls:
            html = self.html(url)
            alts = IMG_ALT_RE.findall(html)
            self.assertTrue(alts, url)
            self.assertEqual(set(alts), {""}, url)
            self.assertEqual(html.count("<img"), html.count('alt=""'), url)

    def test_cover_independent_of_progress(self):
        progress = UserShowProgress.objects.create(user=self.user, show=self.show, current_episode=self.ep1)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("shows:show_list")), COVER_TAG)
        progress.current_episode = self.ep3
        progress.save()
        self.assertContains(self.client.get(reverse("shows:show_list")), COVER_TAG)

    def test_admin_shows_url_fields_and_thumbs(self):
        Participant.objects.create(
            show=self.show, name="Duda", short_description="a", long_description="b",
            photo_url="https://img.example.com/duda.jpg",
        )
        admin = User.objects.create_superuser("root", password="x-pass-123")
        self.client.force_login(admin)
        change = self.html(reverse("admin:shows_realityshow_change", args=[self.show.pk]))
        self.assertIn('name="cover_url"', change)
        self.assertIn('name="cover_image"', change)
        self.assertIn('name="participants-0-photo_url"', change)
        self.assertIn('src="https://img.example.com/duda.jpg"', self.html(reverse("admin:shows_participant_changelist")))
        self.assertIn(f'src="{COVER}"', self.html(reverse("admin:shows_realityshow_changelist")))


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

        result = import_show(self.data(), with_images=False)
        show = result.show
        self.assertTrue(result.created)
        self.assertEqual(show.episodes.count(), 4)
        self.assertEqual(Participant.objects.get(name="Enzo Rocha").eliminated_in.number, 1)
        self.assertIsNone(Participant.objects.get(name="Bruna Toledo").eliminated_in)

    def test_reimport_updates_instead_of_duplicating(self):
        from .importers import import_show

        import_show(self.data(), with_images=False)
        data = self.data()
        data["episodes"][0]["eliminated"] = []
        data["episodes"][3]["eliminated"] = ["Enzo Rocha"]
        result = import_show(data, with_images=False)
        self.assertFalse(result.created)
        self.assertEqual(RealityShow.objects.count(), 1)
        self.assertEqual(Participant.objects.count(), 4)
        self.assertEqual(Participant.objects.get(name="Enzo Rocha").eliminated_in.number, 4)

    def test_invalid_json_lists_errors_and_saves_nothing(self):
        from .importers import ShowImportError, import_show

        data = self.data()
        data["episodes"][1]["eliminated"] = ["Ninguém", "Enzo Rocha"]
        with self.assertRaises(ShowImportError) as ctx:
            import_show(data, with_images=False)
        self.assertIn("'Ninguém' não está em 'participants'", str(ctx.exception))
        self.assertIn("'Enzo Rocha' aparece eliminado nos episódios 1 e 2", str(ctx.exception))
        self.assertFalse(RealityShow.objects.exists())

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
        self.assertIn("Ilha Zero criado: 4 episódios, 4 participantes, 0 imagens.", out.getvalue())

    def test_management_command_check_saves_nothing(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("import_show", "docs/example_show.json", "--check", stdout=out)
        self.assertIn("JSON válido: 4 participantes, 4 episódios", out.getvalue())
        self.assertFalse(RealityShow.objects.exists())

    # --- image URLs (cover_url / photo_url) ---

    def data_with_images(self):
        data = self.data()
        data["show"]["cover_url"] = "https://img.example.com/ilha-zero.jpg"
        data["participants"][0]["photo_url"] = "https://img.example.com/bruna.jpg"
        return data

    def test_imports_cover_and_photo_urls(self):
        from .importers import import_show

        result = import_show(self.data_with_images())
        show = RealityShow.objects.get(slug="ilha-zero")
        self.assertEqual(show.cover_url, "https://img.example.com/ilha-zero.jpg")
        bruna = Participant.objects.get(name="Bruna Toledo")
        self.assertEqual(bruna.photo_url, "https://img.example.com/bruna.jpg")
        self.assertFalse(bruna.photo)
        self.assertEqual(Participant.objects.get(name="Caio Mendes").photo_url, "")
        self.assertEqual(result.images, 2)
        self.assertEqual(result.summary(), "Ilha Zero criado: 4 episódios, 4 participantes, 2 imagens.")

    def test_import_makes_no_network_request(self):
        from .importers import import_show

        boom = AssertionError("network")
        with mock.patch("urllib.request.urlopen", side_effect=boom), \
                mock.patch("socket.create_connection", side_effect=boom):
            result = import_show(self.data_with_images())
        self.assertEqual(result.images, 2)

    def test_reimport_overwrites_url_and_keeps_on_null(self):
        from .importers import import_show

        data = self.data()
        data["show"]["cover_url"] = "https://img.example.com/c1.jpg"
        data["participants"][0]["photo_url"] = "https://img.example.com/bruna-1.jpg"
        data["participants"][1]["photo_url"] = "https://img.example.com/caio-1.jpg"
        import_show(data)
        data = self.data()
        data["participants"][0]["photo_url"] = "https://img.example.com/bruna-2.jpg"
        data["participants"][1]["photo_url"] = None
        result = import_show(data)
        self.assertFalse(result.created)
        self.assertEqual(result.images, 1)
        self.assertEqual(Participant.objects.get(name="Bruna Toledo").photo_url, "https://img.example.com/bruna-2.jpg")
        self.assertEqual(Participant.objects.get(name="Caio Mendes").photo_url, "https://img.example.com/caio-1.jpg")
        self.assertEqual(RealityShow.objects.get(slug="ilha-zero").cover_url, "https://img.example.com/c1.jpg")

    def test_reimport_with_empty_string_keeps_url(self):
        from .importers import import_show

        data = self.data()
        data["participants"][0]["photo_url"] = "https://img.example.com/bruna-1.jpg"
        import_show(data)
        data["participants"][0]["photo_url"] = ""
        import_show(data)
        self.assertEqual(Participant.objects.get(name="Bruna Toledo").photo_url, "https://img.example.com/bruna-1.jpg")

    def test_reimport_never_touches_uploaded_file(self):
        from .importers import import_show

        import_show(self.data())
        bruna = Participant.objects.get(name="Bruna Toledo")
        bruna.photo = SimpleUploadedFile("b.gif", TINY_GIF, content_type="image/gif")
        bruna.save()
        name = bruna.photo.name
        import_show(self.data_with_images())
        bruna = Participant.objects.get(name="Bruna Toledo")
        self.assertTrue(bruna.photo)
        self.assertEqual(bruna.photo.name, name)
        self.assertEqual(bruna.photo_src, "https://img.example.com/bruna.jpg")

    def test_invalid_image_urls_are_reported_and_nothing_saved(self):
        from .importers import ShowImportError, import_show

        data = self.data()
        data["show"]["cover_url"] = "not a url"
        data["participants"][0]["photo_url"] = "ftp://img.example.com/a.jpg"
        data["participants"][1]["photo_url"] = "http://img.example.com/b.jpg"
        long_url = "https://img.example.com/" + "a" * 480 + ".jpg"
        self.assertEqual(len(long_url), 508)
        data["participants"][2]["photo_url"] = long_url
        with self.assertRaises(ShowImportError) as ctx:
            import_show(data)
        msg = str(ctx.exception)
        self.assertIn("'show.cover_url' precisa ser uma URL https.", msg)
        self.assertIn("participants[0]: 'photo_url' precisa ser uma URL https.", msg)
        self.assertIn("participants[1]: 'photo_url' precisa ser uma URL https.", msg)
        self.assertIn("participants[2]: 'photo_url' passa de 500 caracteres.", msg)
        self.assertFalse(RealityShow.objects.exists())

    def test_importer_rejects_urls_the_model_validator_rejects(self):
        from .importers import ShowImportError, import_show

        data = self.data()
        data["show"]["cover_url"] = "https://img/a.jpg"
        data["participants"][0]["photo_url"] = "https://x.com/a b.jpg"
        with self.assertRaises(ShowImportError) as ctx:
            import_show(data)
        msg = str(ctx.exception)
        self.assertIn("'show.cover_url' precisa ser uma URL https.", msg)
        self.assertIn("participants[0]: 'photo_url' precisa ser uma URL https.", msg)
        self.assertFalse(RealityShow.objects.exists())

    def test_check_reports_bad_url(self):
        import os

        from django.core.management import CommandError, call_command

        data = self.data()
        data["participants"][0]["photo_url"] = "ftp://img.example.com/a.jpg"
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        try:
            with self.assertRaises(CommandError) as ctx:
                call_command("import_show", path, "--check")
        finally:
            os.remove(path)
        self.assertIn("participants[0]: 'photo_url' precisa ser uma URL https.", str(ctx.exception))
        self.assertFalse(RealityShow.objects.exists())

    def test_without_images_ignores_urls(self):
        from .importers import import_show

        result = import_show(self.data_with_images(), with_images=False)
        self.assertEqual(RealityShow.objects.get(slug="ilha-zero").cover_url, "")
        self.assertEqual(Participant.objects.get(name="Bruna Toledo").photo_url, "")
        self.assertEqual(result.images, 0)
