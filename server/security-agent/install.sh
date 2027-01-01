#!/bin/bash
# Install the security agent of kreuzlin/logo on this machine (docs/security.md there). Run as root by the
# setup script of the machine; safe to run again. Lines "changed: ..." say what was changed.
# The same folder in every repository; the original is in kreuzlin/logo, server/security/agent/.
#
# usage: install.sh <name of the machine> <group that may read the result>
set -euo pipefail
export LC_ALL=C.UTF-8
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
name=${1:?the name of the machine is missing}
group=${2:?the group is missing}

# Lynis: this version and no other, never updated by itself. The signature of the archive was checked with
# the key of CISOfy (84FA A998 3B24 AEF2 4D6C 87F1 FEBB 7D18 1257 6482) and its content compared with the tag
# on GitHub before its sum was written here.
LYNIS_VERSION=3.1.7
LYNIS_SHA256=b5314a07fd85fa3ffc7da57b508f0108ec3280d84e4af823f805d95cbbc2428c

[ "$(id -u)" -eq 0 ] || { echo "install.sh: run as root" >&2; exit 1; }
getent group "$group" >/dev/null || { echo "install.sh: no group $group" >&2; exit 1; }
again=no
put() {
    if ! cmp -s "$1" "$2" || [ "$(stat -c %a:%U:%G "$2")" != "$3:root:root" ]; then
        install -D -m "$3" -o root -g root "$1" "$2"
        echo "changed: $2"
        again=yes
    fi
}

lib=/usr/local/lib/security-agent
if [ "$(cat "$lib/lynis.sha256" 2>/dev/null)" != "$LYNIS_SHA256" ]; then
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    python3 -I - "https://downloads.cisofy.com/lynis/lynis-$LYNIS_VERSION.tar.gz" "$tmp/lynis.tar.gz" <<'PY'
import shutil
import sys
import urllib.request
with urllib.request.urlopen(sys.argv[1], timeout=60) as answer, open(sys.argv[2], "wb") as file:
    shutil.copyfileobj(answer, file)
PY
    echo "$LYNIS_SHA256  $tmp/lynis.tar.gz" | sha256sum -c --quiet
    tar -C "$tmp" --no-same-owner --no-same-permissions -xzf "$tmp/lynis.tar.gz"
    install -d -m 755 -o root -g root "$lib"
    rm -rf "$lib/lynis"
    cp -R "$tmp/lynis" "$lib/lynis"
    chown -R root:root "$lib/lynis"
    chmod -R u=rwX,go=rX "$lib/lynis"
    echo "$LYNIS_SHA256" > "$lib/lynis.sha256"
    echo "changed: Lynis $LYNIS_VERSION"
    again=yes
fi
install -d -m 755 -o root -g root /etc/security-agent
for pair in "name $name" "group $group"; do
    file=/etc/security-agent/${pair%% *}
    if [ "$(cat "$file" 2>/dev/null)" != "${pair#* }" ]; then
        echo "${pair#* }" > "$file"
        chmod 644 "$file"
        echo "changed: $file"
        again=yes
    fi
done
put "$here/lynis.prf" /etc/security-agent/lynis.prf 644
put "$here/security-agent" /usr/local/sbin/security-agent 755
put "$here/security-agent.service" /etc/systemd/system/security-agent.service 644
put "$here/security-agent.timer" /etc/systemd/system/security-agent.timer 644
systemctl daemon-reload
systemctl enable --quiet --now security-agent.timer
# After a change at once, so that logo sees it today and not next Sunday. In the background.
if [ "$again" = yes ] || [ "${SECURITY_AGENT_RUN:-}" = 1 ]; then
    systemctl start --no-block security-agent.service
    echo "changed: security-agent runs now, for a few minutes"
fi
