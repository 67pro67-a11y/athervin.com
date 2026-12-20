#!/usr/bin/env bash
# Update the live website from GitHub. Run on the server:  sudo /opt/athervin/deploy/update.sh
# Keeps the previous version so it can be restored with:  sudo /opt/athervin/deploy/update.sh --undo
set -euo pipefail

REPO=/opt/athervin
SITE=/var/www/athervin

if [ "${1:-}" = "--undo" ]; then
  if [ ! -f "$SITE/index.previous.html" ]; then echo "No previous version saved."; exit 1; fi
  cp "$SITE/index.previous.html" "$SITE/index.html"
  echo "Restored the previous version."
  exit 0
fi

git -C "$REPO" pull --ff-only
mkdir -p "$SITE"
[ -f "$SITE/index.html" ] && cp "$SITE/index.html" "$SITE/index.previous.html"
cp "$REPO/index.html" "$SITE/index.html"
chown -R www-data:www-data "$SITE"
echo "Website updated to: $(git -C "$REPO" log -1 --format='%h %s (%ad)' --date=short)"
