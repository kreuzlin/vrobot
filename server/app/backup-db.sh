#!/bin/bash
# Nightly database dump before the UpCloud backup (ADR 0008), by
# /etc/cron.d/vrobot. Keeps the last KEEP_DAYS days in /var/lib/vrobot/backups.
# The dumps hold personal data: only vrobot-run reads them. Their names, times
# and sizes are visible, for the monitoring.
set -eu
# shellcheck source=server/app/common.sh
. /usr/local/lib/vrobot/common.sh

KEEP_DAYS=14
file="$BACKUPS/vrobot-$(date +%Y-%m-%d).dump"

# Custom format: compressed, restorable with pg_restore.
# shellcheck disable=SC2016 # expanded in the container
compose exec -T db \
    sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
    > "$file.tmp"
mv "$file.tmp" "$file"

find "$BACKUPS" -name 'vrobot-*.dump' -mtime +"$KEEP_DAYS" -delete
