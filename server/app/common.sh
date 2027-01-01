# shellcheck shell=bash disable=SC2034
# What the scripts in /usr/local/lib/vrobot share. They run as vrobot-run, the
# account nobody can log in to; the files belong to root.
[ "$(id -un)" = vrobot-run ] || { echo "run this as vrobot-run" >&2; exit 1; }
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8
export HOME=/var/lib/vrobot
unset DOCKER_HOST DOCKER_CONTEXT COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_PROFILES
LIB=/usr/local/lib/vrobot
STATE=$HOME
BACKUPS=$STATE/backups
PIN=$STATE/pin              # the build that stays after a rollback; missing: latest
LIVE=$STATE/live            # the commits that were live, newest last
DEPLOY_LOCK=$STATE/deploy.lock
RESTORE_LOCK=$STATE/restore-test.lock
umask 077
cd "$STATE" || exit 1

pinned() { cat "$PIN" 2>/dev/null || true; }
compose() {
  local tag
  tag=$(pinned)
  IMAGE_TAG=${tag:-latest} docker compose --env-file /etc/vrobot/env -f "$LIB/compose.yaml" "$@"
}
