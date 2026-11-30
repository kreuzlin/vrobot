"""Contact form with spam protection.

Spam protection without third-party services or cookies (ADR 0011, 0014):

Guiding rule: no real request may get lost unnoticed. Only what is certainly
not a person is discarded; everything else that looks like spam is stored as
suspicious, listed in the admin and in the daily digest mail.

- Honeypot: a field hidden from humans via CSS and from screen readers and
  password managers. Filled in: suspicious.
- Timing: the form carries a signed timestamp. Submissions faster than
  `DISCARD_SECONDS` are discarded, faster than `MIN_SECONDS` suspicious; a
  tampered or very old timestamp is rejected with a message asking to submit
  again.
- Links in the name or message are suspicious.
- ALTCHA (ADR 0015): without a valid proof-of-work solution the submission
  is rejected with a hint that the form needs JavaScript and the association's
  email address; nothing is stored.

The form only collects reasons: `discard_reasons` for clear bot hits (not
stored, only logged) and `suspicion_reasons` (stored, not emailed). The view
adds the request-based rules (`spam.py`). The sender always sees the normal
success message, so bots get no feedback to adapt to.
"""

import time

from django import forms
from django.conf import settings
from django.core import signing

from . import altcha
from .spam import contains_link

# Faster than this is certainly a bot: discarded (ADR 0014).
DISCARD_SECONDS = 2
# Faster than this is suspicious: stored, not emailed.
MIN_SECONDS = 5
MAX_SECONDS = 24 * 60 * 60
SIGNING_SALT = "contact.form.timestamp"

# Name of the honeypot field: neutral, so browsers and password managers do
# not recognise it as a known field (unlike "website") and fill it in.
HONEYPOT_FIELD = "extra"


def altcha_error():
    return (
        "Die automatische Spam-Prüfung fehlt oder ist abgelaufen. Das Formular "
        "braucht JavaScript: Bitte aktiviere JavaScript in deinem Browser und "
        "sende die Nachricht erneut. Oder schreib uns direkt an "
        f"{settings.CONTACT_PUBLIC_EMAIL}."
    )


def make_token(now=None):
    # Milliseconds: whole seconds would let a submission after 4.1 s pass as
    # 5 s (#68).
    return signing.dumps(
        round(now if now is not None else time.time(), 3), salt=SIGNING_SALT
    )


class ContactForm(forms.Form):
    name = forms.CharField(label="Name", max_length=100)
    email = forms.EmailField(label="E-Mail")
    message = forms.CharField(
        label="Nachricht", max_length=5000, widget=forms.Textarea(attrs={"rows": 8})
    )
    # Honeypot: must stay empty. Hidden via CSS, not type=hidden, so naive bots
    # fill it. Out of the tab order, hidden from screen readers, and marked so
    # password managers (1Password, LastPass, Bitwarden, Dashlane) skip it.
    extra = forms.CharField(
        label="Bitte dieses Feld leer lassen",
        required=False,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "off",
                "tabindex": "-1",
                "aria-hidden": "true",
                "data-1p-ignore": "true",
                "data-lpignore": "true",
                "data-bwignore": "true",
                "data-form-type": "other",
            }
        ),
    )
    token = forms.CharField(widget=forms.HiddenInput)
    # Filled in by the ALTCHA widget (its own hidden input, not rendered here).
    altcha = forms.CharField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial["token"] = make_token()
        self.altcha_failure = None
        self.discard_reasons = []
        self.suspicion_reasons = []

    def clean_token(self):
        try:
            started = signing.loads(self.cleaned_data["token"], salt=SIGNING_SALT)
        except signing.BadSignature:
            raise forms.ValidationError(
                "Das Formular ist ungültig. Bitte lade die Seite neu und sende "
                "die Nachricht erneut."
            ) from None
        age = time.time() - started
        if age > MAX_SECONDS:
            raise forms.ValidationError(
                "Das Formular war zu lange geöffnet. Bitte sende die Nachricht erneut."
            )
        reason = f"In {max(age, 0):.1f} Sekunden abgeschickt (zu schnell für Menschen)"
        if age < DISCARD_SECONDS:
            self.discard_reasons.append(reason)
        elif age < MIN_SECONDS:
            self.suspicion_reasons.append(reason)
        return self.cleaned_data["token"]

    def clean_extra(self):
        if self.cleaned_data[HONEYPOT_FIELD]:
            # Suspicious, not discarded: an autofill could still hit it.
            self.suspicion_reasons.append("Verstecktes Feld ausgefüllt (Bot-Falle)")
        return ""

    def clean(self):
        cleaned = super().clean()
        self.altcha_failure = altcha.verify(cleaned.get("altcha"))
        if self.altcha_failure:
            self.add_error(None, altcha_error())
        if contains_link(cleaned.get("name")) or contains_link(cleaned.get("message")):
            self.suspicion_reasons.append("Enthält einen Link")
        # A fresh token for re-rendering the form after errors.
        self.data = self.data.copy()
        self.data["token"] = make_token()
        return cleaned
