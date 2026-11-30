# 0014: Hold suspicious contact messages instead of dropping them

- Status: accepted
- Date: 2026-11-30
- Supersedes parts of [0011](0011-spam-protection-without-third-parties.md)
  (3-second minimum; only clear bot hits are still discarded)
- Complemented by [0015](0015-altcha-proof-of-work.md) (ALTCHA as first layer)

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

- **Clear bot hits are discarded** as before: honeypot field filled in, or
  submitted less than **2 seconds** after the form was loaded. They are not
  stored and not emailed, only logged with the reason (maintainer's decision
  2026-11-30: no human is that fast, and storing them would only create work
  for the editors).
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
  - more than **3 messages per hour** from the same client IP.
- The client IP is taken from `X-Forwarded-For` only if the direct peer is a
  trusted proxy (`TRUSTED_PROXIES`, default: private ranges – the web
  container is only reachable through Caddy on the Compose network). It is
  stored only as a keyed hash (HMAC with `SECRET_KEY`) for counting. If only
  internal addresses are known (IPv6 clients behind Docker's userland proxy,
  #69), the rate limit is skipped rather than lumping all of them together.
- More than 20 messages per hour from one client are not stored (only
  logged), so a flood cannot fill the database.
- Editors see suspicious messages in the admin (filter, hint on the start
  page), forward real ones with the action «Per E-Mail weiterleiten» and
  delete spam. Suspicious messages that were never forwarded are deleted
  after `CONTACT_SUSPICIOUS_RETENTION_DAYS` (default 90).
- Still no third-party services and no extra cookies.

## Consequences

- No mail for the spam seen so far; a false positive is kept and visible.
- Most bot submissions seen so far (22 of 26, all under 1.5 s) are still
  discarded; the rest occupy database rows until editors delete them or the
  retention removes them.
- A real request with a link, or sent from a browser without a language
  setting, waits in the admin until someone looks. Editors need to check the
  hint on the admin start page.
- If spam keeps getting through (no link, slower bots), the next step is a
  self-hosted proof-of-work challenge such as ALTCHA, in a new ADR.
