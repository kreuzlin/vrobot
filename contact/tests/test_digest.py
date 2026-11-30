"""Tests for the daily digest of suspicious contact messages."""

from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from contact.management.commands.send_suspicious_digest import (
    MAX_LISTED,
    first_sentence,
)
from contact.models import ContactMessage


@override_settings(
    CONTACT_RECIPIENTS=["vorstand@example.org"],
    DEFAULT_FROM_EMAIL="website@example.org",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://vrobot.example",
    CONTACT_SUSPICIOUS_RETENTION_DAYS=90,
)
class DigestTests(TestCase):
    def make(self, name="Spam Bot", hours_ago=2, **fields):
        fields.setdefault("suspicious", True)
        fields.setdefault("suspicion_reasons", "Enthält einen Link")
        msg = ContactMessage.objects.create(
            name=name,
            email="x@example.com",
            message=fields.pop(
                "message", "Earn money now at https://spam.example. Second."
            ),
            **fields,
        )
        ContactMessage.objects.filter(pk=msg.pk).update(
            created_at=timezone.now() - timedelta(hours=hours_ago)
        )
        msg.refresh_from_db()
        return msg

    def run_digest(self):
        out = StringIO()
        call_command("send_suspicious_digest", stdout=out)
        return out.getvalue()

    def test_no_mail_without_suspicious_messages(self):
        self.make(name="Echte Anfrage", suspicious=False, suspicion_reasons="")
        output = self.run_digest()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("no digest sent", output)

    def test_digest_lists_held_back_messages(self):
        first = self.make(name="Erster Bot", hours_ago=5)
        second = self.make(
            name="Zweiter",
            hours_ago=1,
            message="Hallo! Ich möchte mitmachen.\nGruss",
            suspicion_reasons="Verstecktes Feld ausgefüllt (Bot-Falle)",
        )
        output = self.run_digest()

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["vorstand@example.org"])
        self.assertEqual(email.from_email, "website@example.org")
        day = timezone.localtime().strftime("%d.%m.%Y")
        self.assertEqual(
            email.subject,
            f"[vrobot.ch] 2 verdächtige Kontaktanfragen zurückgehalten ({day})",
        )
        body = email.body
        # Oldest first, with date, name and first sentence.
        self.assertLess(body.index("Erster Bot"), body.index("Zweiter"))
        created = timezone.localtime(second.created_at)
        self.assertIn(f"{created:%d.%m.%Y, %H:%M} – Zweiter", body)
        self.assertIn("«Hallo!»", body)
        self.assertNotIn("mitmachen", body)
        self.assertIn("Verstecktes Feld", body)
        # Links into the admin: each message and the filtered list.
        self.assertIn(
            f"https://vrobot.example/admin/contact/contactmessage/{first.pk}/change/",
            body,
        )
        self.assertIn(
            "https://vrobot.example/admin/contact/contactmessage/?suspicious__exact=1",
            body,
        )
        self.assertIn("Per E-Mail weiterleiten", body)
        self.assertIn("nach 90 Tagen", body)
        self.assertIn("2 suspicious message(s)", output)

    def test_spam_links_are_not_clickable(self):
        self.make(message="Visit https://spam.example now. Or www.spam.example.")
        self.run_digest()
        body = mail.outbox[0].body
        self.assertIn("https[:]//spam.example", body)
        self.assertNotIn("https://spam.example", body)

    def test_singular_subject(self):
        self.make()
        self.run_digest()
        self.assertIn(
            " 1 verdächtige Kontaktanfrage zurückgehalten", mail.outbox[0].subject
        )

    def test_only_last_24_hours_and_not_forwarded(self):
        self.make(name="Gestern", hours_ago=25)
        self.make(name="Weitergeleitet", email_sent=True)
        self.make(name="Normal", suspicious=False, suspicion_reasons="")
        self.make(name="Heute")
        self.run_digest()
        body = mail.outbox[0].body
        self.assertIn("Heute", body)
        for name in ["Gestern", "Weitergeleitet", "Normal"]:
            with self.subTest(name=name):
                self.assertNotIn(name, body)
        self.assertIn(" 1 verdächtige", mail.outbox[0].subject)

    def test_consecutive_daily_runs_cover_each_message_once(self):
        # The window ends at the current minute and is exactly 24 h long.
        self.make(name="Kurz vor dem Lauf", hours_ago=0.02)  # ~1 min ago
        self.make(name="Vor fast einem Tag", hours_ago=23.95)
        self.run_digest()
        body = mail.outbox[0].body
        self.assertIn("Kurz vor dem Lauf", body)
        self.assertIn("Vor fast einem Tag", body)

    def test_long_list_is_capped(self):
        for i in range(MAX_LISTED + 3):
            self.make(name=f"Bot {i}")
        self.run_digest()
        body = mail.outbox[0].body
        self.assertIn(f"{MAX_LISTED + 3} verdächtige", mail.outbox[0].subject)
        self.assertIn("… und 3 weitere.", body)

    @override_settings(CONTACT_RECIPIENTS=[])
    def test_missing_recipients_is_an_error(self):
        self.make()
        with self.assertRaises(CommandError):
            self.run_digest()


class FirstSentenceTests(TestCase):
    def test_cases(self):
        for text, expected in [
            ("Hallo. Wie geht's?", "Hallo."),
            ("Wann ist Training?\nDanke", "Wann ist Training?"),
            ("Ohne Punkt am Ende", "Ohne Punkt am Ende"),
            ("  Mit\n\nLeerraum  ", "Mit Leerraum"),
            ("Version 1.5 ist gut", "Version 1.5 ist gut"),
            ("", ""),
        ]:
            with self.subTest(text=text):
                self.assertEqual(first_sentence(text), expected)

    def test_long_sentence_is_shortened(self):
        result = first_sentence("x" * 500)
        self.assertEqual(len(result), 200)
        self.assertTrue(result.endswith("…"))
