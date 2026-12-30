#!/bin/sh
# Restore test (docs/deployment.md, "Backups and restore"); changes nothing on
# the live site:
#   scripts/test-restore.sh [backups/vrobot-YYYY-MM-DD.dump]   (default: newest)
#
# Restores the dump into a throwaway PostgreSQL container of the same image as
# the live database (no network, at most 256 MB of memory) and compares the
# rows of every table with the live database. Uploaded files are not in the
# dump (the UpCloud backup of the disk holds them) and are not compared.
# The container, its volume and the temporary files are removed in every case,
# also after an error, Ctrl-C or a lost connection; leftovers of an earlier run
# that was killed are removed at the start.
# The last line reads "Restore matches the live database: yes" (exit 0) or
# "... no" (exit 1). Run right after scripts/backup-db.sh to compare without
# the changes made since the dump. APP_DIR overrides the checkout directory.
set -eu
cd "${APP_DIR:-$(dirname "$0")/..}"

# Tables left out of the comparison, because mere visits change them:
#   django_session  a visit can start a session; expired ones are removed
SKIP="django_session"

compose() { docker compose -f compose.prod.yaml "$@"; }

# The names hold the date, so the newest sorts last.
dump=${1:-$(find backups -name 'vrobot-*.dump' 2> /dev/null | sort | tail -n 1)}
[ -n "$dump" ] && [ -f "$dump" ] || { echo "No database dump in backups/" >&2; exit 1; }
image=$(sed -n '/^  db:/,/^  [a-z]/s/^ *image: *//p' compose.prod.yaml | head -n 1)
[ -n "$image" ] || { echo "No image of the service db in compose.prod.yaml" >&2; exit 1; }

# One run at a time; then everything labelled restore-test is a leftover.
exec 9< backups
flock -n 9 || { echo "Another restore test is running" >&2; exit 1; }
leftovers() {
    docker ps -aq --filter label=vrobot-restore-test | xargs -r docker rm -f -v > /dev/null
    docker volume ls -q --filter label=vrobot-restore-test | xargs -r docker volume rm > /dev/null
    rm -rf /tmp/vrobot-restore-test.*/
}
leftovers
name="vrobot-restore-test-$$"
tmp=$(mktemp -d /tmp/vrobot-restore-test.XXXXXX)
trap leftovers EXIT
trap 'exit 1' HUP INT TERM PIPE

# shellcheck disable=SC2086 # one word per table
skip=$(printf "'%s'," $SKIP)
COUNT_SQL="SELECT table_name || ' ' || (xpath('/row/c/text()',
  query_to_xml(format('SELECT count(*) AS c FROM public.%I', table_name),
  false, true, '')))[1]::text FROM information_schema.tables
  WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
  AND table_name NOT IN (${skip%,}) ORDER BY 1"

echo "Database: restoring $dump ($(du -k "$dump" | cut -f1) KB) into a throwaway $image container"
# The data directory is a labelled volume of its own, so that it is removed too.
docker volume create --label vrobot-restore-test "$name" > /dev/null
docker run -d --name "$name" --label vrobot-restore-test --network none \
    --mount "type=volume,source=$name,target=/var/lib/postgresql" \
    --memory 256m --memory-swap 256m -e POSTGRES_PASSWORD=restore-test \
    "$image" > /dev/null
# The image starts a temporary server to initialise, then the real one.
ready=""
for _ in $(seq 1 120); do
    if docker logs "$name" 2>&1 | grep -q "init process complete" &&
        docker exec "$name" pg_isready -U postgres -q 2> /dev/null; then
        ready=1
        break
    fi
    sleep 1
done
[ -n "$ready" ] || { echo "The throwaway PostgreSQL did not start" >&2; exit 1; }
docker exec "$name" createdb -U postgres restored
docker exec -i "$name" pg_restore -U postgres -d restored --no-owner \
    --no-privileges --exit-on-error < "$dump"
docker exec "$name" psql -U postgres -d restored -At -c "$COUNT_SQL" > "$tmp/restored.txt"
compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$0"' \
    "$COUNT_SQL" > "$tmp/live.txt"
echo "  $(wc -l < "$tmp/restored.txt") tables, $(awk '{s += $2} END {print s + 0}' "$tmp/restored.txt") rows; left out: $SKIP"
if diff "$tmp/live.txt" "$tmp/restored.txt" > "$tmp/diff.txt"; then
    echo "Restore matches the live database: yes"
else
    echo "Differences in rows per table (< live, > restored):"
    grep '^[<>]' "$tmp/diff.txt"
    echo "Restore matches the live database: no"
    exit 1
fi
