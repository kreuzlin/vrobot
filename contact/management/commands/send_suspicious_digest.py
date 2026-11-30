"""Daily digest of contact messages held back as suspicious (ADR 0014).

Suspicious messages are not emailed when they arrive. So that a real request
among them does not go unnoticed, this command mails CONTACT_RECIPIENTS a
list of the messages held back in the last 24 hours: date, sender name, the
first sentence and a link to the admin. Without such messages no mail is sent.

Runs every evening via cron on the server (docs/deployment.md). The window
ends at the current minute, so a daily run at the same time covers every
message exactly once.
"""

import re
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse
from django.utils import timezone

from contact.models import ContactMessage

SUBJECT_PREFIX = "[vrobot.ch] "
# More than this are only counted, so a flood does not produce a huge mail.
MAX_LISTED = 50
SENTENCE_MAX = 200
SENTENCE_RE = re.compile(r"^(.+?[.!?])(?:\s|$)")


def defang(text):
    """Make links in spam unclickable in the mail client."""
    return text.replace("://", "[:]//").replace("www.", "www[.]")


def one_line(text):
    return " ".join((text or "").split())


def first_sentence(text):
    text = one_line(text)
    match = SENTENCE_RE.match(text)
    sentence = match.group(1) if match else text
    if len(sentence) > SENTENCE_MAX:
        sentence = sentence[: SENTENCE_MAX - 1].rstrip() + "…"
    return sentence


def admin_url(path):
    return settings.SITE_URL + path


def build_digest(messages, end):
    """Subject and body (German) for the held-back messages."""
    count = len(messages)
    day = timezone.localtime(end).strftime("%d.%m.%Y")
    noun = "Kontaktanfrage" if count == 1 else "Kontaktanfragen"
    subject = f"{count} verdächtige {noun} zurückgehalten ({day})"
    lines = [
        f"In den 24 Stunden bis {timezone.localtime(end):%d.%m.%Y, %H:%M} Uhr hat "
        f"das Kontaktformular {count} {noun} als verdächtig (wahrscheinlich "
        "Spam) gespeichert und nicht weitergeleitet.",
        "",
        "Bitte kurz durchsehen, ob eine echte Anfrage dabei ist.",
        "",
    ]
    for number, msg in enumerate(messages[:MAX_LISTED], start=1):
        created = timezone.localtime(msg.created_at)
        reasons = "; ".join(msg.suspicion_reasons.splitlines())
        change = reverse("admin:contact_contactmessage_change", args=[msg.pk])
        lines += [
            f"{number}. {created:%d.%m.%Y, %H:%M} – {defang(one_line(msg.name))}",
            f"   «{defang(first_sentence(msg.message))}»",
            f"   Gründe: {reasons}",
            f"   {admin_url(change)}",
            "",
        ]
    if count > MAX_LISTED:
        lines += [f"… und {count - MAX_LISTED} weitere.", ""]
    changelist = reverse("admin:contact_contactmessage_changelist")
    lines += [
        "Alle verdächtigen Anfragen im Admin:",
        admin_url(changelist + "?suspicious__exact=1"),
        "",
        "Eine echte Anfrage im Admin auswählen und mit der Aktion «Per E-Mail "
        "weiterleiten (echte Anfrage)» weiterleiten. Verdächtige Anfragen "
        f"werden nach {settings.CONTACT_SUSPICIOUS_RETENTION_DAYS} Tagen "
        "automatisch gelöscht.",
    ]
    return SUBJECT_PREFIX + subject, "\n".join(lines) + "\n"


class Command(BaseCommand):
    help = (
        "Mail CONTACT_RECIPIENTS a digest of the contact messages held back as "
        "suspicious in the last 24 hours. Sends nothing if there are none. "
        "Intended to run every evening via cron in production."
    )

    def handle(self, *args, **options):
        end = timezone.now().replace(second=0, microsecond=0)
        messages = list(
            ContactMessage.objects.filter(
                suspicious=True,
                email_sent=False,
                created_at__gte=end - timedelta(hours=24),
                created_at__lt=end,
            ).order_by("created_at")
        )
        if not messages:
            self.stdout.write("No suspicious contact messages, no digest sent.")
            return
        recipients = settings.CONTACT_RECIPIENTS
        if not recipients:
            raise CommandError("CONTACT_RECIPIENTS is empty, no digest sent.")
        subject, body = build_digest(messages, end)
        send_mail(subject, body, None, recipients)
        self.stdout.write(
            f"Digest of {len(messages)} suspicious message(s) sent to "
            f"{len(recipients)} recipient(s)."
        )
