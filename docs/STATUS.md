# Project status

Current state of vrobot.ch and the next steps. **Every PR updates this file**
(at least "Last updated" and whatever the PR changes). Details live in the
linked docs; open work lives in GitHub issues.

_Last updated: 2027-01-01 (PR "Look at the rights of Claude Code every night")_

## Live

- **The server looks at itself** (since 2027-01-01): weekly at its packages and settings, every
  night at the rights of `claude` (docs/deployment.md, "Keeping images and the host up to date").
  Results stay with the maintainer.
- **Code and machine apart** (since 2027-01-01, ADR 0017): new versions of the site
  go live by themselves as before; everything in `server/` is installed with
  `pam deploy vrobot`, approved by the maintainer. The server has no checkout any
  more, and the user `deploy` cannot log in. Claude Code uses `ssh vrobot vrobot status|update|rollback|restore-test|logs`.
  New secrets: `renew-secrets.sh` on the server (docs/deployment.md, "New secrets").

- **Small dependency updates** (since 2026-12-30): Dependabot PRs with only
  patch or minor versions, only their own files and green checks are merged
  without asking and installed automatically, then checked (version, content,
  log); a failed one is rolled back (`vrobot rollback`; CLAUDE.md, docs/deployment.md section 4).
  Dependabot waits 3 days after a release (cooldown), security updates not.
- **https://vrobot.ch** – live on the new server since **2026-11-18**.
  `www.vrobot.ch` and `www2.vrobot.ch` redirect there (301); URLs of the old
  PHP site redirect to the new pages (`core/legacy.py`).
- Deployed commit: `curl -s https://vrobot.ch/version`, compare with
  `git rev-parse origin/main`. Deploys are automatic since 2026-11-21
  (ADR 0012): every merge is live within about a minute after CI pushed its
  image, docs-only merges too. Last manual deploy: `470566a` (2026-11-21);
  first automatic deploy: `d4861bb` (#38), 2026-11-21 20:10.
- Search engines: indexing allowed (`ROBOTS_TAG=all`), HSTS one year.

## Infrastructure

| What | Where |
|---|---|
| Server | UpCloud, Ubuntu 26.04, `212.147.228.149` / `2a04:3542:1000:910:9010:e8ff:fe50:1f67`, time zone Europe/Zurich |
| Access | Accounts `linard` (maintainer) and `claude` (no `sudo`, no Docker; fixed commands only); docs/deployment.md, "Overview" |
| App | `/usr/local/lib/vrobot` (from `server/app/`): `db` (PostgreSQL 18), `web` (GHCR image, Gunicorn), `caddy` (HTTPS) |
| Secrets | `/etc/vrobot/env` on the server only |
| Deploy | Site: automatic, `auto-update.sh` (every minute for `web`, daily for all images) runs `deploy.sh`; log `journalctl -t vrobot-update`. Machine: `pam deploy vrobot` |
| Backups | 02:00 `backup-db.sh` (14 days in `/var/lib/vrobot/backups`), UpCloud backup daily 02:15 UTC; restore test `vrobot restore-test` (database only; docs/deployment.md section 7) |
| Cron | `/etc/cron.d/vrobot`, as `vrobot-run`: 02:00 backup, 03:00 `delete_old_contact_messages`, 20:00 `send_suspicious_digest`, every minute / 05:30 `auto-update.sh` |
| Mail | Hostpoint SMTP, sender `mail@vrobot.ch`; contact form recipient set in the server `.env` |
| DNS | Hostpoint (`vrobot.ch`, `www`, `www2` → server; MX and mail records unchanged) |
| Hostpoint web hosting | Kept for other purposes – not used by the website, do not cancel (#25 closed) |
| CI | GitHub Actions: lint + tests on PRs (image build in parallel), `linux/amd64` image to `ghcr.io/kreuzlin/vrobot` (`latest`, `sha-<commit>`) on `main` without a second test run; PR branches must be up to date; runs on `main` are queued, never cancelled; weekly rebuild Mondays 03:30 UTC with a fresh base image; Trivy scan of every PR image (required check) and weekly scan of the live images Mondays 05:17 UTC (ADR 0016); job "Caddy config" on PRs |
| Updates | App image rebuilt weekly by CI and deployed automatically; `caddy:2.11` / `postgres:18` patches pulled daily; host: `unattended-upgrades` (with Docker) with reboot at 05:00 when needed; weekly look at packages and settings (docs/deployment.md section 5) |
| Dependencies | Dependabot: weekly PRs (uv, GitHub Actions, Dockerfile, Compose images); security updates, secret scanning and push protection enabled |

Runbook: [`deployment.md`](deployment.md). Architecture:
[`architecture.md`](architecture.md). Decisions: [`decisions/`](decisions/).

## Done (version 1)

- Django 5.2 site with posts, events (past ones hidden, grouped by month),
  documents, fixed pages (Über uns, Mitmachen, Kontakt), contact form with
  spam protection and email, links to GearsBot, the RoboChallenge and
  Checkermint.
- Design from the logo (colours, header, mobile menu, footer), images from the
  old site (home photo, page banners, "Mitmachen" topics).
- Admin for non-technical editors: group "Redaktion", Markdown editor with a
  preview like the website, password reset, editor guide
  ([`editor-guide.md`](editor-guide.md), German).
- Content of the old site imported (`manage.py import_old_site`), plus
  annual reports 2023 and 2024.
- Events on the live site: weekly trainings (Fridays 18:00–19:00, Quader
  Schulhaus, Zimmer 203) until 23.06.2028 following the Chur school holiday
  plan; RoboChallenge 2027 (20.03.2027, Trimmis). Post "RoboChallenge 2027 in
  Trimmis – jetzt anmelden" published; since 2026-11-21 with an image
  (`posts/2026/robochallenge-2027.jpg`, 1600 × 900): a graphic built by
  Claude from HTML and text in the colours of robochallenge.ch, with the
  facts from that site, no photos, no people, without the RoboChallenge logo;
  approved by the maintainer.
- Post "Checkermint: unsere neue Trainingsplattform" (slug `checkermint`,
  admin ID 4): what Checkermint is, how it works, privacy, expectations for
  participants, parents and coaches. Image: screenshot of the checkermint.ch
  home page, cropped below the header (the Checkermint logo was made with AI
  tools and stays out), no personal data. Created as a draft, **published
  2026-11-21 21:41** at the maintainer's request (#47), although Checkermint
  itself still ran with demo data then.

## CI and test speed (2026-11-21)

- Tests use a fast password hasher via their own runner (#49): 124 tests took
  4.2 s with PBKDF2, 127 tests now take 1.25 s locally. Production keeps
  PBKDF2 (guarded by a test).
- PRs build the image at the same time as the tests (#50); on `main` the new
  job "Publish image (linux/amd64)" builds and pushes after the tests.
- The server checks for a new app image every minute instead of every 5
  minutes (#52); crontab on the server changed after the merge.
- No second test run after a merge (#51): tests run on the PR (and on the
  weekly/manual rebuilds), the push to `main` only publishes the image. The
  maintainer enabled "Require branches to be up to date before merging" in
  the ruleset "protect main" (2026-11-21); behind PRs are updated with
  `gh pr update-branch <N>`.

## Deploy safety (2026-11-21)

- `scripts/deploy.sh` checks `/version` and the home page after every deploy
  and rolls back to the previously running images (`vrobot-previous:*`) if
  a step fails; failed images are not retried (`.deploy-failed`). Alert mail
  to `DEPLOY_ALERT_RECIPIENTS` via Hostpoint SMTP (`notify_deploy`). Tested
  locally (broken image, repeated failure, failed migration, rollback target
  broken too) and on the server:
- Rollback test on the server 2026-11-21 22:05 (procedure in
  `deployment.md`): broken image `rollback-test` deployed, check failed
  after 60 s, previous image (`edf111e`) restarted, site OK again; the site
  answered 502 for about 61 s (22:05:47–22:06:48). Normal state restored
  with `scripts/deploy.sh`, test image removed.
- The alert mail was not sent during the test: Hostpoint rejected the SMTP
  login (535), which also broke the contact form mail since 2026-11-18 at
  the latest (#61). Fixed the same evening: current password of
  `mail@vrobot.ch` set in the server `.env`, web recreated, test alert via
  `notify_deploy` received by the maintainer. Recommended: rotate that
  password at Hostpoint at some point and enter it directly on the server.
- Server `.env`: `DEPLOY_ALERT_RECIPIENTS` added (maintainer's address).

## Server changes 2026-11-21

- Crontab of `deploy`: the two `auto-update.sh` lines from `deployment.md`
  section 5 added (existing jobs unchanged).
- `/etc/apt/apt.conf.d/52unattended-upgrades-local`: automatic reboot at
  05:00 when required.
- Automatic deploys verified: `d4861bb` (#38) at 20:10 – it also pulled a
  newer `postgres:18` patch image, the database restarted – and `e2f925a`
  (#40, #41) at 20:35.
- Caddy upgraded to 2.11.9 (#41, deployed automatically); Caddyfile validated
  beforehand, adapted config identical to 2.10. Checked after the deploy:
  site 200, `www`/`www2`/old-URL redirects, HSTS, `X-Robots-Tag`, no errors
  in the Caddy log.

## Deploy loop and DNS timeouts (2026-11-29, #64)

- From 2026-11-27 05:30 to 2026-11-29 15:47, `auto-update.sh` ran
  `deploy.sh` every minute (about 3,500 runs) with the reason
  `postgres:18:new-image`. Each run ended "site OK" and replaced nothing; the
  site stayed up on `583f348`.
  - Cause: Docker Hub republished the `postgres:18` index with an unchanged
    linux/amd64 image. With the containerd image store the image ID is the
    index digest, and the script compared IDs. Compose compares the platform
    manifest, so it never recreated the container.
- On 2026-11-29 the UpCloud resolvers timed out repeatedly (33 timeouts in the
  log; 9 on 2026-11-24). Loop runs that hit `git pull` during an outage
  mailed «Deploy fehlgeschlagen: git pull» four times (13:14–14:54). The
  checkout was clean; each successful loop run had reset the mail marker.
- Server, 2026-11-29 15:47: `docker compose -f compose.prod.yaml up -d
  --force-recreate db` under the deploy lock (same image, current index
  digest). The loop stopped; the site answered 200 before and after. In the
  following five minutes the cron job ran six times without any output.
- Dependabot #63 (ruff 0.17.6) merged at 15:54 at the maintainer's request;
  deployed automatically at 15:55 (`beca539`, one deploy, web recreated,
  site OK) – the first real image after the loop.
- Fix in this PR:
  - `auto-update.sh` compares the platform manifest, as Compose does.
  - `deploy.sh` still mails every failed `git pull`, now with the actual
    cause (local changes/commits with `git status`, otherwise the `git pull`
    error), and also mails a failed image pull with its error message.
    De-duplication via `.deploy-alert` is unchanged (maintainer's decision
    2026-11-29: network outages are reported, too).
  - Both tested in a Debian container with a stubbed `docker`.
  - Other projects (checked read-only): `kreuzlin/django-template`,
    Checkermint and its Forgejo server have no `auto-update.sh` and need no
    fix. The Checkermint server uses the same Docker 29 containerd store, so
    the fixed script must be used if automatic deploys are ever added there or
    to the template.
- #65 merged 2026-11-29 16:15 (`384ea7b`) and deployed automatically at
  16:17 (one deploy, web recreated, site OK); `/srv/vrobot` is on `384ea7b`,
  so the fixed scripts run on the server. No further deploy in the ten
  minutes after it.
- DNS, decided by the maintainer on 2026-11-29: the server keeps only the
  UpCloud resolvers (no `DNS=`/Quad9 in systemd-resolved). An outage there
  counts as an outage and is reported by the alert mails of `deploy.sh`.

## Contact form spam (2026-11-30, #68)

- Analysis (read-only on the server): 4 contact messages since launch – 1
  test, 3 link spam (2026-11-27, 2026-11-30 twice), all mailed to the
  maintainer; no real request so far. Caddy log since 2026-11-21: 26 POSTs to
  `/kontakt/`, all bots (9 IPv4 data-center addresses, `HTTP/1.0`, no
  `Accept-Language`, bursts of five); 22 discarded by the timing check, 1
  CSRF failure, 3 got through. Why: the token stored whole seconds (2.8 s
  counted as 3 s), one bot waits 3–6 s, and there was no link check or rate
  limit.
- Fix in #70 (ADR 0014): suspicious messages are stored with reasons and
  not mailed; editors forward real ones from the admin (action «Per E-Mail
  weiterleiten») and see a hint on the admin start page. Clear bot hits
  (honeypot, under 2 s) are still discarded and only logged (maintainer's
  decision). «Verdächtig»: 2–5 s (millisecond token), links, missing
  `Accept-Language`, more than 3 per hour per client IP (IP only as HMAC;
  floods over 20/h not stored). Suspicious messages not forwarded are
  deleted after 90 days. The privacy note below the form now mentions
  storage, the IP hash and both retention periods; the site has no full
  privacy policy page (#71).
  Migration `contact.0002`; no `.env` change needed (`TRUSTED_PROXIES`,
  `CONTACT_SUSPICIOUS_RETENTION_DAYS` have defaults).
- Found on the way (#69): IPv6 clients reach Caddy via `docker-proxy` and
  appear as `172.18.0.1` (≈ 26 % of requests); the rate limit skips them
  until the Compose network gets IPv6.
- #70 merged 2026-11-30 17:05 (`2f2e38c`) at the maintainer's request and
  deployed automatically at 17:06; migration `contact.0002` applied.
- ALTCHA (#72, ADR 0015, this PR): self-hosted proof-of-work as the first
  layer, widget vendored (`altcha` 3.6.0), challenges created and checked by
  Django (5 min expiry, single use, ≈ 25,000 hashes on average). Without a
  valid solution the submission is discarded and the sender is told that the
  form needs JavaScript. The rules above stay active as the second layer. No
  migration. Merged 2026-11-30 17:13 (`53e81cb`), live 17:14.
- Server 2026-11-30 (at the maintainer's request): `ALTCHA_HMAC_KEY`
  generated on the server and appended to `/srv/vrobot/.env` (never shown or
  copied), `web` recreated; `contact.W001` gone, form tested live. The test
  messages of the final test (#5–#7) were deleted via the Django shell.
- Guiding rule (maintainer, 2026-11-30): no real request may get lost
  unnoticed (#74, this PR, ADR 0014/0015 amended). Discarded are only
  submissions under 2 s and without a valid ALTCHA solution. A filled-in
  honeypot (now `extra`, `aria-hidden`, ignored by password managers) and
  floods (no more 20/h limit) are stored as suspicious. Daily digest at 20:00
  (`send_suspicious_digest`, cron on the server, see `deployment.md`) mails
  `CONTACT_RECIPIENTS` the messages held back in the last 24 h. The
  association's address (`CONTACT_PUBLIC_EMAIL`, default from
  `DEFAULT_FROM_EMAIL`: `mail@vrobot.ch`) is shown next to the form and in
  the ALTCHA hint. No migration; new optional settings `CONTACT_PUBLIC_EMAIL`
  and `SITE_URL` have defaults.

## Image scanning with Trivy (2026-12-08, #78)

- Pull requests: the required check "Build image (linux/amd64)" scans the
  image with Trivy and fails on fixable HIGH/CRITICAL vulnerabilities and
  on secrets in the image. `aquasecurity/trivy-action` pinned to commit
  `ed142fd…` (v0.36.0), Trivy v0.70.0, never a tag (CVE-2026-33634).
- Weekly workflow "Trivy" (Mondays 05:17 UTC, also by hand) scans
  `ghcr.io/kreuzlin/vrobot:latest`, `caddy:2.11` and `postgres:18`.
- Dockerfile: Debian security updates in a layer rebuilt daily
  (`OS_UPDATES_DATE` from CI), `pip` removed.
- CI job "Caddy config" validates `deploy/Caddyfile` with the Caddy image of
  `compose.prod.yaml`.
- Exceptions: `.trivyignore.yaml`, each with reason and expiry date, only
  with the maintainer's OK. Currently none.
- Decision: ADR 0016 (same approach as checkermint's ADR 0024).

## Dependency update and restore test (2026-12-30, #80, #81)

- #80 (Dependabot): Django 5.2.19 → 5.2.20, Markdown 3.11.4, Ruff 0.17.7. The
  Trivy scan had started to fail on Django 5.2.19. Deployed automatically;
  `/version`, the home page, `/ueber-uns/`, a post with an image and the
  admin sign-in page answered correctly afterwards, no errors in the log.
- #81: `scripts/test-restore.sh` restores the newest dump into a throwaway
  PostgreSQL container and compares the rows per table with the live
  database (docs/deployment.md section 6).

## Python version (2026-11-21)

- Production runs Python 3.14 (3.14.10 live) with Django 5.2.20 (since
  2026-12-30, Dependabot #80, which the Trivy scan required). We stay
  on 3.14 until the Django LTS officially supports 3.15 (ADR 0013): Django
  5.2.19 declares 3.10–3.14, only Django 6.1 declares 3.15. Decide at the
  latest before 3.14 leaves bugfix support (autumn 2027).
- Dependabot ignores Python minor/major updates of the base image; 3.14
  patches and Debian fixes come with the weekly rebuild of `3.14-slim`.

## Open issues

Overview: `gh issue list`. At the time of writing:

| # | Topic | Who |
|---|---|---|
| #27 | Mail deliverability: DKIM, then DMARC | maintainer / Marc (DNS) |
| #28 | Trainings for school year 2028/29 when the holiday plan is out | content |
| #29 | Complete and check content ("Mitglied werden", document years, …) | association |
| #30 | Check usage rights of images taken over from the old site | association |
| #31 | Editor accounts for association members | maintainer |
| #33 | Uptime monitoring, Google Search Console (deferred by the maintainer 2026-11-21) | ops |
| #42 | Python 3.15 once the Django LTS supports it (ADR 0013; tests already pass) | code, later |
| #71 | Privacy policy page (Datenschutzerklärung) – content from the association | content |
| #69 | IPv6 clients appear as the Docker gateway address (Compose network without IPv6) | ops |

## Next steps

1. Watch the daily digest for a week or two: forward real requests, and if
   spam still gets through, raise the ALTCHA difficulty or tighten the rules.
2. Content issues (#29, #30, #31) with the association.
3. #27 (DKIM/DMARC).
4. #69 (IPv6 on the Compose network), needs a planned restart.
5. Mondays: review the Dependabot PRs and the result of the weekly Trivy
   scan (05:17 UTC); a failed scan is fixed by a rebuild (manual CI run on
   `main`) or a dependency update, an exception only with the maintainer's
   OK (ADR 0016).
6. Later: #33 (uptime monitoring), deferred by the maintainer on 2026-11-21.
   Failed deploys are rolled back and mailed (#59);
   outages that are not caused by a deploy still go unnoticed.

## Working agreements (summary)

- Conversation with the maintainer in German; docs and code in English; site
  content German (Swiss spelling). See CLAUDE.md.
- Every change via branch + PR; Claude merges with `gh pr merge <N> --squash --auto`
  once CI is green, then verifies with `gh pr view` (CLAUDE.md). Never pipe `gh`
  output.
- Content on the live site (posts, events, documents) lives only in the
  production database, not in git; local data is a playground.
