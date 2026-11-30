# 0014: Hold suspicious contact messages instead of dropping them

- Status: accepted
- Date: 2026-11-30
- Supersedes parts of [0011](0011-spam-protection-without-third-parties.md)
  (3-second minimum; only clear bot hits are still discarded)
- Complemented by [0015](0015-altcha-proof-of-work.md) (ALTCHA as first layer)
- Amended 2026-11-30 (#74): honeypot hits and floods are stored as
  suspicious instead of discarded; daily digest mail; the association's
  address is shown next to the form

## Context

From 2026-11-21 to 2026-11-30 the contact form received 26 POSTs, all from
bots (#68). 22 were discarded by the timing check, 1 failed CSRF, and 3 got
through and were emailed: English link spam ("earn $50,000,000 per month",
`telegra.ph` links). The bots send `HTTP/1.0` without an `Accept-Language`
header, load no CSS, post in bursts of five, and one of them waits 3–6
seconds before some submissions. The timing token stored whole seconds, so
2.8 s counted as 3 s.

Discarding silently has a cost: a real request that trips a check is lost
without trace, and nobody can see what the checks catch.

## Decision

- **Guiding rule (maintainer, 2026-11-30): no real request may get lost
  unnoticed.** Only what is certainly not a person is discarded.
- **Discarded** (not stored, not emailed, only logged with the reason):
  submissions less than **2 seconds** after the form was loaded (no human is
  that fast), and submissions without a valid ALTCHA solution (ADR 0015; the
  sender sees a hint). Nothing else.
- Every other submission that passes form validation is **stored**. If any
  of the following rules matches, it is marked **«verdächtig»** with the
  reasons and **not emailed**. Only unremarkable messages are emailed. The
  sender always sees the same success message.
- Rules for «verdächtig» (`contact/forms.py`, `contact/spam.py`):
  - submitted **2 to 5 seconds** after the form was loaded (token with
    millisecond precision);
  - a **link** in name or message (`http(s)://`, `www.`, HTML/BBCode/Markdown
    link markup);
  - no `Accept-Language` header (all browsers send one);
  - more than **3 messages per hour** from the same client IP;
  - the **honeypot** field is filled in. It was discarded until the
    amendment; but a browser or password manager could fill it for a real
    person. The field therefore has a neutral name (`extra`, not `website`,
    which autofill recognises), is out of the tab order, `aria-hidden`, and
    carries the ignore attributes of 1Password, LastPass, Bitwarden and
    Dashlane.
- The client IP is taken from `X-Forwarded-For` only if the direct peer is a
  trusted proxy (`TRUSTED_PROXIES`, default: private ranges – the web
  container is only reachable through Caddy on the Compose network). It is
  stored only as a keyed hash (HMAC with `SECRET_KEY`) for counting. If only
  internal addresses are known (IPv6 clients behind Docker's userland proxy,
  #69), the rate limit is skipped rather than lumping all of them together.
- There is no upper limit per client that discards (until the amendment:
  more than 20 per hour were not stored). Since ALTCHA every submission costs
  the sender CPU time, so a flood is expensive; the digest caps its list.
- Editors see suspicious messages in the admin (filter, hint on the start
  page), forward real ones with the action «Per E-Mail weiterleiten» and
  delete spam. Suspicious messages that were never forwarded are deleted
  after `CONTACT_SUSPICIOUS_RETENTION_DAYS` (default 90).
- **Daily digest:** every evening (cron, 20:00) `manage.py
  send_suspicious_digest` mails `CONTACT_RECIPIENTS` the messages held back
  in the last 24 hours: count, date, sender name, first sentence, reasons and
  links into the admin. Links in the spam are made unclickable. No mail on
  days without such messages. So a real request among them is noticed within
  a day even if nobody opens the admin.
- The association's address (`CONTACT_PUBLIC_EMAIL`, default: the address in
  `DEFAULT_FROM_EMAIL`) is shown next to the form and in the ALTCHA hint, so
  nobody depends on the form working.
- Still no third-party services and no extra cookies.

## Consequences

- No mail for the spam seen so far; a false positive is kept and visible.
- Most bot submissions seen so far (22 of 26, all under 1.5 s) are still
  discarded; the rest occupy database rows until editors delete them or the
  retention removes them.
- A real request with a link, or sent from a browser without a language
  setting, waits in the admin; the daily digest points to it by the next
  evening.
- A bot that fills the honeypot but solves ALTCHA and waits 2 s is stored
  and appears in the digest, instead of vanishing.
- If spam keeps getting through (no link, slower bots), the next step is a
  self-hosted proof-of-work challenge such as ALTCHA, in a new ADR.
