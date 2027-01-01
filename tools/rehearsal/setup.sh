#!/bin/bash
# Copy server/ into the throwaway server, into a new folder each time, and run
# setup.sh there. Meanwhile ask for /version four times a second and say how long
# it did not answer.
set -euo pipefail
cd "$(dirname "$0")/../.."
name=vrobot-rehearsal
dir=$(docker exec "$name" mktemp -d /root/bundle.XXXXXX)
tar c --owner=root --group=root server | docker exec -i "$name" tar x -C "$dir"
watch=$(mktemp)
(while :; do
    echo "$(date +%s%3N) $(docker exec "$name" curl -s -o /dev/null -m 1 -w '%{http_code}' localhost/version || true)"
    sleep 0.2
done > "$watch") &
watcher=$!
code=0
docker exec "$name" bash "$dir/server/setup.sh" || code=$?
kill "$watcher"
awk '$2 != 200 { if (!from) from = $1; to = $1 } END { printf "away: %.1f s\n", (to - from) / 1000 }' "$watch"
exit "$code"
