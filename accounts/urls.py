from django.contrib.auth.views import LoginView, PasswordResetView
from django.urls import include, path

from .forms import EmailAuthenticationForm, SingleAccountPasswordResetForm
from .views import SignUpView, profile, resend_verification, verify_email, verify_email_sent

urlpatterns = [
    path("signup/", SignUpView.as_view(), name="signup"),
    path(
        "login/",
        LoginView.as_view(authentication_form=EmailAuthenticationForm),
        name="login",
    ),
    path(
        "password_reset/",
        PasswordResetView.as_view(form_class=SingleAccountPasswordResetForm),
        name="password_reset",
    ),
    path("verify/sent/", verify_email_sent, name="verify_email_sent"),
    path("verify/resend/", resend_verification, name="verify_email_resend"),
    path("verify/<uidb64>/<token>/", verify_email, name="verify_email"),
    path("profile/", profile, name="profile"),
    path("", include("django.contrib.auth.urls")),
]
