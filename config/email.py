"""Email settings derived from plain values (kept pure so it can be tested)."""

CONSOLE_BACKEND = "django.core.mail.backends.console.EmailBackend"
SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"


def email_settings(host, port, user, password, from_email, timeout=10):
    cfg = {"DEFAULT_FROM_EMAIL": from_email, "SERVER_EMAIL": from_email}
    if not host:
        # No SMTP host: messages are only printed to the console/log, never sent.
        cfg["EMAIL_BACKEND"] = CONSOLE_BACKEND
        return cfg
    # Port 465 is implicit TLS (SSL); 587 and others use STARTTLS. A wrong pairing
    # hangs until the timeout.
    cfg.update(
        EMAIL_BACKEND=SMTP_BACKEND,
        EMAIL_HOST=host,
        EMAIL_PORT=port,
        EMAIL_HOST_USER=user,
        EMAIL_HOST_PASSWORD=password,
        EMAIL_USE_SSL=port == 465,
        EMAIL_USE_TLS=port != 465,
        EMAIL_TIMEOUT=timeout,
    )
    return cfg
