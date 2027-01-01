#!/bin/bash
# Start the throwaway server on a machine with Docker and give it the old setup.
# usage: tools/rehearsal/start.sh; then tools/rehearsal/try.sh
# docker rm -f -v vrobot-rehearsal takes it away again, with its volumes.
set -euo pipefail
cd "$(dirname "$0")"
name=vrobot-rehearsal
docker build -q -t "$name" .
docker rm -f -v "$name" >/dev/null 2>&1 || true
# Privileged for its own Docker; volumes, because overlayfs does not work on itself.
docker run -d --name "$name" --privileged --cgroupns=private --tmpfs /run --tmpfs /tmp:mode=1777 \
    -v /var/lib/docker -v /var/lib/containerd "$name"
for _ in $(seq 60); do
    docker exec "$name" systemctl is-active docker ssh.socket cron >/dev/null 2>&1 && break
    sleep 1
done
docker exec "$name" update-alternatives --set sudo /usr/lib/cargo/bin/sudo
docker exec -i "$name" bash -s < old-server.sh
