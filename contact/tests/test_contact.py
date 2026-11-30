"""Tests for the contact form, spam protection and email forwarding."""

import time
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from contact import spam
from contact.forms import DISCARD_SECONDS, MAX_SECONDS, MIN_SECONDS, make_token
from contact.models import ContactMessage
from contact.tests.helpers import altcha_payload
from contact.views import SUCCESS_MESSAGE
from core.tests.test_admin import make_editor

URL = reverse("pages:contact")


def form_data(**overrides):
    data = {
        "name": "Erika Muster",
        "email": "erika@example.com",
        "message": "Wann ist das nächste Training?",
        "extra": "",
        # Form opened one minute ago.
        "token": make_token(time.time() - 60),
        # Solved by the widget in the browser.
        "altcha": altcha_payload(),
    }
    data.update(overrides)
    return data


@override_settings(
    CONTACT_RECIPIENTS=["vorstand@example.org"],
    DEFAULT_FROM_EMAIL="website@example.org",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ContactFormTests(TestCase):
    # Real browsers send a language; bots in #68 did not.
    headers = {"Accept-Language": "de-CH,de;q=0.9"}

    def post(self, headers=None, **overrides):
        return self.client.post(
            URL,
            form_data(**overrides),
            follow=True,
            headers=self.headers if headers is None else headers,
        )

    def test_page_shows_form_and_page_content(self):
        response = self.client.get(URL)
        self.assertContains(response, "<title>Kontakt – VRoboT</title>", html=True)
        self.assertContains(response, 'name="message"')
        self.assertContains(response, 'name="token"')
        self.assertContains(response, 'class="form-field hp-field"')

    @override_settings(
        CONTACT_MESSAGE_RETENTION_DAYS=365, CONTACT_SUSPICIOUS_RETENTION_DAYS=90
    )
    def test_privacy_note_explains_storage_and_ip_hash(self):
        response = self.client.get(URL)
        self.assertContains(response, "nach 365 Tagen")
        self.assertContains(response, "Prüfwert (Hash) deiner IP-Adresse")
        self.assertContains(response, "nach 90 Tagen")

    def test_valid_message_is_saved_and_emailed(self):
        response = self.post()

        self.assertContains(response, SUCCESS_MESSAGE)
        msg = ContactMessage.objects.get()
        self.assertEqual(msg.email, "erika@example.com")
        self.assertTrue(msg.email_sent)
        self.assertFalse(msg.suspicious)
        self.assertEqual(msg.suspicion_reasons, "")

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["vorstand@example.org"])
        self.assertEqual(email.from_email, "website@example.org")
        self.assertEqual(email.reply_to, ["erika@example.com"])
        self.assertIn("Erika Muster", email.subject)
        self.assertIn("Wann ist das nächste Training?", email.body)

    def test_redirects_after_success(self):
        response = self.client.post(URL, form_data(), headers=self.headers)
        self.assertRedirects(response, URL)

    def test_required_fields_and_invalid_email(self):
        response = self.post(name="", email="kein-email", message="")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Dieses Feld ist zwingend erforderlich.")
        self.assertContains(response, "gültige E-Mail-Adresse")
        self.assertFalse(ContactMessage.objects.exists())

    def test_form_after_error_gets_fresh_token(self):
        old_token = form_data()["token"]
        response = self.post(name="", token=old_token)
        new_token = response.context["form"]["token"].value()
        self.assertNotEqual(new_token, old_token)

    # Spam protection: suspicious messages are stored, flagged and not emailed

    def assert_suspicious(self, response, reason):
        self.assertContains(response, SUCCESS_MESSAGE)
        msg = ContactMessage.objects.get()
        self.assertTrue(msg.suspicious)
        self.assertFalse(msg.email_sent)
        self.assertIn(reason, msg.suspicion_reasons)
        self.assertEqual(len(mail.outbox), 0)
        return msg

    def assert_discarded(self, response):
        self.assertContains(response, SUCCESS_MESSAGE)
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_honeypot_marks_suspicious_instead_of_discarding(self):
        # An autofill could hit the field: keep the message (no real request
        # may get lost), but do not email it.
        response = self.post(extra="Muster AG")
        self.assert_suspicious(response, "Verstecktes Feld")

    def test_old_honeypot_name_is_ignored(self):
        response = self.post(website="https://spam.example")
        msg = ContactMessage.objects.get()
        self.assertFalse(msg.suspicious)
        self.assertContains(response, SUCCESS_MESSAGE)

    def test_honeypot_is_hidden_from_people_and_password_managers(self):
        response = self.client.get(URL)
        field = response.context["form"]["extra"]
        html = str(field)
        self.assertNotContains(response, 'name="website"')
        for attr in [
            'name="extra"',
            'aria-hidden="true"',
            'tabindex="-1"',
            'autocomplete="off"',
            'data-1p-ignore="true"',
            'data-lpignore="true"',
            'data-bwignore="true"',
        ]:
            with self.subTest(attr=attr):
                self.assertIn(attr, html)
        # The wrapper (with the label) is hidden from screen readers too.
        self.assertContains(
            response, '<div class="form-field hp-field" aria-hidden="true">'
        )
        self.assertNotIn("website", field.label.lower())

    @override_settings(CONTACT_PUBLIC_EMAIL="verein@example.org")
    def test_association_address_is_visible(self):
        response = self.client.get(URL)
        self.assertContains(
            response,
            '<a href="mailto:verein@example.org">verein@example.org</a>',
            count=2,  # next to the form and in the <noscript> hint
        )

    def test_under_two_seconds_discards_with_log(self):
        self.assertEqual(DISCARD_SECONDS, 2)
        with self.assertLogs("contact.views", level="INFO") as logs:
            response = self.post(token=make_token(time.time() - 1.5))
        self.assert_discarded(response)
        self.assertIn("zu schnell", logs.output[0])

    def test_two_to_five_seconds_marks_suspicious(self):
        response = self.post(token=make_token(time.time() - 2.5))
        self.assert_suspicious(response, "zu schnell")

    def test_minimum_time_is_five_seconds(self):
        self.assertEqual(MIN_SECONDS, 5)
        self.post(token=make_token(time.time() - 4.5))
        self.assertTrue(ContactMessage.objects.get().suspicious)

    def test_just_over_minimum_time_is_fine(self):
        self.post(token=make_token(time.time() - 5.5))
        self.assertFalse(ContactMessage.objects.get().suspicious)
        self.assertEqual(len(mail.outbox), 1)

    def test_token_keeps_sub_second_precision(self):
        # With whole seconds, 4.1 s could count as 5 s (#68).
        with mock.patch("contact.forms.time.time", return_value=1000.9):
            token = make_token()
        with mock.patch("contact.forms.time.time", return_value=1005.0):
            response = self.post(token=token)
        self.assert_suspicious(response, "zu schnell")

    def test_link_in_message_marks_suspicious(self):
        response = self.post(
            message="Read the news and earn $50,000,000 https://telegra.ph/x"
        )
        self.assert_suspicious(response, "Link")

    def test_link_variants_are_detected(self):
        for text in [
            "siehe www.example.com",
            "HTTP://EXAMPLE.COM",
            '<a href="x">hier</a>',
            "[url=x]hier[/url]",
            "[hier](https://example.com)",
        ]:
            with self.subTest(text=text):
                self.assertTrue(spam.contains_link(text))

    def test_link_in_name_marks_suspicious(self):
        response = self.post(name="https://spam.example")
        self.assert_suspicious(response, "Link")

    def test_plain_text_without_link_is_fine(self):
        for text in [
            "Meine Tochter (10) möchte mitmachen. Wann ist das Training?",
            "Wir sind auf vrobot.ch auf euch gestossen.",
        ]:
            with self.subTest(text=text):
                self.assertFalse(spam.contains_link(text))

    def test_missing_accept_language_marks_suspicious(self):
        response = self.post(headers={})
        self.assert_suspicious(response, "keine Sprache")

    def test_all_reasons_are_recorded(self):
        response = self.post(
            headers={},
            message="https://telegra.ph/x",
            token=make_token(time.time() - 3),
        )
        msg = self.assert_suspicious(response, "Link")
        self.assertIn("zu schnell", msg.suspicion_reasons)
        self.assertIn("keine Sprache", msg.suspicion_reasons)

    def test_suspicious_message_is_logged(self):
        with self.assertLogs("contact.views", level="INFO") as logs:
            self.post(message="https://telegra.ph/x")
        self.assertIn("marked suspicious", logs.output[0])
        self.assertIn("Link", logs.output[0])

    def test_tampered_token_is_rejected(self):
        response = self.post(token="manipuliert")
        self.assertContains(response, "Das Formular ist ungültig.")
        self.assertFalse(ContactMessage.objects.exists())

    def test_missing_token_is_rejected(self):
        data = form_data()
        del data["token"]
        self.client.post(URL, data)
        self.assertFalse(ContactMessage.objects.exists())

    def test_expired_form_is_rejected(self):
        response = self.post(token=make_token(time.time() - MAX_SECONDS - 10))
        self.assertContains(response, "zu lange geöffnet")
        self.assertFalse(ContactMessage.objects.exists())

    # Delivery problems

    def test_email_failure_keeps_message(self):
        with (
            mock.patch(
                "django.core.mail.EmailMessage.send", side_effect=OSError("SMTP down")
            ),
            self.assertLogs("contact.views", level="ERROR"),
        ):
            response = self.post()
        self.assertContains(response, SUCCESS_MESSAGE)
        msg = ContactMessage.objects.get()
        self.assertFalse(msg.email_sent)

    @override_settings(CONTACT_RECIPIENTS=[])
    def test_missing_recipients_keeps_message(self):
        with self.assertLogs("contact.views", level="ERROR"):
            self.post()
        self.assertFalse(ContactMessage.objects.get().email_sent)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(
    CONTACT_RECIPIENTS=["vorstand@example.org"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TRUSTED_PROXIES=["172.16.0.0/12"],
)
class RateLimitTests(TestCase):
    """Per-IP rate limit; the IP comes from Caddy's X-Forwarded-For."""

    def post(self, client_ip="198.51.100.7", remote="172.18.0.3", **overrides):
        return self.client.post(
            URL,
            form_data(**overrides),
            REMOTE_ADDR=remote,
            headers={"Accept-Language": "de", "X-Forwarded-For": client_ip},
        )

    def flags(self):
        return list(
            ContactMessage.objects.order_by("pk").values_list("suspicious", flat=True)
        )

    def test_messages_over_the_limit_are_suspicious(self):
        for _ in range(spam.RATE_LIMIT + 2):
            self.post()
        self.assertEqual(self.flags(), [False] * spam.RATE_LIMIT + [True, True])
        self.assertEqual(len(mail.outbox), spam.RATE_LIMIT)
        self.assertIn(
            "pro Stunde", ContactMessage.objects.order_by("pk").last().suspicion_reasons
        )

    def test_limit_is_per_ip(self):
        for _ in range(spam.RATE_LIMIT):
            self.post(client_ip="198.51.100.7")
        self.post(client_ip="198.51.100.8")
        self.assertEqual(self.flags(), [False] * (spam.RATE_LIMIT + 1))

    def test_old_messages_do_not_count(self):
        for _ in range(spam.RATE_LIMIT):
            self.post()
        ContactMessage.objects.update(
            created_at=timezone.now() - spam.RATE_WINDOW - timedelta(minutes=1)
        )
        self.post()
        self.assertFalse(ContactMessage.objects.order_by("pk").last().suspicious)

    def test_ip_is_stored_only_as_hash(self):
        self.post(client_ip="198.51.100.7")
        msg = ContactMessage.objects.get()
        self.assertEqual(msg.client_hash, spam.client_hash("198.51.100.7"))
        self.assertNotIn("198.51.100.7", msg.client_hash)

    def test_many_messages_are_all_stored(self):
        # No upper limit that discards: a real request must not get lost.
        for _ in range(25):
            self.post()
        self.assertEqual(ContactMessage.objects.count(), 25)
        self.assertEqual(
            ContactMessage.objects.filter(suspicious=True).count(),
            25 - spam.RATE_LIMIT,
        )

    def test_forwarded_header_from_untrusted_peer_is_ignored(self):
        # A client talking to Django directly cannot pick its IP via the header.
        for i in range(spam.RATE_LIMIT + 1):
            self.post(client_ip=f"198.51.100.{i}", remote="203.0.113.9")
        self.assertTrue(ContactMessage.objects.order_by("pk").last().suspicious)

    def test_unknown_client_is_not_rate_limited(self):
        # IPv6 clients arrive from the Docker gateway (#69): no shared limit.
        for _ in range(spam.RATE_LIMIT + 1):
            self.post(client_ip="172.18.0.1")
        self.assertEqual(self.flags(), [False] * (spam.RATE_LIMIT + 1))
        self.assertEqual(ContactMessage.objects.first().client_hash, "")


@override_settings(TRUSTED_PROXIES=["172.16.0.0/12", "fc00::/7"])
class ClientIpTests(TestCase):
    def ip(self, remote, forwarded=None):
        request = RequestFactory().get("/", REMOTE_ADDR=remote)
        if forwarded is not None:
            request.META["HTTP_X_FORWARDED_FOR"] = forwarded
        return spam.client_ip(request)

    def test_direct_client(self):
        self.assertEqual(self.ip("198.51.100.7", "203.0.113.1"), "198.51.100.7")

    def test_behind_trusted_proxy(self):
        self.assertEqual(self.ip("172.18.0.3", "198.51.100.7"), "198.51.100.7")

    def test_rightmost_untrusted_address_wins(self):
        # Anything left of the proxy's own entry can be forged by the client.
        self.assertEqual(
            self.ip("172.18.0.3", "1.2.3.4, 198.51.100.7, 172.18.0.5"),
            "198.51.100.7",
        )

    def test_ipv6_client(self):
        self.assertEqual(self.ip("172.18.0.3", "2001:db8::1"), "2001:db8::1")

    def test_only_internal_addresses(self):
        self.assertIsNone(self.ip("172.18.0.3", "172.18.0.1"))
        self.assertIsNone(self.ip("172.18.0.3"))

    def test_garbage_header(self):
        self.assertIsNone(self.ip("172.18.0.3", "not-an-ip"))


class ContactAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(
            get_user_model().objects.create_superuser("admin", "a@example.com", "pw")
        )
        self.msg = ContactMessage.objects.create(
            name="Max", email="max@example.com", message="Hallo"
        )

    def test_messages_are_read_only(self):
        response = self.client.get(
            reverse("admin:contact_contactmessage_change", args=[self.msg.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Hallo")
        self.assertNotContains(response, 'name="message"')
        self.assertEqual(
            self.client.get(reverse("admin:contact_contactmessage_add")).status_code,
            403,
        )

    def test_suspicious_messages_are_listed_with_reasons(self):
        msg = ContactMessage.objects.create(
            name="Bot",
            email="bot@example.com",
            message="https://telegra.ph/x",
            suspicious=True,
            suspicion_reasons="Enthält einen Link",
        )
        changelist = reverse("admin:contact_contactmessage_changelist")
        response = self.client.get(changelist + "?suspicious__exact=1")
        self.assertContains(response, "bot@example.com")
        self.assertNotContains(response, "max@example.com")
        response = self.client.get(
            reverse("admin:contact_contactmessage_change", args=[msg.pk])
        )
        self.assertContains(response, "Enthält einen Link")


@override_settings(
    CONTACT_RECIPIENTS=["vorstand@example.org"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ForwardActionTests(TestCase):
    """Editors forward a real request that was flagged as suspicious."""

    def setUp(self):
        self.client.force_login(make_editor())
        self.msg = ContactMessage.objects.create(
            name="Erika",
            email="erika@example.com",
            message="Siehe https://example.com",
            suspicious=True,
            suspicion_reasons="Enthält einen Link",
        )

    def forward(self, *pks):
        return self.client.post(
            reverse("admin:contact_contactmessage_changelist"),
            {"action": "forward", "_selected_action": [str(pk) for pk in pks]},
            follow=True,
        )

    def test_editor_can_forward(self):
        response = self.forward(self.msg.pk)
        self.assertContains(response, "1 Anfrage(n) per E-Mail weitergeleitet")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].reply_to, ["erika@example.com"])
        self.msg.refresh_from_db()
        self.assertTrue(self.msg.email_sent)
        # The flag stays as a record of why it was held back.
        self.assertTrue(self.msg.suspicious)

    def test_already_sent_is_not_sent_again(self):
        ContactMessage.objects.filter(pk=self.msg.pk).update(email_sent=True)
        response = self.forward(self.msg.pk)
        self.assertContains(response, "schon weitergeleitet")
        self.assertEqual(len(mail.outbox), 0)

    def test_failure_is_reported(self):
        with (
            mock.patch(
                "django.core.mail.EmailMessage.send", side_effect=OSError("SMTP down")
            ),
            self.assertLogs("contact.views", level="ERROR"),
        ):
            response = self.forward(self.msg.pk)
        self.assertContains(response, "konnten nicht verschickt werden")
        self.msg.refresh_from_db()
        self.assertFalse(self.msg.email_sent)


@override_settings(
    CONTACT_MESSAGE_RETENTION_DAYS=365, CONTACT_SUSPICIOUS_RETENTION_DAYS=90
)
class SuspiciousRetentionTests(TestCase):
    def make(self, name, days, **fields):
        msg = ContactMessage.objects.create(
            name=name, email="x@example.com", message="x", **fields
        )
        ContactMessage.objects.filter(pk=msg.pk).update(
            created_at=timezone.now() - timedelta(days=days)
        )

    def test_unforwarded_suspicious_messages_go_after_90_days(self):
        self.make("alt-verdaechtig", 100, suspicious=True)
        self.make("neu-verdaechtig", 10, suspicious=True)
        self.make("alt-weitergeleitet", 100, suspicious=True, email_sent=True)
        self.make("alt-normal", 100)

        out = StringIO()
        call_command("delete_old_contact_messages", stdout=out)

        self.assertEqual(
            sorted(ContactMessage.objects.values_list("name", flat=True)),
            ["alt-normal", "alt-weitergeleitet", "neu-verdaechtig"],
        )
        self.assertIn("Deleted 1 suspicious", out.getvalue())


class RetentionTests(TestCase):
    def test_deletes_only_old_messages(self):
        old = ContactMessage.objects.create(name="Alt", email="a@x.ch", message="x")
        ContactMessage.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=400)
        )
        ContactMessage.objects.create(name="Neu", email="n@x.ch", message="x")

        out = StringIO()
        call_command("delete_old_contact_messages", "--days", "365", stdout=out)

        self.assertEqual(
            list(ContactMessage.objects.values_list("name", flat=True)), ["Neu"]
        )
        self.assertIn("Deleted 1", out.getvalue())
