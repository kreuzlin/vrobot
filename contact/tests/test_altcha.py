"""Tests for the self-hosted ALTCHA proof-of-work (ADR 0015)."""

import base64
import hashlib
import json
import tempfile
import time

from django.core import mail
from django.core.checks import run_checks
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from contact import altcha
from contact.forms import altcha_error, make_token
from contact.models import ContactMessage
from contact.tests.helpers import altcha_payload

URL = reverse("pages:contact")
CHALLENGE_URL = reverse("pages:contact_altcha")


class UsedDirMixin:
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        override = override_settings(ALTCHA_USED_DIR=tmp.name)
        override.enable()
        self.addCleanup(override.disable)


class VerifyTests(UsedDirMixin, SimpleTestCase):
    def test_valid_payload(self):
        self.assertIsNone(altcha.verify(altcha_payload()))

    def test_browser_can_solve_a_real_challenge(self):
        # What the widget does: try numbers until the hash matches.
        challenge = altcha.create_challenge()
        number = next(
            n
            for n in range(altcha.MAX_NUMBER + 1)
            if hashlib.sha256(f"{challenge['salt']}{n}".encode()).hexdigest()
            == challenge["challenge"]
        )
        payload = base64.b64encode(
            json.dumps({**challenge, "number": number}).encode()
        ).decode()
        self.assertIsNone(altcha.verify(payload))

    def test_challenge_is_signed_and_expires(self):
        challenge = altcha.create_challenge(now=1000)
        self.assertEqual(challenge["algorithm"], "SHA-256")
        self.assertEqual(challenge["maxnumber"], altcha.MAX_NUMBER)
        self.assertTrue(
            challenge["salt"].endswith(f"?expires={1000 + altcha.EXPIRES_SECONDS}")
        )
        self.assertEqual(len(challenge["signature"]), 64)

    def test_difficulty_is_small_enough_for_old_phones(self):
        # ≈ 25,000 hashes on average; see ADR 0015.
        self.assertLessEqual(altcha.MAX_NUMBER, 50_000)

    def test_missing_payload(self):
        self.assertEqual(altcha.verify(""), "no ALTCHA payload")
        self.assertEqual(altcha.verify(None), "no ALTCHA payload")

    def test_malformed_payloads(self):
        for payload in [
            "kein-base64!",
            base64.b64encode(b"not json").decode(),
            base64.b64encode(b"[1, 2]").decode(),
            base64.b64encode(json.dumps({"algorithm": "SHA-256"}).encode()).decode(),
            # The widget's test mode must not pass.
            base64.b64encode(
                json.dumps({"challenge": None, "solution": None, "test": True}).encode()
            ).decode(),
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(altcha.verify(payload), "malformed ALTCHA payload")

    def test_wrong_solution(self):
        self.assertEqual(
            altcha.verify(altcha_payload(number=43)), "wrong ALTCHA solution"
        )

    def test_number_out_of_range(self):
        self.assertEqual(
            altcha.verify(altcha_payload(number=-1)), "wrong ALTCHA solution"
        )

    def test_wrong_algorithm(self):
        self.assertEqual(
            altcha.verify(altcha_payload(algorithm="SHA-1")), "wrong ALTCHA algorithm"
        )

    def test_forged_signature(self):
        self.assertEqual(
            altcha.verify(altcha_payload(signature="0" * 64)), "bad ALTCHA signature"
        )

    def test_challenge_from_another_key_is_rejected(self):
        with override_settings(ALTCHA_HMAC_KEY="anderer-schluessel"):
            payload = altcha_payload()
        with override_settings(ALTCHA_HMAC_KEY="unser-schluessel"):
            self.assertEqual(altcha.verify(payload), "bad ALTCHA signature")

    def test_key_from_environment_is_used(self):
        with override_settings(ALTCHA_HMAC_KEY="unser-schluessel"):
            self.assertIsNone(altcha.verify(altcha_payload()))

    def test_expired_challenge(self):
        payload = altcha_payload(now=time.time() - altcha.EXPIRES_SECONDS - 1)
        self.assertEqual(altcha.verify(payload), "expired ALTCHA challenge")

    def test_challenge_is_still_valid_shortly_before_expiry(self):
        payload = altcha_payload(now=time.time() - altcha.EXPIRES_SECONDS + 30)
        self.assertIsNone(altcha.verify(payload))

    def test_salt_without_expiry_is_rejected(self):
        # Even with a valid signature: the expiry is part of the salt.
        salt = "abc"
        challenge = hashlib.sha256(f"{salt}7".encode()).hexdigest()
        payload = base64.b64encode(
            json.dumps(
                {
                    "algorithm": "SHA-256",
                    "challenge": challenge,
                    "number": 7,
                    "salt": salt,
                    "signature": altcha._sign(challenge),
                }
            ).encode()
        ).decode()
        self.assertEqual(altcha.verify(payload), "expired ALTCHA challenge")

    def test_payload_can_be_used_only_once(self):
        payload = altcha_payload()
        self.assertIsNone(altcha.verify(payload))
        self.assertEqual(altcha.verify(payload), "ALTCHA challenge used twice")


class SystemCheckTests(SimpleTestCase):
    def warnings(self):
        return [m.id for m in run_checks() if m.id == "contact.W001"]

    @override_settings(ALTCHA_HMAC_KEY="", DEBUG=False)
    def test_warns_without_key(self):
        self.assertEqual(self.warnings(), ["contact.W001"])

    @override_settings(ALTCHA_HMAC_KEY="change-me", DEBUG=False)
    def test_warns_with_placeholder(self):
        self.assertEqual(self.warnings(), ["contact.W001"])

    @override_settings(ALTCHA_HMAC_KEY="ein-langer-zufaelliger-schluessel")
    def test_silent_with_key(self):
        self.assertEqual(self.warnings(), [])


@override_settings(
    CONTACT_RECIPIENTS=["vorstand@example.org"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class FormTests(UsedDirMixin, TestCase):
    headers = {"Accept-Language": "de-CH"}

    def data(self, **overrides):
        data = {
            "name": "Erika Muster",
            "email": "erika@example.com",
            "message": "Wann ist das nächste Training?",
            "extra": "",
            "token": make_token(time.time() - 60),
            "altcha": altcha_payload(),
        }
        data.update(overrides)
        return data

    def test_challenge_endpoint(self):
        response = self.client.get(CHALLENGE_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("no-cache", response["Cache-Control"])
        self.assertFalse(response.cookies)
        challenge = response.json()
        self.assertEqual(
            set(challenge),
            {"algorithm", "challenge", "maxnumber", "salt", "signature"},
        )

    def test_challenge_endpoint_is_get_only(self):
        self.assertEqual(self.client.post(CHALLENGE_URL).status_code, 405)

    def test_page_contains_widget_without_external_resources(self):
        response = self.client.get(URL)
        self.assertContains(response, "<altcha-widget")
        self.assertContains(response, f'challenge="{CHALLENGE_URL}"')
        self.assertContains(response, 'auto="onsubmit"')
        self.assertContains(response, 'language="de"')
        self.assertContains(response, "core/vendor/altcha/altcha.min.js")
        self.assertContains(response, "core/js/altcha-setup.js")
        self.assertContains(response, "<noscript>")
        self.assertNotContains(response, "cdn")
        self.assertNotContains(response, "altcha.org")

    def test_valid_solution_is_sent(self):
        self.client.post(URL, self.data(), headers=self.headers)
        self.assertTrue(ContactMessage.objects.get().email_sent)
        self.assertEqual(len(mail.outbox), 1)

    def test_without_solution_is_discarded_with_hint(self):
        for payload in ["", "kaputt", altcha_payload(number=43)]:
            with self.subTest(payload=payload):
                with self.assertLogs("contact.views", level="INFO") as logs:
                    response = self.client.post(
                        URL, self.data(altcha=payload), headers=self.headers
                    )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Das Formular braucht JavaScript")
                self.assertIn("discarded", logs.output[0])
                self.assertIn("ALTCHA", logs.output[0])
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CONTACT_PUBLIC_EMAIL="verein@example.org")
    def test_hint_is_the_form_error_message_with_the_address(self):
        response = self.client.post(URL, self.data(altcha=""), headers=self.headers)
        errors = response.context["form"].non_field_errors()
        self.assertIn(altcha_error(), errors)
        self.assertIn("verein@example.org", altcha_error())
        self.assertContains(response, "schreib uns direkt an verein@example.org")

    def test_replayed_solution_is_discarded(self):
        payload = altcha_payload()
        self.client.post(URL, self.data(altcha=payload), headers=self.headers)
        response = self.client.post(
            URL, self.data(altcha=payload), headers=self.headers
        )
        self.assertContains(response, "Das Formular braucht JavaScript")
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_second_layer_still_applies(self):
        # A solved challenge does not make a link-spam message unremarkable.
        self.client.post(
            URL, self.data(message="https://telegra.ph/x"), headers=self.headers
        )
        msg = ContactMessage.objects.get()
        self.assertTrue(msg.suspicious)
        self.assertEqual(len(mail.outbox), 0)
