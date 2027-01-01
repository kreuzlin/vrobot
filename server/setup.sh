#!/bin/bash
# Bring the server of vrobot.ch into the state this folder describes: who gets in,
# the containers, the scripts, the jobs. Runs as root from a copy of the folder
# server/, by `pam deploy vrobot`, which the maintainer approves; safe to run as
# often as you like: a second run changes nothing and says so.
# The code of the site is not here: it comes as an image (ADR 0006, 0012, 0017).
# What it expects on a new server: docs/deployment.md, sections 1 to 3.
set -euo pipefail
export LC_ALL=C.UTF-8
umask 022

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
[ "$(id -u)" -eq 0 ] || { echo "setup.sh: run as root" >&2; exit 1; }

service=vrobot-run
lib=/usr/local/lib/vrobot
state=/var/lib/vrobot
env=/etc/vrobot/env
kept=/var/lib/vrobot-setup      # what was installed before, for the way back
old=/srv/vrobot                 # the checkout of the first setup

changes=()
stop() { echo "setup.sh: STOPPED: $*" >&2; exit 1; }
# put <source> <target> <mode>: install a file of root if it differs; sets $changed.
put() {
    changed=no
    if ! cmp -s "$1" "$2" || [ "$(stat -c %a:%U:%G "$2")" != "$3:root:root" ]; then
        install -D -m "$3" -o root -g root "$1" "$2"
        changes+=("$2")
        changed=yes
    fi
}
access() { told bash "$here/access/access.sh" "$@"; }
# told <command>...: run it; its lines "changed: ..." go to the others.
told() {
    local output line
    output=$("$@")
    while read -r line; do
        case "$line" in
            "changed: "*) changes+=("${line#changed: }") ;;
            ?*) echo "$line" ;;
        esac
    done <<<"$output"
}
as_service() { (cd / && runuser -u "$service" -- env "$@"); }

for program in docker git curl flock python3 visudo; do
    command -v "$program" >/dev/null || stop "$program is missing (docs/deployment.md, section 1)"
done
[ -s "$env" ] || [ -s "$old/.env" ] || stop "$env is missing (docs/deployment.md, section 3)"

# --- The new files must be readable for Compose and Caddy, before anything changes.
settings=$env
[ -s "$settings" ] || settings=$old/.env
sed "s#^\( *env_file: \).*#\1$settings#" "$here/app/compose.yaml" |
    docker compose --env-file "$settings" -f - config -q ||
    stop "Compose refuses server/app/compose.yaml"
caddy_image=$(sed -n 's/^ *image: \(caddy:.*\)$/\1/p' "$here/app/compose.yaml")
docker run --rm --network none --cap-drop ALL --cap-add NET_BIND_SERVICE --security-opt no-new-privileges \
    -e SITE_ADDRESS=example.test -e REDIRECT_ADDRESSES=www.example.test -e ROBOTS_TAG=all \
    -v "$here/app/Caddyfile:/etc/caddy/Caddyfile:ro" "$caddy_image" \
    caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 ||
    stop "Caddy refuses server/app/Caddyfile"

# --- Who gets in. Nothing is taken away before the site runs (the end of this file).
access install

# --- The account that runs the containers. The group docker means root, so nobody
# can log in as it, and what it runs belongs to root.
if ! id "$service" >/dev/null 2>&1; then
    useradd --system --user-group --no-create-home --home-dir "$state" \
        --shell /usr/sbin/nologin "$service"
    changes+=("user $service")
fi
if ! grep -qw docker <<<"$(id -nG "$service")"; then
    usermod -aG docker "$service"
    changes+=("$service in docker")
fi
install -d -m 755 -o "$service" -g "$service" "$state" "$state/backups"
install -d -m 700 -o root -g root "$kept"
install -d -m 755 -o root -g root /etc/vrobot

# --- From here on no deploy of the site runs at the same time.
# Nobody else may open the locks: who can read one can hold it.
[ -e "$state/deploy.lock" ] || install -m 600 -o "$service" -g "$service" /dev/null "$state/deploy.lock"
exec 8<>"$state/deploy.lock"
flock -w 900 8 || stop "a deploy of the site does not end"

# --- From the first setup (a checkout with jobs of the user deploy) to this one.
moving=no
if [ -d "$old/.git" ] && [ ! -e "$kept/moved" ]; then
    moving=yes
    if [ -e /tmp/vrobot-deploy.lock ]; then
        # Only read: in /tmp the kernel refuses root to open the file of another for writing.
        exec 7</tmp/vrobot-deploy.lock
        flock -w 900 7 || stop "a deploy of the site does not end"
    fi
    if crontab -l -u deploy > "$kept/crontab-deploy.new" 2>/dev/null; then
        mv "$kept/crontab-deploy.new" "$kept/crontab-deploy"
        crontab -r -u deploy
        changes+=("crontab of deploy removed")
    fi
    if [ ! -s "$env" ]; then
        # The version comes from the file pin, not from the settings.
        grep -v '^IMAGE_TAG=' "$old/.env" | install -m 640 -o root -g "$service" /dev/stdin "$env"
        changes+=("$env")
    fi
    cp -pn "$old"/backups/vrobot-*.dump "$state/backups/" 2>/dev/null || true
    chown "$service:$service" "$state"/backups/*.dump 2>/dev/null || true
fi
if [ "$(stat -c %a:%U:%G "$env")" != "640:root:$service" ]; then
    chown "root:$service" "$env"
    chmod 640 "$env"
    changes+=("rights of $env")
fi

# --- The containers and the scripts, with the state before for the way back.
rm -rf "${kept:?}/lib"
[ ! -d "$lib" ] || cp -a "$lib" "$kept/lib"
restart=no recreate=""
for file in "$here"/app/*; do
    name=$(basename "$file")
    mode=755
    case "$name" in compose.yaml|Caddyfile|common.sh) mode=644 ;; esac
    if [ "$name" = vrobot ]; then put "$file" /usr/local/bin/vrobot 755; else put "$file" "$lib/$name" "$mode"; fi
    [ "$changed" = no ] || case "$name" in
        compose.yaml) restart=yes ;;
        Caddyfile) restart=yes recreate=caddy ;;     # a mounted file: Compose does not notice it
    esac
done
put "$here/site.sh" "$lib/site.sh" 644
# Which state of this folder is installed: the id Git gives it, as on GitHub.
git init -q --bare "$here/../tree.git"
git --git-dir "$here/../tree.git" --work-tree "$here" -c core.autocrlf=false -c core.fileMode=true add -A -f .
git --git-dir "$here/../tree.git" write-tree > "$here/../tree"
rm -rf "$here/../tree.git"

# Caddy does not run as root: its certificates belong to the user of compose.yaml.
caddy_user=$(sed -n '/^  caddy:/,/^  [a-z]/s/^ *user: "\([0-9:]*\)".*/\1/p' "$here/app/compose.yaml")
[[ "$caddy_user" =~ ^[0-9]+:[0-9]+$ ]] || stop "no user of caddy in compose.yaml"
for volume in vrobot_caddy_data vrobot_caddy_config; do
    docker volume inspect "$volume" >/dev/null 2>&1 || docker volume create \
        --label com.docker.compose.project=vrobot --label "com.docker.compose.volume=${volume#vrobot_}" "$volume" >/dev/null
    place=$(docker volume inspect -f '{{.Mountpoint}}' "$volume")
    if [ -n "$(find "$place" \( ! -uid "${caddy_user%:*}" -o ! -gid "${caddy_user#*:}" \) -print -quit)" ]; then
        chown -R -h "$caddy_user" "$place"
        changes+=("owner of $volume")
    fi
done

# A container that is new anyway reads the Caddyfile from its new place.
[ "$moving" = no ] || recreate=""
# --- Start what changed. If the site does not answer afterwards, everything is as before.
running=$(docker ps -q --filter label=com.docker.compose.project=vrobot | wc -l)
if [ "$restart" = yes ] || [ "$moving" = yes ] || [ "$running" -lt 3 ]; then
    if ! as_service DEPLOY_LOCKED=1 RECREATE="$recreate" "$lib/deploy.sh" 8>&- 7>&-; then
        echo "setup.sh: the site does not run with the new files; going back" >&2
        if [ -d "$kept/lib" ]; then
            rm -rf "$lib"
            cp -a "$kept/lib" "$lib"
            as_service DEPLOY_LOCKED=1 RECREATE="db web caddy" "$lib/deploy.sh" 8>&- 7>&- ||
                stop "going back did NOT work: vrobot status, vrobot logs web"
        elif [ "$moving" = yes ]; then
            docker compose --project-directory "$old" -f "$old/compose.prod.yaml" up -d --force-recreate
            [ ! -e "$kept/crontab-deploy" ] || crontab -u deploy "$kept/crontab-deploy"
        fi
        stop "nothing was installed, the site runs as before"
    fi
    changes+=("containers checked with the new files")
fi

# --- The jobs and the fixed commands, once the site runs.
put "$here/cron/vrobot" /etc/cron.d/vrobot 644
visudo -cqf "$here/sudo/commands" >/dev/null || stop "sudo refuses server/sudo/commands"
put "$here/sudo/commands" /etc/sudoers.d/vrobot 440
if [ "$moving" = yes ]; then
    # The old checkout stays for the way back, for root only; the dumps moved.
    for file in "$old"/backups/vrobot-*.dump; do
        if [ -e "$file" ] && cmp -s "$file" "$state/backups/$(basename "$file")"; then rm "$file"; fi
    done
    chown -R -h root:root "$old"
    chmod 700 "$old"
    touch "$kept/moved"
    changes+=("$old for root only")
fi

# --- Updates of Docker by themselves, and the weekly look at what is installed and at the settings
# (docs/deployment.md, section "Keeping images and the host up to date"). Its results stay on the server and go to the maintainer.
put "$here/apt/53-docker-updates" /etc/apt/apt.conf.d/53-docker-updates 644
told bash "$here/security-agent/install.sh" vrobot adm "$here/security-rights.toml" \
    "access/access.sh=$here/access/access.sh" "site.sh=$here/site.sh" \
    "sudo/admin=$here/sudo/admin" "sudo/commands=$here/sudo/commands"

# --- Last, with the site running: no way to root besides linard and petrus.
access strip
access audit
put "$here/../tree" "$lib/tree" 644

if [ ${#changes[@]} -eq 0 ]; then
    echo "setup.sh: done, nothing changed"
else
    printf 'changed: %s\n' "${changes[@]}"
    echo "setup.sh: done"
fi
