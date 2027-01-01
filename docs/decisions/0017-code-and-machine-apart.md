# 0017: Code and machine apart

- Status: accepted (maintainer, 2027-01-01)
- Date: 2027-01-01
- Changes ADR 0012: the server no longer pulls this repository

## Context

Two kinds of changes reach the server: new versions of the site, and changes to
what runs it (Compose file, Caddyfile, scripts, jobs, SSH, packages, settings).
They need different care. A new version of the site is tested, runs in a container
and can be rolled back; it should go live without anyone waiting for it. Whoever
changes the other kind controls the whole server. Since November both came the same
way, by `git pull` of this repository. The maintainer decided that Claude Code may
do the first kind alone and the second kind only with an approval for each change.

## Decision

- **The site comes as an image only.** The update job pulls the image that CI built
  from `main`, migrates, starts it and checks it. It fetches nothing else. There is
  no checkout of the repository on the server.
- **The machine comes from `server/`.** `server/setup.sh` installs it, as root, and
  runs only through `pam deploy vrobot`, which the maintainer approves each time. The
  installed files belong to root. The state can be compared: `vrobot status` names
  the Git id of the installed folder.
- **A service account without a login** (`vrobot-run`) runs the jobs and talks to
  Docker. Nobody else is in the group `docker`, because that group means root.
- **Claude Code has an account without rights** (`claude`): it reads logs and runs
  the fixed commands of `vrobot`, each allowed by itself and without free arguments.
  The settings and the dumps are not readable for it; names, times and sizes of the
  dumps are, for the monitoring.
- **The maintainer has an account of his own** (`linard`). Its key lies in the
  security chip of the Mac and needs a finger for every use; `sudo` therefore asks
  for no password. Root logs in only with a certificate for a single approved command.
- **The containers get as few rights as possible:** not root, no capabilities
  (Caddy keeps the one for ports below 1024), `no-new-privileges`, a read-only image,
  no Docker socket, and of the server only the Caddyfile.

## Consequences

- A merge still goes live within a minute, without an approval.
- Changes to `server/` take two steps: merge, then `pam deploy vrobot`. Until then
  the server runs the old files; `tree` in `vrobot status` shows it.
- A mistake in `server/` does not take the site down for long: the files are checked
  first, and if the site does not answer with them, the old ones come back.
- Rolling back is one fixed command (`vrobot rollback`) instead of a change of `.env`.
- The code that is merged runs with the settings of the site, and so can use them.
  What is merged to `main` therefore stays the decision that counts for the site.
- A new server needs the steps in `docs/deployment.md`, sections 1 to 3;
  `tools/rehearsal/` tries everything in a throwaway server first.
