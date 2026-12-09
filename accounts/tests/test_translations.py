from django.test import SimpleTestCase
from django.utils import translation


class TranslationTests(SimpleTestCase):
    def test_verification_subject_translated(self):
        for lang, text in (
            ("pt-br", "Confirme seu e-mail no whoWasThat"),
            ("es", "Confirma tu correo en whoWasThat"),
            ("en", "Confirm your email on whoWasThat"),
        ):
            with translation.override(lang):
                self.assertEqual(translation.gettext("Confirm your email on whoWasThat"), text)
