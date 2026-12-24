#!/usr/bin/env bash
# Installs the live website on Ubuntu 24.04. Safe to run again: it keeps your data, settings and passwords.
#   /opt/athervin/deploy/install.sh                 test address, staging.athervin.com
#   /opt/athervin/deploy/install.sh athervin.com    main address, when you go live
set -euo pipefail
DOMAIN="${1:-staging.athervin.com}"
REPO=/opt/athervin; VENV=/opt/athervin-venv; ENV=/etc/athervin.env; DATA=/var/lib/athervin
step() { printf '\n== %s\n' "$*"; }
[ "$(id -u)" = 0 ] || { echo "Run this as root (or with sudo)."; exit 1; }
[ -f "$REPO/server/manage.py" ] || { echo "The code must be in $REPO first. See step 5 of docs/install-live.md."; exit 1; }
[[ "$DOMAIN" =~ ^[a-z0-9.-]+$ ]] || { echo "That is not a valid address: $DOMAIN"; exit 1; }
NAMES="$DOMAIN"; [ "$DOMAIN" = athervin.com ] && NAMES="athervin.com www.athervin.com"

step "1 of 7: Installing programs (a few minutes the first time)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv postgresql nginx certbot python3-certbot-nginx gnupg openssl ufw unattended-upgrades >/dev/null

step "2 of 7: Firewall"
ufw allow OpenSSH >/dev/null; ufw allow 'Nginx Full' >/dev/null; ufw --force enable >/dev/null; echo "Only SSH and web traffic are allowed."

step "3 of 7: Settings and passwords"
id athervin >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin athervin
install -d -o athervin -g athervin -m 700 "$DATA" "$DATA/media"
install -d -m 755 /var/www/athervin-static
if [ ! -f "$ENV" ]; then
  echo "The website sends email from a mailbox you created in hPanel > Emails."
  read -rp "Mailbox address [noreply@athervin.com]: " MAILBOX; MAILBOX="${MAILBOX:-noreply@athervin.com}"
  while :; do
    read -rsp "Password of that mailbox (nothing shows while you type): " MAILPW; echo
    case "$MAILPW" in "") echo "Please type the password." ;; *"'"*|*'\'*) echo "This password has a ' or \\ in it. Change it in hPanel to one without them." ;; *) break ;; esac
  done
  umask 077
  cat > "$ENV" <<EOF
SECRET_KEY='$(openssl rand -hex 32)'
DB_PASSWORD='$(openssl rand -hex 24)'
ALLOWED_HOSTS='$DOMAIN'
SITE_URL='https://$DOMAIN'
MEDIA_ROOT='$DATA/media'
STATIC_ROOT='/var/www/athervin-static'
EMAIL_HOST='smtp.hostinger.com'
EMAIL_PORT='465'
EMAIL_HOST_USER='$MAILBOX'
EMAIL_HOST_PASSWORD='$MAILPW'
DEFAULT_FROM_EMAIL='Athervin <$MAILBOX>'
HSTS_SECONDS='86400'
EOF
  umask 022
fi
chmod 600 "$ENV"
[ -f /etc/athervin-backup.key ] || (umask 077; openssl rand -base64 30 > /etc/athervin-backup.key)
# add this address to the ones the site answers to, and use it in emailed links
set -a; . "$ENV"; set +a
for n in $NAMES; do case ",$ALLOWED_HOSTS," in *",$n,"*) ;; *) ALLOWED_HOSTS="$ALLOWED_HOSTS,$n" ;; esac; done
sed -i "s|^ALLOWED_HOSTS=.*|ALLOWED_HOSTS='$ALLOWED_HOSTS'|; s|^SITE_URL=.*|SITE_URL='https://$DOMAIN'|" "$ENV"

step "4 of 7: Database"
systemctl enable --now postgresql >/dev/null 2>&1 || true
pg() { (cd /; runuser -u postgres -- psql -v ON_ERROR_STOP=1 -qtA "$@"); }
[ "$(pg -c "select 1 from pg_roles where rolname='athervin'")" = 1 ] || pg -c "create role athervin login"
pg <<< "alter role athervin password '$DB_PASSWORD'"
[ "$(pg -c "select 1 from pg_database where datname='athervin'")" = 1 ] || pg -c "create database athervin owner athervin"

step "5 of 7: Website code"
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --disable-pip-version-check -r "$REPO/server/requirements.txt"
install -m 755 "$REPO/deploy/athervin" /usr/local/bin/athervin
athervin migrate -v 0
athervin load_catalogue
chown -R athervin:athervin /var/www/athervin-static
athervin collectstatic --noinput -v 0
chmod -R a+rX /var/www/athervin-static

step "6 of 7: Web server and background work"
cp "$REPO"/deploy/athervin-*.service "$REPO"/deploy/athervin-*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q athervin-web athervin-worker athervin-backup.timer
systemctl restart athervin-web athervin-worker athervin-backup.timer
# files from the earlier preview-only guide would answer to the same address
rm -f /etc/nginx/sites-enabled/default /etc/nginx/sites-enabled/athervin /etc/nginx/sites-enabled/athervin-staging
SITE="/etc/nginx/sites-available/live-$DOMAIN"
[ -f "$SITE" ] || sed "s/DOMAINS/$NAMES/" "$REPO/deploy/nginx.conf" > "$SITE"
ln -sf "$SITE" "/etc/nginx/sites-enabled/live-$DOMAIN"
nginx -t -q || { echo "The web server settings have a problem, shown above. Nothing was switched on."; exit 1; }
systemctl reload nginx
HTTPS=1
if ! grep -q "listen 443" "$SITE"; then
  read -rp "Your email, for https certificate notices: " CERTMAIL
  D=(); for n in $NAMES; do D+=(-d "$n"); done
  certbot --nginx --non-interactive --agree-tos --redirect -m "$CERTMAIL" "${D[@]}" || HTTPS=0
fi

step "7 of 7: Your login"
if [ -z "$(cd /; runuser -u postgres -- psql -qtA athervin -c "select 1 from core_user where role='partner' and not sample limit 1")" ]; then
  for try in 1 2 3 4 5; do
    athervin create_partner && break
    [ "$try" = 5 ] && { echo "No login was made. Run this script again when you are ready."; exit 1; }
    echo "Let's try that again."
  done
fi

for _ in 1 2 3 4 5 6 7 8 9 10; do curl -fs -H "Host: $DOMAIN" http://127.0.0.1:8001/healthz >/dev/null && OK=1 && break; sleep 1; done
echo
[ "${OK:-0}" = 1 ] || { echo "The website did not start. See why with:  journalctl -u athervin-web -n 50"; exit 1; }
if [ "$HTTPS" = 0 ]; then
  echo "The website is installed, but https could not be turned on. The address $DOMAIN must point to this server first."
  echo "Check the DNS in hPanel, wait 30 minutes, and run this script again. Logging in works only over https."
  exit 1
fi
echo "Done. Your website is live at https://$DOMAIN"
echo "Admin login:      https://$DOMAIN/#admin"
echo
echo "Write down this backup key and keep it OFF this server. Without it a backup cannot be opened:"
echo "  $(cat /etc/athervin-backup.key)"
