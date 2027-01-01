# 0016: Scan images with Trivy

- Status: accepted (maintainer, 2026-12-08)
- Date: 2026-12-08
- Same approach as ADR 0024 of kreuzlin/checkermint

## Context

The production image is built in GitHub Actions (ADR 0006) from
`python:3.14-slim` plus the Python packages in `uv.lock`; on the server it
runs next to the public images `caddy:2.11` (TLS for the site) and
`postgres:18` (`compose.prod.yaml`, since ADR 0017 `server/app/compose.yaml`). Until now nothing checked these images
for known vulnerabilities, neither before a merge nor later, when a
vulnerability is published for a package that is already live. The weekly
rebuild (#32) and the daily pull of `caddy` and `postgres` on the server
(ADR 0012) bring in fixes, but nobody notices when they do not. The
maintainer asked for Trivy in the pipeline (2026-12-08).

In March 2026 the Trivy GitHub Action itself was the target of a supply
chain attack: 76 of 77 tags of `aquasecurity/trivy-action` and all tags of
`aquasecurity/setup-trivy` were force-pushed to credential-stealing code,
and a malicious Trivy release was published (CVE-2026-33634,
GHSA-69fq-xp46-6x23). Workflows that referenced a tag ran the attacker's
code; workflows pinned to a safe commit SHA did not.

## Decision

- **Pull requests:** the job "Build image (linux/amd64)" loads the image
  it builds and scans it with Trivy. It fails on **HIGH or CRITICAL**
  vulnerabilities **that have a fix** (`ignore-unfixed`) and on **secrets**
  found in the image. Because the job is already a required check and the
  branch must be up to date with `main`, nothing with such a finding is
  merged, and no ruleset change is needed.
- **Weekly:** `.github/workflows/trivy.yml` scans the `latest` app image in
  GHCR and the public images of `compose.prod.yaml` (`caddy:2.11`,
  `postgres:18`) on Mondays at 05:17 UTC, after the weekly rebuild (03:30
  UTC) and the server's daily image pull; it can also be run by hand. A
  failed run notifies the maintainer. The fix is a rebuild with updated
  packages: a PR that bumps a dependency, or a manual run of the CI
  workflow on `main` (`workflow_dispatch`), which rebuilds and pushes the
  image without a code change; the server deploys it automatically. Fixed
  `caddy` and `postgres` images reach the server with its daily pull.
- **Pinning:** `aquasecurity/trivy-action` is referenced by its full commit
  SHA (`ed142fd…`, release v0.36.0, which itself pins `setup-trivy` by SHA),
  and the Trivy binary version is set explicitly (`v0.70.0`). Tags are never
  used for these two. Updates are deliberate PRs that check the new release
  first; Dependabot keeps the SHA pin when it proposes one.
- **Keep the image clean** so the gate rarely blocks: the Dockerfile
  installs the Debian security updates on top of `python:3.14-slim` (the
  official image often lags behind Debian), in a layer that CI rebuilds once
  a day (build argument `OS_UPDATES_DATE`), and removes `pip`, which the
  app does not use (it installs with uv) and whose vendored libraries were
  the only Python findings in checkermint's first scan.
- **Caddy config:** a CI job "Caddy config" validates `deploy/Caddyfile`
  with the Caddy image of `compose.prod.yaml` (placeholder addresses, no
  certificates), so a Caddy upgrade that the weekly scan may call for is
  checked before it lands.
- **Exceptions** go into `.trivyignore.yaml`, one entry per finding with a
  reason (`statement`) and an expiry date (`expired_at`). An exception
  weakens a required check, so it needs the maintainer's OK (CLAUDE.md).
- MEDIUM and LOW findings, unfixed vulnerabilities and misconfiguration
  checks are not part of the gate: they would block merges without anything
  we could change.

## Consequences

- A vulnerable dependency or base image can no longer be merged unnoticed,
  and live images are checked again every week.
- The image job takes a little longer on pull requests (Trivy database
  download plus the scan), and the first build of a day also installs the OS
  updates and the Python dependencies again; it still runs in parallel with
  the tests.
- A newly published vulnerability in the base image can block all pull
  requests until a fixed package is available or an exception is agreed.
  `ignore-unfixed` keeps this rare: a finding only blocks once a fix exists,
  and then a rebuild usually picks it up.
- The weekly scan also covers images we do not build (`caddy`, `postgres`).
  A finding there is fixed upstream; until then it may need a documented
  exception or a newer tag (a Caddy minor upgrade, checked by the job
  "Caddy config").
