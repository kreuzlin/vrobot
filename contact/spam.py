"""Rules that mark contact messages as suspicious (ADR 0014).

Suspicious messages are stored and shown in the admin, but not emailed. The
rules come from the spam that reached the site in November 2026 (#68):
link spam from bots that send without an `Accept-Language` header, wait only a
few seconds and post in bursts of five.

Form-level rules (honeypot, minimum time, links) live in `forms.py`; this
module adds the rules that need the request.
"""

import hashlib
import hmac
import ipaddress
import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

# Links in the text: URLs with a scheme, "www." addresses and link markup
# (HTML, BBCode, Markdown).
LINK_RE = re.compile(
    r"https?://|\bwww\.|<a\s|\[url|\]\(\s*https?:",
    re.IGNORECASE,
)

# Messages per client IP within RATE_WINDOW. More than RATE_LIMIT are
# suspicious. There is no upper limit that discards: every message must pass
# ALTCHA first, which makes a flood expensive (ADR 0015).
RATE_LIMIT = 3
RATE_WINDOW = timedelta(hours=1)


def contains_link(text):
    return bool(LINK_RE.search(text or ""))


def _networks():
    return [ipaddress.ip_network(net, strict=False) for net in settings.TRUSTED_PROXIES]


def _is_trusted(ip, networks):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in net for net in networks)


def client_ip(request):
    """The client's IP address, or None if it cannot be determined.

    `X-Forwarded-For` is only trusted when the direct peer (`REMOTE_ADDR`) is
    a trusted proxy (Caddy on the internal Docker network). The header is
    read from the right; addresses of trusted proxies are skipped. If only
    internal addresses remain – e.g. IPv6 clients that Docker's userland
    proxy forwards from the bridge gateway (#69) – the client is unknown.
    """
    networks = _networks()
    remote = request.META.get("REMOTE_ADDR", "")
    if not _is_trusted(remote, networks):
        return remote or None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    for candidate in reversed([part.strip() for part in forwarded.split(",")]):
        if candidate and not _is_trusted(candidate, networks):
            try:
                return str(ipaddress.ip_address(candidate))
            except ValueError:
                return None
    return None


def client_hash(ip):
    """A keyed hash of the IP: enough to count messages, without storing it."""
    if not ip:
        return ""
    return hmac.new(
        settings.SECRET_KEY.encode(), ip.encode(), hashlib.sha256
    ).hexdigest()[:32]


def recent_count(ip_hash):
    """Messages stored for this client within RATE_WINDOW."""
    from .models import ContactMessage

    if not ip_hash:
        return 0
    since = timezone.now() - RATE_WINDOW
    return ContactMessage.objects.filter(
        client_hash=ip_hash, created_at__gte=since
    ).count()


def request_reasons(request, previous_count):
    """Reasons from the request itself (headers, rate)."""
    reasons = []
    if not request.META.get("HTTP_ACCEPT_LANGUAGE", "").strip():
        reasons.append("Browser sendet keine Sprache (typisch für Bots)")
    if previous_count >= RATE_LIMIT:
        reasons.append(
            f"Mehr als {RATE_LIMIT} Nachrichten pro Stunde vom selben Anschluss"
        )
    return reasons
