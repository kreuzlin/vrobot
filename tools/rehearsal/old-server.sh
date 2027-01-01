#!/bin/bash
# In the throwaway server: the setup before ADR 0017, a checkout in /srv/vrobot with
# jobs of the user deploy. Made-up values, no mail, plain HTTP on the ports 80 and 81.
set -euo pipefail
commit=${1:-3a63c54e77c9742789b729dd802eba0b2a0a7bb6}   # the last version of the old setup
userdel -r ubuntu 2>/dev/null || true      # only the image has it
useradd -m -s /bin/bash deploy
usermod -aG sudo,docker deploy
echo "deploy ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/deploy
chmod 440 /etc/sudoers.d/deploy
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' \
    > /etc/ssh/sshd_config.d/00-hardening.conf
ssh-keygen -q -t ed25519 -N "" -f /root/old
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
install -m 600 -o deploy -g deploy /root/old.pub /home/deploy/.ssh/authorized_keys
install -d -m 700 /root/.ssh
install -m 600 /root/old.pub /root/.ssh/authorized_keys
install -d -o deploy -g deploy /srv/vrobot
# shellcheck disable=SC2016 # expanded as deploy
runuser -u deploy -- bash -euc '
    cd /srv/vrobot
    git clone -q https://github.com/kreuzlin/vrobot.git .
    git checkout -q -B main "$1"
    umask 077
    sed -e "s/^DEBUG=.*/DEBUG=false/" -e "s/^SITE_ADDRESS=.*/SITE_ADDRESS=:80/" \
        -e "s/^REDIRECT_ADDRESSES=.*/REDIRECT_ADDRESSES=:81/" \
        -e "s/^ALTCHA_HMAC_KEY=.*/ALTCHA_HMAC_KEY=rehearsal/" \
        -e "s/^SECRET_KEY=.*/SECRET_KEY=rehearsal-only/" .env.example > .env
    docker compose -f compose.prod.yaml up -d --quiet-pull
    (crontab -l 2>/dev/null; echo "* * * * * cd /srv/vrobot && scripts/auto-update.sh web 2>&1 | logger -t vrobot-update") | crontab -
' old "$commit"
for _ in $(seq 60); do curl -fsS -m 3 localhost/version && break; sleep 2; done
# shellcheck disable=SC2016 # expanded as deploy
runuser -u deploy -- bash -euc '
    cd /srv/vrobot
    docker compose -f compose.prod.yaml exec -T web python manage.py migrate --noinput | tail -1
    scripts/backup-db.sh
    cp -p "backups/vrobot-$(date +%F).dump" backups/vrobot-2026-12-20.dump
    ls -l backups'
