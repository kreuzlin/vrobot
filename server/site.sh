# shellcheck shell=bash disable=SC2034
# What server/access/access.sh and server/app/renew-secrets.sh need to know about this
# web server; both are the same files on every web server of the maintainer. Installed
# as /usr/local/lib/vrobot/site.sh.
name=vrobot                     # project, Compose project, folders and fixed command
service=vrobot-run              # runs the containers; nobody can log in as it
second=""                       # no other key than linard's and claude's
random_keys=(ALTCHA_HMAC_KEY)   # renewed too by renew-secrets.sh
