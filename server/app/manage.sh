#!/bin/bash
# manage.py in the running web container, for the cron jobs and for Linard:
#   sudo -u vrobot-run /usr/local/lib/vrobot/manage.sh createsuperuser
set -eu
# shellcheck source=server/app/common.sh
. /usr/local/lib/vrobot/common.sh
if [ -t 0 ]; then
  compose exec web python manage.py "$@"
else
  compose exec -T web python manage.py "$@"
fi
