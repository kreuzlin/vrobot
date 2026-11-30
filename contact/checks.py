from django.conf import settings
from django.core.checks import Warning, register


@register()
def altcha_key_check(app_configs, **kwargs):
    """Warn when the ALTCHA signing key is missing or the placeholder."""
    if settings.ALTCHA_HMAC_KEY in ("", "change-me") and not settings.DEBUG:
        return [
            Warning(
                "ALTCHA_HMAC_KEY is not set; contact form challenges are signed "
                "with a key derived from SECRET_KEY.",
                hint="Set ALTCHA_HMAC_KEY in .env (see .env.example).",
                id="contact.W001",
            )
        ]
    return []
