#!/bin/bash
# In the throwaway server, after setup.sh: what claude may do and what not.
# usage: docker exec -i vrobot-rehearsal bash -s < tools/rehearsal/try.sh
set -uo pipefail
cd /
failed=0
as() { runuser -u claude -- "$@" </dev/null; }
yes() { local t=$1 out; shift; if out=$(as "$@" 2>&1); then echo "ok    $t"; else echo "WRONG $t: $out"; failed=1; fi; }
no() { local t=$1; shift; if as "$@" >/dev/null 2>&1; then echo "WRONG $t"; failed=1; else echo "ok    refused: $t"; fi; }
no "sudo" sudo -n true
no "sudo as the service" sudo -n -u vrobot-run true
no "a shell of the service" sudo -n -u vrobot-run /bin/bash
no "docker" docker ps
no "the settings" cat /etc/vrobot/env
no "a dump" bash -c 'cat /var/lib/vrobot/backups/*.dump'
no "the old checkout" ls /srv/vrobot
no "writing a script" bash -c 'echo >> /usr/local/lib/vrobot/deploy.sh'
no "writing a job" bash -c 'echo >> /etc/cron.d/vrobot'
no "changing the pin" bash -c 'echo x > /var/lib/vrobot/pin'
no "another argument" sudo -n -u vrobot-run /usr/local/bin/vrobot logs web extra
no "another container" sudo -n -u vrobot-run /usr/local/bin/vrobot logs other
no "one argument with a space" sudo -n -u vrobot-run /usr/local/bin/vrobot "logs web"
echo 'id > /tmp/it-ran' > /tmp/x; chmod 644 /tmp/x
as env BASH_ENV=/tmp/x PATH="/tmp:$PATH" sudo -n -E -u vrobot-run /usr/local/bin/vrobot status >/dev/null 2>&1
no "code through a variable of bash" grep vrobot-run /tmp/it-ran
no "holding the lock" flock -n /var/lib/vrobot/deploy.lock true
no "a script directly" sudo -n -u vrobot-run /usr/local/lib/vrobot/manage.sh shell
no "the command itself with another word" vrobot shell
yes "names and sizes of the dumps" bash -c 'stat -c "%n %s" /var/lib/vrobot/backups/*.dump'
yes "status" vrobot status
yes "logs web" vrobot logs web
yes "logs db" vrobot logs db
yes "restore test" vrobot restore-test
yes "update" vrobot update
echo "--- status"
as vrobot status
exit "$failed"
