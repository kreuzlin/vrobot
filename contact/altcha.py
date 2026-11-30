"""Self-hosted ALTCHA proof-of-work for the contact form (ADR 0015).

The server creates and verifies challenges itself; no ALTCHA service, no
third-party requests, no cookies. Protocol: ALTCHA "v1" challenges, which
the vendored widget (`core/static/core/vendor/altcha/`) still supports:

- challenge: `SHA-256(salt + str(number))` as hex, with a random secret
  `number` in `0..MAX_NUMBER`; the browser finds `number` by trying them all.
- signature: `HMAC-SHA-256(key, challenge)`, so the server needs no state to
  recognise its own challenges.
- expiry: the salt carries `?expires=<unix time>`; the widget reads it too.
- single use: a verified signature is recorded in `ALTCHA_USED_DIR` with an
  exclusive file create, which is atomic across Gunicorn workers.
"""

import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qs

from django.conf import settings

logger = logging.getLogger(__name__)

ALGORITHM = "SHA-256"
# Work for the browser: on average MAX_NUMBER / 2 SHA-256 hashes. 50,000 takes
# well under a second even on older smartphones (the widget runs several
# workers); see ADR 0015.
MAX_NUMBER = 50_000
# Lifetime of a challenge. The widget fetches it when "Senden" is clicked, so
# a few minutes are plenty.
EXPIRES_SECONDS = 5 * 60


def hmac_key():
    """`ALTCHA_HMAC_KEY` from the environment.

    Falls back to a key derived from SECRET_KEY so the form keeps working if
    the variable is missing (a system check warns about it).
    """
    if settings.ALTCHA_HMAC_KEY:
        return settings.ALTCHA_HMAC_KEY.encode()
    return hmac.new(
        settings.SECRET_KEY.encode(), b"contact.altcha", hashlib.sha256
    ).digest()


def _sign(challenge):
    return hmac.new(hmac_key(), challenge.encode(), hashlib.sha256).hexdigest()


def _hash(salt, number):
    return hashlib.sha256(f"{salt}{number}".encode()).hexdigest()


def create_challenge(now=None, number=None):
    """A new challenge as a JSON-serialisable dict for the widget."""
    now = time.time() if now is None else now
    expires = int(now) + EXPIRES_SECONDS
    salt = f"{secrets.token_hex(12)}?expires={expires}"
    if number is None:
        number = secrets.randbelow(MAX_NUMBER + 1)
    challenge = _hash(salt, number)
    return {
        "algorithm": ALGORITHM,
        "challenge": challenge,
        "maxnumber": MAX_NUMBER,
        "salt": salt,
        "signature": _sign(challenge),
    }


def _expires(salt):
    _, _, query = salt.partition("?")
    try:
        return int(parse_qs(query)["expires"][0])
    except KeyError, IndexError, ValueError:
        return None


def _mark_used(signature, expires):
    """Record the signature; False if it was used before."""
    directory = Path(settings.ALTCHA_USED_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    _clean_up(directory)
    path = directory / hashlib.sha256(signature.encode()).hexdigest()
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        f.write(str(expires))
    return True


def _clean_up(directory):
    """Forget signatures of expired challenges (they fail the expiry check)."""
    cutoff = time.time() - EXPIRES_SECONDS - 60
    for entry in directory.iterdir():
        try:
            if entry.stat().st_mtime < cutoff:
                entry.unlink()
        except FileNotFoundError:
            pass


def verify(payload, now=None):
    """Check a widget payload (base64 JSON). Returns None if valid, else a
    short English reason for the log. A valid payload is used up."""
    now = time.time() if now is None else now
    if not payload:
        return "no ALTCHA payload"
    try:
        data = json.loads(base64.b64decode(payload, validate=True))
        algorithm = data["algorithm"]
        challenge = data["challenge"]
        number = int(data["number"])
        salt = data["salt"]
        signature = data["signature"]
    except binascii.Error, ValueError, TypeError, KeyError:
        return "malformed ALTCHA payload"
    if not all(isinstance(v, str) for v in (algorithm, challenge, salt, signature)):
        return "malformed ALTCHA payload"
    if algorithm != ALGORITHM:
        return "wrong ALTCHA algorithm"
    if not hmac.compare_digest(signature, _sign(challenge)):
        return "bad ALTCHA signature"
    expires = _expires(salt)
    if expires is None or expires < now:
        return "expired ALTCHA challenge"
    if not 0 <= number <= MAX_NUMBER or not hmac.compare_digest(
        _hash(salt, number), challenge
    ):
        return "wrong ALTCHA solution"
    if not _mark_used(signature, expires):
        return "ALTCHA challenge used twice"
    return None
