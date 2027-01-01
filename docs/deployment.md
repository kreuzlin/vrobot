# Deployment and operations

How the production server runs vrobot.ch. Architecture and rationale:
[`architecture.md`](architecture.md), ADRs 0005–0008, 0012 and 0017.

## Overview

**Code and machine are two things** (ADR 0017):

| | Code: the site | Machine: what runs it |
|---|---|---|
| What | the image from GHCR, built by CI from `main` | everything in `server/`: Compose file, Caddyfile, scripts, jobs, SSH, accounts; also packages and settings |
| How it gets there | by itself within a minute after CI (section 4) | `pam deploy vrobot`, approved by the maintainer (section 5) |
| Who decides | the merge to `main` | the maintainer, for each change |

On the server (UpCloud, Ubuntu 26.04 LTS, Docker Engine with the Compose
plugin) there is no checkout of this repository:

| Path | What |
|---|---|
| `/usr/local/lib/vrobot/` | Compose file, Caddyfile and scripts (`server/app/`), owned by root |
| `/usr/local/bin/vrobot` | the fixed commands (section 4) |
| `/etc/cron.d/vrobot`, `/etc/sudoers.d/vrobot` | the jobs and who may run the fixed commands |
| `/etc/vrobot/env` | the settings and all secrets, for root and the service account only |
| `/var/lib/vrobot/` | state: the pinned build, the versions that were live, the dumps in `backups/` |

Containers: `db` (PostgreSQL 18), `web` (Gunicorn), `caddy` (HTTPS). None of
them runs as root; all run without capabilities (Caddy keeps the one for the
ports 80 and 443), with a read-only image and `no-new-privileges`, and mount
nothing of the server but the Caddyfile.

Accounts:

| Account | For | Rights |
|---|---|---|
| `linard` | the maintainer | SSH key in the security chip of the Mac, a finger for every use; `sudo` |
| `claude` | Claude Code | SSH key; reads logs, runs the fixed commands; no `sudo`, no Docker |
| `vrobot-run` | the jobs and the containers | no login; the group `docker` |
| `root` | `pam` | only with a certificate for a single approved command |

## 1. Server setup (once)

As root on a fresh server:

```bash
# Updates, automatic security updates (enabled by default once installed)
apt update && apt upgrade -y
apt install -y ufw unattended-upgrades git ca-certificates curl
# reboot if /var/run/reboot-required exists

# Reboot automatically at 05:00 when an update requires it (kernel, libc)
cat > /etc/apt/apt.conf.d/52unattended-upgrades-local <<'EOF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "05:00";
EOF

# Swap as a safety net (the server has ~2 GB RAM)
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo "/swapfile none swap sw 0 0" >> /etc/fstab
echo "vm.swappiness=10" > /etc/sysctl.d/99-swappiness.conf && sysctl -p /etc/sysctl.d/99-swappiness.conf

# Firewall
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp
ufw enable

timedatectl set-timezone Europe/Zurich && systemctl restart cron
```

Docker publishes ports past `ufw`; only Caddy publishes ports (80/443), so
this is fine – never publish the database or `web`.

Install Docker Engine from Docker's apt repository (docs.docker.com, "Install
Docker Engine on Ubuntu") and limit the size of the container logs in
`/etc/docker/daemon.json`, then `systemctl restart docker`:

```json
{
  "log-driver": "json-file",
  "log-opts": {"max-size": "10m", "max-file": "5"}
}
```

The accounts and the SSH settings come with `server/setup.sh` (section 3).

## 2. DNS

At Hostpoint: an `A` record for `www2.vrobot.ch` pointing to the server
(`212.147.228.149`). Do not change any other records (the old site stays
live). The zone has a wildcard `*` record (A and AAAA) pointing to Hostpoint;
an explicit `www2` record takes precedence over it, so no `AAAA` record must
exist for `www2` (the server has no IPv6 configured). Caddy can only obtain
the certificate once this record resolves. Hostpoint published the change
within minutes.

## 3. First deployment

As root, once, with the keys of the new server's users in `server/access/`:

```bash
install -d -m 755 /etc/vrobot
git clone https://github.com/kreuzlin/vrobot.git /root/vrobot
install -m 640 /root/vrobot/.env.example /etc/vrobot/env
```

Edit `/etc/vrobot/env` for production:

| Variable | Value |
|---|---|
| `SECRET_KEY` | new random key (see comment in `.env.example`) |
| `DEBUG` | `false` |
| `ALLOWED_HOSTS` | `www2.vrobot.ch` |
| `CSRF_TRUSTED_ORIGINS` | `https://www2.vrobot.ch` |
| `SITE_ADDRESS` | `www2.vrobot.ch` |
| `ROBOTS_TAG` | `noindex, nofollow` (test phase) |
| `POSTGRES_PASSWORD` | new random password, same in `DATABASE_URL` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_SSL` | `asmtp.mail.hostpoint.ch`, `465`, `true` |
| `EMAIL_HOST_USER` | the website's own mailbox, e.g. `mail@vrobot.ch` |
| `EMAIL_HOST_PASSWORD` | its password, in single quotes (see below) |
| `DEFAULT_FROM_EMAIL` | `VRoboT <mail@vrobot.ch>` |
| `CONTACT_RECIPIENTS` | addresses for contact form messages |

Secrets are entered on the server by the maintainer, never passed through
chat, tickets or the repo. Put passwords in **single quotes**
(`EMAIL_HOST_PASSWORD='...'`): Docker Compose interpolates `$` in unquoted
values. A password can be written without echoing it with the script under "New
secrets".

**Before DNS points to the server**, test over plain HTTP on the IP: set
`SITE_ADDRESS=:80` and add the IP to `ALLOWED_HOSTS`. Do not set the domain
earlier – Caddy would keep failing the ACME challenge and can hit Let's
Encrypt's rate limit for failed validations. Once the Hostpoint name servers
answer with the new IP (check with `dig +short www2.vrobot.ch A
@ns.hostpoint.ch`, which bypasses local caches), set
`SITE_ADDRESS=www2.vrobot.ch`, remove the IP from `ALLOWED_HOSTS` and
recreate the containers (see "Changing the settings"). Caddy obtains the
certificate within seconds.

Then:

```bash
bash /root/vrobot/server/setup.sh     # accounts, files, jobs, containers
sudo -u vrobot-run /usr/local/lib/vrobot/manage.sh createsuperuser
```

The last step of `setup.sh` closes the ways the server came with (the keys of root,
passwordless sudo, the login of `deploy`) and looks for others
(`server/access/access.sh strip` and `audit`). It stops there, before taking
anything away, until `linard` has logged in with the key and used `sudo` once: do
that and run it again. Remove `/root/vrobot` afterwards: from then on the files
come with section 5.

Check the site, log in to `/admin/`, send a test message via the contact form.
Test email sending directly:

```bash
sudo -u vrobot-run /usr/local/lib/vrobot/manage.sh sendtestemail <address>
```

### Changing the settings

The settings in `/etc/vrobot/env` belong to the machine: the maintainer changes
them as `linard` (`sudoedit /etc/vrobot/env`), or a script does through `pam`
that holds no secret. Compose notices changed settings with the next deploy; at
once with `vrobot update`.

### New secrets

`sudo /usr/local/lib/vrobot/renew-secrets.sh`, run by the maintainer in a terminal
(`ssh -t`), makes a new `SECRET_KEY`, a new `ALTCHA_HMAC_KEY` and a new database
password on the server itself and asks, without showing it, for the password of the
mailbox, which it tries at the mail server first (Enter keeps the present one). If the
site does not answer with the new secrets, the old ones come back. Everyone signs in
again afterwards.


## 4. The site: updates and fixed commands

Updates of the site are **automatic** (ADR 0012): after a merge, CI pushes a new
image (`latest` and `sha-<commit>`), and within a minute the job `auto-update.sh
web` (section 6) notices it and runs `deploy.sh`. Nobody approves it. Check that
the site runs the new commit:

```bash
curl -s https://vrobot.ch/version   # {"commit": "<sha>", "short": "<sha7>"}
```

The commit is baked into the image by CI (`GIT_COMMIT` build arg →
`APP_COMMIT`); locally built images report `dev`.

`claude` runs these commands, exactly as they stand here, without any other
argument (`server/sudo/commands`):

| Command | What it does |
|---|---|
| `vrobot status` | one line of JSON: version, pinned build, running deploy or restore test, failed images, containers, installed state of `server/`, times and sizes of the dumps |
| `vrobot update` | the newest version now; also ends a rollback |
| `vrobot rollback` | the version that was live before; automatic updates of the site stop until `vrobot update` |
| `vrobot restore-test` | section 7 |
| `vrobot logs web`, `vrobot logs caddy`, `vrobot logs db` | the last 2000 lines |

`deploy.sh`, which all of them use:

1. remembers the image of every running container (local tags
   `vrobot-previous:web`, `…:caddy`, `…:db`; list in `deploy-previous`),
2. pulls all images, runs migrations and starts the containers that changed; it
   never fetches anything for the machine,
3. checks the site through Caddy on the server itself: `/version` must report
   the commit of the new web image and the home page must answer (up to
   60 s),
4. on success notes the commit in `live` and removes old images; if a step after
   the pull fails (database start, migration, container start, site check) it
   **rolls back** (below).

A lock makes sure only one deploy runs at a time.

`auto-update.sh` decides like Compose whether an image is new: it compares
the container label `com.docker.compose.image` with
`docker image inspect --platform <os/arch> -f '{{.Id}}' <tag>`, i.e. the
manifest for the server's platform. It does not compare image IDs. With the
containerd image store (Docker 29) the ID is the digest of the
multi-platform index, and a registry can republish the index without
changing the image for this platform. Compose then keeps the container while
the IDs differ forever. This happened with `postgres:18`: a deploy every
minute from 2026-11-27 05:30 to 2026-11-29 15:47 (#64).

Log of the deploys, automatic ones (silent when nothing changed) and those of the
fixed commands:

```bash
journalctl -t vrobot-update --since "1 week ago"
```

### Automatic rollback and alert mail

If a deploy fails after the pull, `deploy.sh`:

- starts the remembered images again (exactly the state that ran before,
  not another commit) and checks the site again,
- writes the images that failed to `deploy-failed`; `auto-update.sh` does
  not retry them, the next new image from CI is deployed normally,
- mails `DEPLOY_ALERT_RECIPIENTS` via Hostpoint SMTP
  (`manage.py notify_deploy`, sent from the running web container):
  - "Deploy fehlgeschlagen, alte Version wiederhergestellt": the old version
    runs again, the site is up;
  - "DRINGEND: Deploy fehlgeschlagen, Rollback hat nicht geklappt": the site
    is still down, act now (`vrobot status`, `vrobot logs web`);
  - "Deploy fehlgeschlagen: Image-Pull": nothing changed, `docker compose
    pull` failed; the mail contains the last lines of the error message.

  Network outages are mailed too (decision 2026-11-29, #64). The same failure
  is mailed only once; a successful deploy clears `deploy-failed` and the
  mail marker `deploy-alert`. Not mailed: a failed pull in the check of
  `auto-update.sh` itself (`compose pull --quiet web`, every minute) is only
  logged (`auto-update: pull failed: …`), and the next run tries again.

Limits: migrations are not rolled back (the old code then runs against the
new schema; migrations should stay backwards compatible).

After an automatic rollback: fix the cause in a PR; its new image is deployed
automatically. To retry the same image, run `vrobot update` (it ignores
`deploy-failed`).

### Rollback by hand

`vrobot rollback` goes back to the version that was live before this one: it pins
the build `sha-<commit>` in the file `pin`, and automatic updates of the site stop
until `vrobot update` takes the pin away. Migrations are not rolled back. Note:
the weekly rebuild overwrites `sha-<commit>` of the current commit with a newer
base image; the automatic rollback uses the locally remembered image instead.

### Small dependency updates

Dependabot PRs that are *small updates* (CLAUDE.md, "Small dependency
updates": patch or minor versions of the same major, only the files that
belong to them, all checks green and not older than 24 hours) are merged
without asking, by the maintainer's automatic update job or by Claude; a new
version is proposed 3 days after its release (`cooldown` in
`.github/dependabot.yml`; security updates at once). Before the merge
`vrobot status` must show a newest backup of less than 24 hours, no running
deploy or restore test and no pinned build. The merge is installed automatically
as above; afterwards:

1. `/version` shows the merge commit;
2. the content of the site is there (the text the uptime check looks for);
3. the log of `web` since the deploy has no new error (`Traceback`,
   `ERROR`, `CRITICAL`, an answer 5xx).

If `deploy.sh` rolled back by itself, the update counts as failed. If check 2 or
3 fails, `vrobot rollback` starts the previous build. Either way the same version
is not installed again and no further update is merged until the cause is solved:
then fix forward or revert the update in a PR and run `vrobot update`.

An update that changes `server/` (an image in `server/app/compose.yaml`) is merged
the same way, but it is live only after a deploy of the machine (section 5); the
job asks for it.

### Keeping images and the host up to date

- **App image** (`python:3.14-slim` base): CI rebuilds `main` every Monday
  03:30 UTC with a freshly pulled base image and pushes `latest` (and
  overwrites `sha-<commit>` of the same commit – same code, newer base); the
  cron job deploys it. The commit at `/version` does not change then. A
  rebuild can also be started by hand: `gh workflow run ci.yml --ref main`.
- **`caddy:2.11`** and **`postgres:18`**: the daily run of `auto-update.sh`
  pulls them, so Caddy 2.11.x patches and PostgreSQL 18.x minor updates
  are applied automatically (PostgreSQL restarts for a few seconds).
- **Host**: `unattended-upgrades` installs security updates and reboots at
  05:00 when an update needs it (section 1). Docker starts the containers
  again (`restart: unless-stopped`). Updates of Docker itself come the same
  way (`server/apt/53-docker-updates`); the site is away for some seconds then.
- **Looks at the machine by itself**: `security-agent` (`server/security-agent/`,
  a copy of a shared source) lists once a week what is installed and lets Lynis
  look at the settings of Linux. `security-rights` compares every night what
  `claude` may do with `server/security-rights.toml` and signs the result with
  the host key of the server. Both only read and open no port; the maintainer's
  home network fetches the results with the fixed read commands `security-agent show`
  and `security-rights show`. Results and open points never go into this repository.
- A new right for `claude`, a new key or a new service account goes into
  `server/security-rights.toml` in the same change, and only when the maintainer
  has decided it; otherwise the nightly look reports it.
- **Dependabot PRs**: new minor/major versions (e.g. `caddy:2.12`, the `uv`
  version in the `Dockerfile`) arrive as Dependabot PRs on Mondays; small
  updates are merged without asking (above), the rest by hand. Python minor
  versions (#42) and PostgreSQL major upgrades (19, need a dump and restore,
  section 7) are excluded from Dependabot and done deliberately.
- GitHub disables scheduled workflows after 60 days without repository
  activity; it then shows a notice in the Actions tab and the workflow has to
  be re-enabled there.

## 5. The machine: `pam deploy vrobot`

Everything in `server/` is installed by `server/setup.sh`, which runs as root and
only after the maintainer has approved it:

```bash
pam deploy vrobot --reason "what it is for and what it changes"   # main
pam deploy vrobot <commit> --reason "..."                         # another commit, e.g. back
```

- Merging such a change to `main` does not install it. `vrobot status` shows the
  installed state as `tree`; it must be the id of the folder on `main`:
  `git rev-parse origin/main:server`.
- `setup.sh` checks the Compose file and the Caddyfile before it changes anything,
  installs what differs, starts the containers that changed and checks the site.
  If the site does not answer, the files from before come back, and the deploy
  fails. A second run changes nothing.
- Single commands as root (packages, a look at a file): `pam run vrobot`.
- The way back: `pam deploy vrobot <commit before>`.
- Without `pam` the maintainer does the same as `linard` with `sudo`.

**Rehearsal**: `tools/rehearsal/` starts a throwaway server in a container, with
systemd and a Docker of its own; `setup.sh` there runs `server/` as it is in the
working copy and measures how long the site is away, `try.sh` checks what `claude`
may do and what not. Run it before every larger change of `server/`.

## 6. Scheduled jobs

`server/cron/vrobot`, installed as `/etc/cron.d/vrobot`, all as `vrobot-run`:

| When | What | Log |
|---|---|---|
| every minute | `auto-update.sh web`: a new app image (ADR 0012) | `journalctl -t vrobot-update` |
| 05:30 | `auto-update.sh`: all images, after a possible reboot | `journalctl -t vrobot-update` |
| 02:00 | `backup-db.sh`: the dump, before the UpCloud backup | `journalctl -t vrobot-backup` |
| 03:00 | `delete_old_contact_messages` (data protection) | `journalctl -t vrobot-cron` |
| 20:00 | `send_suspicious_digest` (ADR 0014) | `journalctl -t vrobot-digest` |

The digest (since 2026-11-30, #74) mails `CONTACT_RECIPIENTS` the contact messages
marked suspicious in the 24 hours before the run (the window ends at the current
minute, so daily runs cover each message once): count, date, sender name, first
sentence, reasons, admin links (`SITE_URL`). Without such messages it sends nothing.

GHCR has no pull rate limit, a run without a new image takes about a second and
prints nothing, and a lock prevents overlapping runs.

The server's time zone is `Europe/Zurich`, so cron times are Swiss time.
The UpCloud backup runs daily at 02:15 UTC (03:15/04:15 Swiss time), i.e.
after the dump (ADR 0008) and before the automatic reboot at 05:00.

## 7. Backups and restore

- `backup-db.sh` writes `/var/lib/vrobot/backups/vrobot-YYYY-MM-DD.dump`
  (`pg_dump` custom format) and keeps 14 days (`KEEP_DAYS`). Only the service
  account reads the dumps; their names, times and sizes are visible.
- Uploaded files live in the Docker volume `vrobot_media`; the UpCloud
  backup of the disk covers them.

**Restore test** (changes nothing on the live site): `vrobot restore-test`.

It restores the newest dump into a throwaway PostgreSQL container of the same
image as the live database (no network, at most 256 MB of memory) and
compares the rows of every table with the live database. `django_session` is left out:
a visit can start a session.
Uploaded files are not in the dump and
not compared. The container and the temporary files are removed in every case,
also after an error or a time limit. The last line must read
`Restore matches the live database: yes` (exit code 0); differences are
printed above it. Changes made since the dump show up as differences.
Tested on 2026-12-30: 15 tables, 191 rows, about 3 s; a truncated dump and a dump with one row
less were both reported.

Restore a dump into the running database, as the maintainer:

```bash
sudo -u vrobot-run bash -c '. /usr/local/lib/vrobot/common.sh
  compose exec -T db sh -c "pg_restore -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" --clean --if-exists" \
    < backups/vrobot-YYYY-MM-DD.dump'
```

## 8. Logs and status

`vrobot status`, `vrobot logs web` (Django and Gunicorn), `vrobot logs caddy`
(access log, TLS), `vrobot logs db`; the jobs and the system: `journalctl`.

## 9. Addresses

Main address `https://vrobot.ch` (live since 2026-11-18); `www.vrobot.ch` and
`www2.vrobot.ch` redirect there permanently (Caddy, `REDIRECT_ADDRESSES`). URLs of
the old PHP site redirect to the new pages (`core/legacy.py`). Caddy sends HSTS
(1 year, without subdomains). The DNS records are at Hostpoint and changed by the
maintainer; the Hostpoint web hosting stays (used for other purposes), do not
cancel it as part of the website.
