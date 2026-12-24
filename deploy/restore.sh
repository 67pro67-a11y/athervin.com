#!/usr/bin/env bash
# Checks or restores a backup.
#   restore.sh --test FILE   opens the backup into a separate test database, counts the records, then removes it
#   restore.sh FILE          replaces the live database and documents with the backup (asks first)
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this as root (or with sudo)."; exit 1; }
TEST=0; [ "${1:-}" = "--test" ] && { TEST=1; shift; }
FILE="${1:?Give the backup file, for example /var/backups/athervin/athervin-20270101-024000.tar.gpg}"
TMP=$(mktemp -d /var/backups/athervin/.restore.XXXXXX); trap 'rm -rf "$TMP"' EXIT
gpg --homedir "$TMP" --batch --quiet --pinentry-mode loopback --passphrase-file /etc/athervin-backup.key -d "$FILE" | tar -C "$TMP" -xf -
pg() { (cd /; runuser -u postgres -- "$@"); }
if [ "$TEST" = 1 ]; then
  pg dropdb --if-exists athervin_restore_test; pg createdb athervin_restore_test
  pg pg_restore --no-owner -d athervin_restore_test < "$TMP/database.dump"
  echo "This backup opens. It has $(pg psql -qtA athervin_restore_test -c 'select count(*) from core_client') clients, $(pg psql -qtA athervin_restore_test -c 'select count(*) from core_billdoc') invoices and $(find "$TMP/media" -type f | wc -l) files."
  pg dropdb athervin_restore_test
  exit
fi
read -rp "This replaces everything on the live website with $(basename "$FILE"). Type YES to go on: " SURE
[ "$SURE" = YES ] || { echo "Nothing was changed."; exit 1; }
/opt/athervin/deploy/backup.sh
systemctl stop athervin-web athervin-worker
pg dropdb athervin; pg createdb -O athervin athervin
pg pg_restore --no-owner --role=athervin -d athervin < "$TMP/database.dump"
mv /var/lib/athervin/media "/var/lib/athervin/media-before-restore-$(date +%s)"
cp -r "$TMP/media" /var/lib/athervin/media; chown -R athervin:athervin /var/lib/athervin/media; chmod -R u=rwX,go= /var/lib/athervin/media
systemctl start athervin-web athervin-worker
echo "Restored."
