#!/usr/bin/env bash
# Backs up the database and all client documents into one encrypted file. Runs every night by itself.
# Kept here for 14 days, and copied off this server when an rclone remote named "offsite" is set up.
set -euo pipefail
DIR=/var/backups/athervin; install -d -m 700 "$DIR"
OUT="$DIR/athervin-$(TZ=Asia/Kolkata date +%Y%m%d-%H%M%S).tar.gpg"
TMP=$(mktemp -d "$DIR/.tmp.XXXXXX"); trap 'rm -rf "$TMP"' EXIT
(cd /; runuser -u postgres -- pg_dump -Fc athervin) > "$TMP/database.dump"
cp /etc/athervin.env "$TMP/settings.env"
tar -C "$TMP" -cf - database.dump settings.env -C /var/lib/athervin media |
  gpg --homedir "$TMP" --batch --quiet --pinentry-mode loopback --passphrase-file /etc/athervin-backup.key --symmetric --cipher-algo AES256 -o "$TMP/out.gpg"
mv "$TMP/out.gpg" "$OUT"
find "$DIR" -name 'athervin-*.tar.gpg' -mtime +14 -delete
echo "Backup saved: $OUT ($(du -h "$OUT" | cut -f1))"
if command -v rclone >/dev/null && rclone listremotes 2>/dev/null | grep -qx 'offsite:'; then
  rclone copy "$OUT" offsite:athervin-backups && echo "Copied off this server."
else
  echo "NOT copied off this server yet: set up the outside copy (see docs/install-live.md)."
fi
