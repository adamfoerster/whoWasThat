from datetime import timedelta

from django.contrib.auth import login, get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import CreateView

from shows.models import PhotoSuggestion, ScoreEvent

from .emails import send_verification_email
from .forms import SignUpForm
from .models import Profile
from .tokens import email_verification_token

EMAIL_BACKEND_PATH = "accounts.backends.EmailBackend"
RESEND_THROTTLE = timedelta(seconds=60)


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "registration/signup.html"

    def form_valid(self, form):
        user = form.save()
        self.object = user
        Profile.for_user(user)
        login(self.request, user, backend=EMAIL_BACKEND_PATH)
        ok = send_verification_email(self.request, user)
        url = reverse("verify_email_sent")
        return redirect(url if ok else f"{url}?sent=0")


@login_required
def verify_email_sent(request):
    return render(
        request,
        "registration/verify_sent.html",
        {
            "failed": request.GET.get("sent") == "0",
            "throttled": request.GET.get("throttled") == "1",
            "verified": Profile.for_user(request.user).email_verified_at is not None,
        },
    )


@require_GET
def verify_email(request, uidb64, token):
    user = None
    try:
        user = get_user_model().objects.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (TypeError, ValueError, OverflowError, UnicodeDecodeError, get_user_model().DoesNotExist):
        pass
    if user is None or not email_verification_token.check_token(user, token):
        return render(request, "registration/verify_invalid.html", status=400)
    profile = Profile.for_user(user)
    profile.email_verified_at = timezone.now()
    profile.save(update_fields=["email_verified_at"])
    return render(request, "registration/verify_done.html")


@require_POST
@login_required
def resend_verification(request):
    profile = Profile.for_user(request.user)
    sent_at = profile.verification_sent_at
    throttled = sent_at is not None and timezone.now() - sent_at < RESEND_THROTTLE
    if profile.email_verified_at is None and request.user.email:
        if throttled:
            return redirect(f"{reverse('verify_email_sent')}?throttled=1")
        if not send_verification_email(request, request.user):
            return redirect(f"{reverse('verify_email_sent')}?sent=0")
    return redirect("verify_email_sent")


@login_required
def profile(request):
    """Private: only the signed-in user's own data (D13)."""
    PhotoSuggestion.objects.resolve_due()
    suggestions = (
        PhotoSuggestion.objects.filter(user=request.user)
        .select_related("participant__show")
        .order_by("-created_at", "-pk")
    )
    return render(
        request,
        "accounts/profile.html",
        {
            "verified": Profile.for_user(request.user).email_verified_at is not None,
            "score": ScoreEvent.total_for(request.user),
            "suggestions": suggestions,
        },
    )
