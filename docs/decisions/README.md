# Architecture Decision Records

Fundamental decisions, one file each, numbered sequentially.
An ADR is not rewritten after the fact; a changed decision gets a new ADR that
marks the old one as "superseded by".

Template: [`0000-template.md`](0000-template.md)

| No.  | Title                                                                  | Status   |
|------|------------------------------------------------------------------------|----------|
| 0001 | [Use ADRs](0001-use-adrs.md)                                           | accepted |
| 0002 | [Django with server-side templates](0002-django-with-templates.md)     | accepted |
| 0003 | [PostgreSQL as database](0003-postgresql.md)                           | accepted |
| 0004 | [Python tooling: uv and Ruff](0004-uv-and-ruff.md)                     | accepted |
| 0005 | [Hosting: Docker Compose, Caddy, UpCloud](0005-hosting-docker-caddy-upcloud.md) | accepted |
| 0006 | [Build images in GitHub Actions](0006-build-images-in-github-actions.md) | accepted |
| 0007 | [Secrets only in .env](0007-secrets-in-env.md)                         | accepted |
| 0008 | [Backups with UpCloud's backup service](0008-backups-with-upcloud.md) | accepted |
| 0009 | [Markdown for rich text content](0009-markdown-for-content.md)        | accepted |
| 0010 | [Send email via Hostpoint SMTP](0010-email-via-hostpoint-smtp.md)     | accepted |
| 0011 | [Spam protection without third-party services](0011-spam-protection-without-third-parties.md) | partly superseded by 0014 |
| 0012 | [Automatic deployment on the server](0012-automatic-deployment.md) | accepted, changed by 0017 |
| 0013 | [Stay on Python 3.14 until the Django LTS supports 3.15](0013-stay-on-python-3-14.md) | accepted |
| 0014 | [Hold suspicious contact messages instead of dropping them](0014-hold-suspicious-contact-messages.md) | accepted |
| 0015 | [Self-hosted ALTCHA proof-of-work for the contact form](0015-altcha-proof-of-work.md) | accepted |
| 0016 | [Scan images with Trivy](0016-scan-images-with-trivy.md) | accepted |
| 0017 | [Code and machine apart](0017-code-and-machine-apart.md) | accepted |
