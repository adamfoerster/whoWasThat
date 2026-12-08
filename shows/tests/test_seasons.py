import json
import re

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from shows.models import Episode, RealityShow, UserShowProgress

from .base import TEMP_MEDIA, BaseShowTestCase


def _series_model():
    # Importado tarde: enquanto `Series` não existir, só estes testes falham.
    from shows.models import Series

    return Series


PLANO_1_TAG = (
    '<img class="show-card__cover" src="https://img.example.com/plano-1.jpg" alt="" '
    'loading="lazy" referrerpolicy="no-referrer" data-img-fallback>'
)
SPOILERS = ["Duda", "Edu", "Fabi", "Duda sai", "Abertura", "Volta"]


class SeasonTestCase(BaseShowTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Series = _series_model()
        cls.plano = Series.objects.create(
            name="Plano", slug="plano", cover_url="https://img.example.com/plano.jpg"
        )
        cls.p1 = RealityShow.objects.create(
            name="Plano 1", slug="plano-1", series=cls.plano, season_number=1, year=2023,
            cover_url="https://img.example.com/plano-1.jpg",
        )
        cls.p1ep1 = Episode.objects.create(show=cls.p1, number=1, title="Abertura")
        cls.p1ep2 = Episode.objects.create(show=cls.p1, number=2, title="Duda sai")
        cls.make_participant("Duda", show=cls.p1, eliminated_in=cls.p1ep1)
        cls.make_participant("Edu", show=cls.p1)
        cls.p2 = RealityShow.objects.create(
            name="Plano 2", slug="plano-2", series=cls.plano, season_number=2,
            cover_url="https://img.example.com/plano-2.jpg",
        )
        cls.p2ep1 = Episode.objects.create(show=cls.p2, number=1, title="Volta")
        cls.make_participant("Fabi", show=cls.p2)
        cls.solo = Series.objects.create(name="Solo", slug="solo")
        cls.solo1 = RealityShow.objects.create(
            name="Solo 1", slug="solo-1", series=cls.solo, season_number=1
        )
        Episode.objects.create(show=cls.solo1, number=1)
        cls.vazio = Series.objects.create(name="Vazio", slug="vazio")


class SeriesModelTests(SeasonTestCase):
    def test_cover_src_prefers_url(self):
        self.assertEqual(self.plano.cover_src, "https://img.example.com/plano.jpg")

    def test_full_clean_rejects_http_cover_url(self):
        Series = _series_model()
        with self.assertRaises(ValidationError) as ctx:
            Series(name="x", slug="x", cover_url="http://a/b.jpg").full_clean()
        self.assertIn("cover_url", ctx.exception.message_dict)

    def test_season_number_required_with_series(self):
        with self.assertRaises(ValidationError) as ctx:
            RealityShow(name="X", slug="x", series=self.plano).full_clean()
        self.assertIn("season_number", ctx.exception.message_dict)

    def test_unique_season_per_series(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RealityShow.objects.create(name="Y", slug="y", series=self.plano, season_number=1)


class HomeSeasonsTests(SeasonTestCase):
    def test_catalog_entries(self):
        resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'data-show-link="ilha"')
        self.assertContains(resp, 'data-show-link="solo-1"')
        self.assertContains(resp, 'href="/series/plano/"')
        self.assertContains(resp, "https://img.example.com/plano.jpg")
        self.assertContains(resp, "2 SEASONS")
        self.assertNotContains(resp, 'data-show-link="plano-1"')
        self.assertNotContains(resp, 'data-show-link="plano-2"')
        self.assertNotContains(resp, 'href="/series/solo/"')
        self.assertNotContains(resp, "Vazio")

    def test_following_includes_season_without_home_card(self):
        UserShowProgress.objects.create(user=self.user, show=self.p2, current_episode=self.p2ep1)
        self.client.force_login(self.user)
        resp = self.client.get("/")
        self.assertEqual([s.slug for s in resp.context["following"]], ["plano-2"])
        self.assertContains(resp, "EP 1 / 1")

    def test_show_index_json(self):
        resp = self.client.get("/")
        m = re.search(
            r'<script id="show-index" type="application/json">(.*?)</script>',
            resp.content.decode(),
            re.S,
        )
        self.assertIsNotNone(m)
        index = json.loads(m.group(1))
        self.assertEqual(set(index), {"ilha", "plano-1", "plano-2", "solo-1"})
        self.assertEqual(index["plano-2"], {"name": "Plano 2", "url": "/shows/plano-2/", "total": 1})


class SeasonPickerTests(SeasonTestCase):
    def test_lists_seasons_in_order(self):
        resp = self.client.get("/series/plano/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([s.slug for s in resp.context["seasons"]], ["plano-1", "plano-2"])
        self.assertContains(resp, PLANO_1_TAG, html=False)
        self.assertContains(resp, 'href="/shows/plano-1/"')
        self.assertContains(resp, 'data-show-link="plano-2"')
        self.assertContains(resp, "Season 1")
        self.assertContains(resp, "Season 2")

    def test_single_season_redirects(self):
        resp = self.client.get("/series/solo/")
        self.assertRedirects(resp, "/shows/solo-1/", fetch_redirect_response=False)

    def test_empty_redirects_home(self):
        resp = self.client.get("/series/vazio/")
        self.assertRedirects(resp, "/", fetch_redirect_response=False)

    def test_unknown_404(self):
        self.assertEqual(self.client.get("/series/nada/").status_code, 404)


class SeasonSpoilerTests(SeasonTestCase):
    def test_picker_and_home_hide_season_content(self):
        for url in ("/series/plano/", "/"):
            resp = self.client.get(url)
            for text in SPOILERS:
                with self.subTest(url=url, text=text):
                    self.assertNotContains(resp, text)

    def test_progress_is_per_season(self):
        UserShowProgress.objects.create(user=self.user, show=self.p1, current_episode=self.p1ep2)
        self.client.force_login(self.user)
        resp = self.client.get("/series/plano/")
        seasons = resp.context["seasons"]
        self.assertEqual(seasons[0].current, 2)
        self.assertIsNone(seasons[1].current)
        self.assertContains(resp, "EP <span data-follow-ep>2</span>", count=1)

    def test_episode_page_isolated_from_other_season(self):
        resp = self.client.get("/shows/plano-1/ep/1/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Fabi")
        self.assertContains(resp, "Duda")
        self.assertContains(resp, "Edu")


class SeasonNavTests(SeasonTestCase):
    def test_back_link_to_picker(self):
        self.assertContains(self.client.get("/shows/plano-1/ep/1/"), 'href="/series/plano/"')
        for url in ("/shows/solo-1/ep/1/", "/shows/ilha/ep/1/"):
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertNotContains(resp, "/series/")


class SeriesAdminTests(SeasonTestCase):
    def setUp(self):
        admin = User.objects.create_superuser("root", password="x-pass-123")
        self.client.force_login(admin)

    def test_series_changelist(self):
        resp = self.client.get("/admin/shows/series/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "plano.jpg")

    def test_show_change_form_has_season_fields(self):
        resp = self.client.get(f"/admin/shows/realityshow/{self.p1.pk}/change/")
        self.assertContains(resp, 'name="series"')
        self.assertContains(resp, 'name="season_number"')

    def test_show_changelist_filters_by_series(self):
        resp = self.client.get(f"/admin/shows/realityshow/?series__id__exact={self.plano.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Plano 1")
        self.assertNotContains(resp, "Solo 1")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ImportSeasonTests(TestCase):
    def data(self, **show_keys):
        with open("docs/example_show.json", encoding="utf-8") as f:
            data = json.load(f)
        data["show"].update(show_keys)
        return data

    def test_import_links_series_and_season(self):
        from shows.importers import import_show

        Series = _series_model()
        show = import_show(
            self.data(series={"name": "Plano", "slug": "plano"}, season=2), with_images=False
        ).show
        self.assertTrue(Series.objects.filter(slug="plano").exists())
        show.refresh_from_db()
        self.assertEqual(show.series.slug, "plano")
        self.assertEqual(show.season_number, 2)

    def test_reimport_without_series_keeps_link(self):
        from shows.importers import import_show

        import_show(self.data(series={"name": "Plano", "slug": "plano"}, season=2), with_images=False)
        show = import_show(self.data(), with_images=False).show
        show.refresh_from_db()
        self.assertEqual(show.series.slug, "plano")
        self.assertEqual(show.season_number, 2)

    def test_invalid_series_data_saves_nothing(self):
        from shows.importers import ShowImportError, import_show

        Series = _series_model()
        cases = {
            "season zero": {"series": {"name": "Plano"}, "season": 0},
            "season not int": {"series": {"name": "Plano"}, "season": "x"},
            "series without name": {"series": {}, "season": 1},
            "http cover": {"series": {"name": "Plano", "cover_url": "http://a/b.jpg"}, "season": 1},
            "series without season": {"series": {"name": "Plano"}},
        }
        for label, keys in cases.items():
            with self.subTest(label):
                with self.assertRaises(ShowImportError):
                    import_show(self.data(**keys), with_images=False)
                self.assertEqual(RealityShow.objects.count(), 0)
                self.assertEqual(Series.objects.count(), 0)

    def test_duplicate_season_in_series_reports_error(self):
        from shows.importers import ShowImportError, import_show, validate

        Series = _series_model()
        first = import_show(self.data(series={"name": "Plano", "slug": "plano"}, season=1), with_images=False).show
        other = self.data(slug="outro", name="Outro", series={"name": "Plano", "slug": "plano"}, season=1)
        self.assertTrue(validate(other))
        with self.assertRaises(ShowImportError):
            import_show(other, with_images=False)
        self.assertEqual(list(RealityShow.objects.values_list("slug", flat=True)), [first.slug])
        self.assertEqual(Series.objects.count(), 1)
        first.refresh_from_db()
        self.assertEqual(first.season_number, 1)
        # Reimporting the same show for the same season is still fine.
        import_show(self.data(series={"name": "Plano", "slug": "plano"}, season=1), with_images=False)

    def test_empty_series_slug_reports_error(self):
        from shows.importers import ShowImportError, import_show

        Series = _series_model()
        with self.assertRaises(ShowImportError):
            import_show(self.data(series={"name": "!!!"}, season=1), with_images=False)
        self.assertEqual(Series.objects.count(), 0)

    def test_file_without_series_imports_as_before(self):
        from shows.importers import import_show

        show = import_show(self.data(), with_images=False).show
        show.refresh_from_db()
        self.assertIsNone(show.series)
        self.assertIsNone(show.season_number)
