from django.contrib.auth.views import LoginView
from django.urls import include, path

from .forms import EmailAuthenticationForm
from .views import SignUpView, resend_verification, verify_email, verify_email_sent

urlpatterns = [
    path("signup/", SignUpView.as_view(), name="signup"),
    path(
        "login/",
        LoginView.as_view(authentication_form=EmailAuthenticationForm),
        name="login",
    ),
    path("verify/sent/", verify_email_sent, name="verify_email_sent"),
    path("verify/resend/", resend_verification, name="verify_email_resend"),
    path("verify/<uidb64>/<token>/", verify_email, name="verify_email"),
    path("", include("django.contrib.auth.urls")),
]
