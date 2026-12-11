"""Flag de importação "overwrite_photos" (plano 20261210-feature-photo-url-suggestions-voting, D14)."""

import json
import os
import tempfile
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from shows.importers import ShowImportError, import_show, validate
from shows.models import Episode, Participant, RealityShow

from .base import TEMP_MEDIA

BRUNA_1 = "https://img.example.com/bruna-1.jpg"
BRUNA_2 = "https://img.example.com/bruna-2.jpg"
CAIO_1 = "https://img.example.com/caio-1.jpg"
FLAG_ERROR = "'overwrite_photos' precisa ser true ou false."
KEPT_SUMMARY = (
    'Ilha Zero atualizado: 4 episódios, 4 participantes, 0 imagens. '
    'Fotos mantidas: 1 (use "overwrite_photos": true para substituir).'
)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ImportOverwritePhotosTests(TestCase):
    def data(self, bruna=None, caio=None, **top):
        with open("docs/example_show.json", encoding="utf-8") as f:
            data = json.load(f)
        data["participants"][0]["photo_url"] = bruna
        data["participants"][1]["photo_url"] = caio
        data.update(top)
        return data

    def photo(self, name):
        return Participant.objects.get(name=name).photo_url

    def first_import(self):
        result = import_show(self.data(BRUNA_1, CAIO_1))
        self.assertEqual(result.images, 2)
        self.assertEqual(result.photos_kept, 0)

    def write(self, data):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.addCleanup(os.remove, path)
        return path

    # --- AC26 ---
    def test_reimport_without_flag_keeps_photo(self):
        self.first_import()
        result = import_show(self.data(BRUNA_2, None))
        self.assertFalse(result.created)
        self.assertEqual(self.photo("Bruna Toledo"), BRUNA_1)
        self.assertEqual(self.photo("Caio Mendes"), CAIO_1)
        self.assertEqual(result.images, 0)
        self.assertEqual(result.photos_kept, 1)
        self.assertEqual(result.summary(), KEPT_SUMMARY)

    def test_reimport_same_url_is_not_counted_as_kept(self):
        self.first_import()
        result = import_show(self.data(BRUNA_1, None))
        self.assertEqual(self.photo("Bruna Toledo"), BRUNA_1)
        self.assertEqual(result.photos_kept, 0)
        self.assertEqual(result.summary(), "Ilha Zero atualizado: 4 episódios, 4 participantes, 0 imagens.")

    # --- AC27 ---
    def test_reimport_without_flag_fills_empty_photo(self):
        import_show(self.data())
        result = import_show(self.data(None, CAIO_1))
        self.assertEqual(self.photo("Caio Mendes"), CAIO_1)
        self.assertEqual(result.images, 1)
        self.assertEqual(result.photos_kept, 0)

    # --- AC28 ---
    def test_reimport_without_flag_new_participant_gets_photo(self):
        self.first_import()
        data = self.data(BRUNA_1, CAIO_1)
        data["participants"].append({
            "name": "Zeca", "short_description": "x", "long_description": "",
            "photo_url": "https://img.example.com/zeca.jpg",
        })
        result = import_show(data)
        self.assertEqual(self.photo("Zeca"), "https://img.example.com/zeca.jpg")
        self.assertEqual(result.images, 1)
        self.assertEqual(result.photos_kept, 0)

    # --- AC29 ---
    def test_reimport_with_flag_overwrites(self):
        self.first_import()
        result = import_show(self.data(BRUNA_2, None, overwrite_photos=True))
        self.assertEqual(self.photo("Bruna Toledo"), BRUNA_2)
        self.assertEqual(self.photo("Caio Mendes"), CAIO_1)
        self.assertEqual(result.images, 1)
        self.assertEqual(result.photos_kept, 0)
        self.assertEqual(result.summary(), "Ilha Zero atualizado: 4 episódios, 4 participantes, 1 imagens.")

    def test_reimport_with_flag_empty_string_keeps_url(self):
        self.first_import()
        import_show(self.data("", None, overwrite_photos=True))
        self.assertEqual(self.photo("Bruna Toledo"), BRUNA_1)

    # --- AC30 ---
    def test_false_and_null_same_as_absent(self):
        for value in (False, None):
            with self.subTest(overwrite_photos=value):
                RealityShow.objects.all().delete()
                self.first_import()
                result = import_show(self.data(BRUNA_2, None, overwrite_photos=value))
                self.assertEqual(self.photo("Bruna Toledo"), BRUNA_1)
                self.assertEqual(self.photo("Caio Mendes"), CAIO_1)
                self.assertEqual(result.images, 0)
                self.assertEqual(result.photos_kept, 1)
                self.assertEqual(result.summary(), KEPT_SUMMARY)

    # --- AC31 ---
    def test_invalid_flag_rejected_by_validate(self):
        for value in ("true", 1, "yes"):
            with self.subTest(overwrite_photos=value):
                self.assertIn(FLAG_ERROR, validate(self.data(overwrite_photos=value)))

    def test_valid_flag_passes_validate(self):
        for value in (True, False, None):
            with self.subTest(overwrite_photos=value):
                self.assertEqual(validate(self.data(overwrite_photos=value)), [])

    def test_invalid_flag_import_writes_nothing(self):
        self.first_import()
        counts = (RealityShow.objects.count(), Episode.objects.count(), Participant.objects.count())
        for value in ("true", 1, "yes"):
            with self.subTest(overwrite_photos=value):
                with self.assertRaises(ShowImportError) as ctx:
                    import_show(self.data(BRUNA_2, None, overwrite_photos=value))
                self.assertIn(FLAG_ERROR, str(ctx.exception))
                self.assertEqual(
                    (RealityShow.objects.count(), Episode.objects.count(), Participant.objects.count()), counts
                )
                self.assertEqual(self.photo("Bruna Toledo"), BRUNA_1)

    def test_invalid_flag_fails_check(self):
        for value in ("true", 1, "yes"):
            with self.subTest(overwrite_photos=value):
                path = self.write(self.data(overwrite_photos=value))
                with self.assertRaises(CommandError) as ctx:
                    call_command("import_show", path, "--check", stdout=StringIO())
                self.assertIn(FLAG_ERROR, str(ctx.exception))
        self.assertFalse(RealityShow.objects.exists())

    def test_invalid_flag_import_command_writes_nothing(self):
        path = self.write(self.data(overwrite_photos="true"))
        with self.assertRaises(CommandError) as ctx:
            call_command("import_show", path, stdout=StringIO())
        self.assertIn(FLAG_ERROR, str(ctx.exception))
        self.assertFalse(RealityShow.objects.exists())

    def test_valid_flag_passes_check(self):
        out = StringIO()
        call_command("import_show", self.write(self.data(overwrite_photos=True)), "--check", stdout=out)
        self.assertIn("JSON válido: 4 participantes, 4 episódios", out.getvalue())

    # --- AC32 ---
    def test_no_photos_beats_flag(self):
        data = self.data(BRUNA_1, CAIO_1)
        data["show"]["cover_url"] = "https://img.example.com/c1.jpg"
        import_show(data)
        data = self.data(BRUNA_2, None, overwrite_photos=True)
        data["show"]["cover_url"] = "https://img.example.com/c2.jpg"
        result = import_show(data, with_images=False)
        self.assertEqual(self.photo("Bruna Toledo"), BRUNA_1)
        self.assertEqual(RealityShow.objects.get(slug="ilha-zero").cover_url, "https://img.example.com/c1.jpg")
        self.assertEqual(result.images, 0)

    # --- AC33 ---
    def test_cover_unaffected_by_flag(self):
        data = self.data()
        data["show"]["cover_url"] = "https://img.example.com/c1.jpg"
        import_show(data)
        data = self.data()
        data["show"]["cover_url"] = "https://img.example.com/c2.jpg"
        result = import_show(data)
        self.assertEqual(RealityShow.objects.get(slug="ilha-zero").cover_url, "https://img.example.com/c2.jpg")
        self.assertEqual(result.images, 1)
        self.assertEqual(result.photos_kept, 0)
