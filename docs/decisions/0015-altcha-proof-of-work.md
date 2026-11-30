# 0015: Self-hosted ALTCHA proof-of-work for the contact form

- Status: accepted
- Date: 2026-11-30
- Complements [0014](0014-hold-suspicious-contact-messages.md); follows the
  principles of [0011](0011-spam-protection-without-third-parties.md)

## Context

The rules of ADR 0014 stop the spam seen so far (#68), but they react to how
today's bots behave (links, missing `Accept-Language`, speed). A bot that
waits a few seconds and sends a browser-like header gets its message stored,
and editors have to clean up. The maintainer asked for ALTCHA as an
additional first layer (#72): a proof-of-work check that costs a real
browser well under a second and a bot farm real CPU time per submission,
without cookies, without third-party services and without paid components
(no ALTCHA Sentinel).

## Decision

- **Widget:** the `altcha` npm package (3.6.0, MIT), file
  `dist/main/altcha.min.js` vendored unchanged under
  `core/static/core/vendor/altcha/` (integrity checked against the npm
  registry, see the README there). No CDN. German texts in the informal
  «du» of the site (`core/static/core/js/altcha-setup.js`), colours from
  `site.css`, ALTCHA logo and footer link hidden. `auto="onsubmit"`: the
  check runs when «Senden» is pressed, with a fresh challenge, so a form that
  is open for a long time does not expire. The checkbox stays usable with the
  keyboard (Tab, Space) and has a German label that also announces the state.
- **Server:** Django creates and verifies the challenges itself
  (`contact/altcha.py`), using the ALTCHA "v1" challenge format that the
  widget supports: `challenge = SHA-256(salt + number)`, signature
  `HMAC-SHA-256(ALTCHA_HMAC_KEY, challenge)`, expiry in the salt. No Python
  dependency; the protocol is about 100 lines.
  - Key: `ALTCHA_HMAC_KEY` from `.env`. If it is missing, a key derived from
    `SECRET_KEY` is used and the system check `contact.W001` warns, so a
    deploy never breaks the form.
  - Difficulty: secret number in `0..50,000`, i.e. about 25,000 SHA-256
    hashes on average. Measured: 25,000 hashes take 70 ms on one core of an
    Apple-silicon laptop; an older smartphone is roughly 10–15 times slower
    per core and the widget spreads the work over several workers, so the
    typical time stays well under a second, about one second in the worst
    case. Plus a minimum display time of 300 ms.
  - Expiry: 5 minutes. Single use: a verified signature is recorded as a file
    in `ALTCHA_USED_DIR` (default `/tmp/vrobot-altcha-used` inside the web
    container) with `O_CREAT | O_EXCL`, which is atomic across the Gunicorn
    workers; entries are removed once their challenge has expired. No
    database table, no migration. A container restart forgets the records,
    which at most allows replaying a challenge younger than 5 minutes once.
- **Without a valid solution** (missing, malformed, wrong, forged, expired or
  reused) the submission is discarded: nothing is stored or emailed, the
  reason is logged, and the form is shown again with the hint that it needs
  JavaScript (plus a `<noscript>` note). This is the one case where the
  sender gets feedback, because a real person without JavaScript must learn
  why nothing happened. Both hints name the association's address
  (`CONTACT_PUBLIC_EMAIL`), which is also shown next to the form, so a person
  whose browser cannot solve the challenge can still reach us (amended
  2026-11-30, #74).
- **ADR 0014 stays active as the second layer:** < 2 s is discarded; links,
  2–5 s, missing `Accept-Language`, the rate limit and a filled-in honeypot
  mark a message as suspicious (held back, listed in the daily digest).
- The privacy note below the form says that the browser solves a small
  computation and that no cookies are set and nothing goes to third parties.

## Consequences

- The form needs JavaScript and a browser with Web Crypto (all current
  browsers; not Internet Explorer). People without JavaScript cannot use it
  and are told so.
- Bots that do not run JavaScript cannot submit at all; bots that do pay CPU
  time per message, and the rules of ADR 0014 still apply to them.
- Updating the widget is a manual step (see the vendor README). The widget
  must keep supporting the v1 challenge format, or `contact/altcha.py` has to
  move to the newer format.
- `ALTCHA_HMAC_KEY` must be set in the server `.env` by the maintainer.
