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

from shows.models import Episode, Participant, RealityShow, UserShowProgress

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

