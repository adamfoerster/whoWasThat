from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import HTTPS_ONLY, PhotoSuggestion


class PhotoSuggestionForm(forms.Form):
    """One https URL for a participant's photo (D8). The server never fetches it."""

    url = forms.URLField(
        label=_("Photo URL"),
        max_length=500,
        assume_scheme="https",
        validators=[HTTPS_ONLY],
        error_messages={"invalid": _("Enter an https:// link to an image.")},
        widget=forms.URLInput(attrs={"placeholder": "https://", "autocomplete": "off", "data-preview-input": True}),
    )

    def __init__(self, *args, participant, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.participant = participant
        self.user = user

    def clean_url(self):
        url = self.cleaned_data["url"]
        PhotoSuggestion.objects.check_new(self.participant, self.user, url)
        return url

    def save(self):
        """Creates the suggestion atomically; re-checks under a lock, so a raced duplicate becomes a form error."""
        try:
            return PhotoSuggestion.objects.suggest(self.participant, self.user, self.cleaned_data["url"])
        except ValidationError as e:
            self.add_error("url", e)
            return None
