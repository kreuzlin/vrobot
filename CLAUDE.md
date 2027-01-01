# CLAUDE.md

Guidelines for working on this repository (vrobot.ch, website of the
Verein Robotik Talente). Applies to Claude Code and human contributors.

## Session start

Every new session first works out the current state itself – the
conversation history of earlier sessions is not available. Run `/start`
(`.claude/commands/start.md`) or do the same by hand:

1. `git status --short` (uncommitted changes? ask before switching), then
   `git switch main && git pull`.
2. Read `docs/STATUS.md` – current state, infrastructure, open issues, next
   steps.
3. `git log --oneline -15`
4. `gh pr list --state open`
5. `gh issue list --state open`
6. `gh run list --limit 10` (failed or cancelled runs on `main`?)
7. Live version: `curl -s https://vrobot.ch/version` and compare with
   `git rev-parse origin/main`.

Report the result to the maintainer in German before starting new work.

## Project context

- Rebuild of the association's website, **live on https://vrobot.ch since
  2026-11-18** (UpCloud server, see `docs/STATUS.md`). The old PHP site is no
  longer served; the Hostpoint web hosting itself stays (used for other
  purposes – do not touch or cancel it). DNS and mail stay at Hostpoint; DNS
  changes are done by the maintainer.
- Content site with little interactivity. Content is maintained by association
  members through the Django admin – the admin must be understandable for
  non-technical users (German `verbose_name`s, help texts, sensible list views
  and filters).
- Scope of version 1: see README.md. No features beyond that without asking.

## Stack (binding)

- Django 5.2 LTS with Django templates. No React/SPA, no frontend build step
  unless it becomes necessary.
- Python dependencies only via **uv** (`pyproject.toml`, `uv.lock`).
  No `pip install`, no `requirements.txt`.
- **Ruff** for linting and formatting.
- **PostgreSQL** – also locally, no SQLite.
- **Docker Compose** for development and production.
- Production: UpCloud, Ubuntu 26.04 LTS, Caddy (automatic HTTPS).
- GitHub Actions builds images for `linux/amd64` (development happens on
  Apple Silicon, the server is x86).

Rationale lives in `docs/decisions/`. To deviate, write a new ADR first.

## Language

| What                                                        | Language |
|-------------------------------------------------------------|----------|
| Conversation with the maintainer                            | German   |
| Website content, templates (user-facing text), admin labels, form and error messages | German (Swiss spelling: «ss», never «ß») |
| Documentation (README, CLAUDE.md, docs/, ADRs)              | English  |
| Exception: `docs/editor-guide.md` (for association members) | German   |
| Code: identifiers, comments, docstrings, commit messages    | English  |

- `LANGUAGE_CODE = "de-ch"`, `TIME_ZONE = "Europe/Zurich"`, `USE_TZ = True`.

## Workflow

- **Pull requests.** The default branch is `main`. Never commit or push
  directly to `main`.
  - Each step gets its own branch from an up-to-date `main`, named
    `<type>/<short-description>` (e.g. `feat/events`, `fix/contact-form`,
    `docs/…`, `chore/…`).
  - Push the branch and open a PR against `main` with `gh pr create`; the PR
    description (English) explains what changed and how it was tested.
  - Claude merges the PR itself once CI is green, without asking. Ask the
    maintainer once, early, only for what nobody has decided yet and what is
    irreversible or a matter of trust: deleting data, costs, messages to third
    parties, new rights, changes that weaken a control, check, alert or backup.
  - `main` is protected by the ruleset "protect main" that only allows
    **squash merges**. The PR title becomes the commit message on `main`, so
    write it as a good commit subject (English, imperative, e.g. "Add events
    calendar").
  - The ruleset also requires the CI checks "Lint and test" and
    "Build image (linux/amd64)" to pass before a PR can be merged (both run
    in parallel on PRs; the image job also scans the image with Trivy,
    ADR 0016). "Caddy config" runs on PRs too but is not a required check. "Publish image (linux/amd64)" runs only on `main`
    and is not a required check. If a job is renamed in
    `.github/workflows/ci.yml`, update the ruleset as well.
  - The ruleset requires PR branches to be **up to date with `main`**
    before merging (since 2026-11-21, #51): the tests run only on the PR,
    not again after the merge. If `main` moved on, update the branch with
    `gh pr update-branch <N>`; CI runs again and auto-merge then merges.
  - Repository settings: **auto-merge is allowed** and **head branches are
    deleted automatically** after the merge.
- **Merging:**
  - Use `gh pr merge <N> --squash --auto`. With green checks GitHub merges
    right away; otherwise the PR is queued and merges once the checks pass.
    If it fails with "Pull request is in clean status", the PR is mergeable
    right now: run `gh pr merge <N> --squash` without `--auto`.
  - Then check the result with
    `gh pr view <N> --json state,mergedAt,autoMergeRequest` **before**
    waiting for CI or deploying: `state` is `MERGED`, or `autoMergeRequest`
    is set (queued). Anything else means the merge did not happen – report
    it, do not wait.
  - If the PR is already merged, say so and skip the merge command.
- **Small dependency updates – merged without asking** (maintainer's
  decision, 2026-12-30). A Dependabot PR is a *small update* when all of
  these hold:
  - opened by Dependabot and changed by no one else (every commit by
    `dependabot[bot]`);
  - only patch or minor versions within the same major version; Django only
    within 5.2, no new Python minor version, no new PostgreSQL major version;
  - only the files that belong to the update: `pyproject.toml` and
    `uv.lock`, the `FROM` lines of the Dockerfiles, the `image:` lines of the
    compose files, the version of an action (`uses:`) in the workflows;
  - no migration, no new entry in `.trivyignore.yaml`, no other change to
    scripts or workflows, no secrets;
  - all checks green, not older than 24 hours, on the current `main`.

  A small update is merged (squash) without asking – by the maintainer's
  automatic update job or by Claude – and installed the normal way
  (automatically within a minute after CI has pushed the image, see
  "Deploys are automatic" below), only when the newest backup is less than 24 hours old and no
  deploy or restore test is running. Afterwards the version (`/version`
  shows the merge commit), the content of the site and the log (no new
  errors) are checked. If a check fails, the previous version is started
  again (`vrobot rollback`, docs/deployment.md "Rollback by hand"; automatic app
  deploys stop until `vrobot update`, once the cause is solved), the same version is not tried again and no further update
  is installed until the cause is solved. Dependabot PRs do not update
  `docs/STATUS.md`. Everything else – a new major version, red checks, any
  other change – is no small update and goes the normal way ("Merging"). An update
  of an image in `server/app/compose.yaml` is live only after `pam deploy vrobot`.
- **Trivy findings** (ADR 0016): if the image scan fails, first try to fix
  it (update the dependency in `uv.lock`, or rebuild on a newer base
  image). Only if no fix is possible, propose an entry in
  `.trivyignore.yaml` with reason and expiry date and ask for the
  maintainer's OK; **new entries in `.trivyignore.yaml` need the
  maintainer's OK** before merging. `aquasecurity/trivy-action` stays
  pinned to a full commit SHA, never a tag (CVE-2026-33634).
- **Do not pipe `gh` output** through `tail`, `head`, `grep` or similar, and
  do not hide its stderr: errors and hints from `gh` must stay visible.
- **Small steps.** Commit after every working step (tests green, Ruff clean).
  Keep PRs small – one step of the plan per PR.
- Before committing: `uv run ruff check . && uv run ruff format --check .` and
  `docker compose exec web python manage.py test`.
- Tests cover the most important behaviour (e.g. events calendar hides past
  events, contact form incl. spam protection, post visibility, page titles and
  meta descriptions).
- Keep docs in sync: model changes → `docs/data-model.md`, architecture or
  operations changes → `docs/architecture.md`, fundamental decisions → new ADR
  in `docs/decisions/`.
- **Every PR updates `docs/STATUS.md`** (Dependabot PRs excepted): at least "Last updated", plus what
  the PR changes (state, open issues, next steps). Work done directly on the
  server (content, `.env`, deploys) is recorded there too, in the next PR.
- Open work is tracked as GitHub issues (labels `ops`, `content`, `bug`,
  `enhancement`); reference them in PRs (`Fixes #N`).
- Deploys are automatic (ADR 0012): within about a minute after CI has
  pushed the image for a merge commit, the server deploys it. After a merge,
  check `https://vrobot.ch/version`; if it still shows the old commit after
  5 minutes, look at the log (`journalctl -t vrobot-update`, see
  `docs/deployment.md`) and run `vrobot update`.

## Code and machine (ADR 0017)

- **Without approval:** the site. Merging to `main` deploys it; on the server
  (`ssh vrobot`, user `claude`) the fixed commands `vrobot status`, `update`,
  `rollback`, `restore-test` and `logs web|caddy|db`, and reading `journalctl`.
- **With the maintainer's approval, each time:** the machine. Everything in
  `server/` (Compose file, Caddyfile, scripts, jobs, SSH, accounts) comes to the
  server only with `pam deploy vrobot --reason "..."` after the merge; packages,
  settings and anything else as root with `pam run vrobot`. Never by hand.
- A PR that changes `server/` is rehearsed first (`tools/rehearsal/`) and names the
  way back. After the deploy, `tree` in `vrobot status` must be
  `git rev-parse origin/main:server`.
- Claude never uses the accounts `linard` and `vrobot-run` and never reads
  `/etc/vrobot/env` or a dump, not even through an approved script. Giving `claude`
  another command, a group, `sudo` or a container more rights is a new right: only
  with the maintainer's yes.
- If something goes wrong: first get the site back (`vrobot rollback`, or
  `pam deploy vrobot <commit before>`), then look for the cause.
- **This repository is public.** No weaknesses, no addresses of private networks, no
  reports and nothing about other machines of the maintainer in files, commits, PRs
  and issues.

## Secrets

- Secrets only in `.env`, on the server in `/etc/vrobot/env` (never committed). The repo contains only
  `.env.example` with placeholders and comments.
- Every new environment variable is documented in `.env.example` at the same time.
- No passwords, tokens or personal data in code, tests, fixtures or docs.

## Conventions

- Small, topic-focused Django apps (e.g. `posts`, `events`, `documents`,
  `pages`, `contact`).
- Every public page sets `<title>` and `<meta name="description">`: views use
  `core.seo.SeoMixin` (`page_title`, `meta_description`); the base template
  renders title, description, canonical and Open Graph tags, falling back to
  `SITE_TITLE` / `SITE_DESCRIPTION` from settings.
- Templates extend `base.html`. New sections get a main navigation entry in
  `core/navigation.py`.
- Styles live in `core/static/core/css/site.css` (plain CSS, no framework).
  Rich text styles (`.prose`) live in `prose.css`, which the admin editor
  preview loads too – keep it self-contained (no dependency on `site.css`).
  Colours from the logo as CSS variables: black `#1A1A1A` (text), red
  `#E2000A` (accents only), grey `#939CA4` (lines/decoration only – too light
  for text; use `--text-muted` instead). Errors must not rely on red alone.
- Logo assets in `core/static/core/img/` are generated from
  `design/vrobot_logo.png` by `scripts/build_logo_assets.py`; do not edit them
  by hand.
- Rich text fields are Markdown: admin widget `core.widgets.MarkdownEditor`,
  output only via the `|markdown` filter. Never render user content with
  `|safe`.
- Images always have an alt text field; it is required when an image is set.
- Editors are staff users in the group "Redaktion" (never superusers). Its
  permissions are defined in `core/editor_group.py`; a new content model needs
  an entry there plus a data migration calling `sync_editor_group`.
- Admin changes that affect editors are reflected in `docs/editor-guide.md`.
- Uploaded files (images, PDFs) live under `MEDIA_ROOT` on a Docker volume;
  static files are collected during the image build.
- Time logic (e.g. "past events") uses `django.utils.timezone.now()`, never
  naive datetimes.

## Useful commands

```bash
docker compose up --build                            # dev environment
docker compose exec web python manage.py <command>   # manage.py inside Docker
docker compose exec web python manage.py test
uv run ruff check . --fix
uv run ruff format .
```

- Inside the container use `python manage.py`, not `uv run` (the venv is
  at `/opt/venv` and on `PATH`; `uv run` would try to sync dev dependencies).
- `compose.yaml` is the development setup; `server/app/compose.yaml` is production
  (Caddy + GHCR image, see `docs/deployment.md`).
