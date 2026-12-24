#!/usr/bin/env bash
# Puts the newest version from GitHub live:   /opt/athervin/deploy/update.sh
# Goes back to the version before:            /opt/athervin/deploy/update.sh --undo
# Your data is backed up first. If the new version does not start, the old one comes back by itself.
set -euo pipefail
main() {
  REPO=/opt/athervin; LAST=/var/lib/athervin-previous-version
  [ "$(id -u)" = 0 ] || { echo "Run this as root (or with sudo)."; exit 1; }
  NOW=$(git -C "$REPO" rev-parse HEAD)
  if [ "${1:-}" = "--undo" ]; then
    [ -f "$LAST" ] || { echo "No previous version saved."; exit 1; }
    git -C "$REPO" reset -q --hard "$(cat "$LAST")"
    apply && rm -f "$LAST" && echo "Went back to: $(version)"
    return
  fi
  "$REPO/deploy/backup.sh"
  git -C "$REPO" pull -q --ff-only
  if [ "$(git -C "$REPO" rev-parse HEAD)" = "$NOW" ]; then echo "Already up to date: $(version)"; return; fi
  echo "$NOW" > "$LAST"
  if apply; then echo "Website updated to: $(version)"; else
    echo "The new version did not start. Putting the old one back."
    git -C "$REPO" reset -q --hard "$NOW"; rm -f "$LAST"
    apply && echo "The old version is live again: $(version)"; exit 1
  fi
}
version() { git -C "$REPO" log -1 --format='%h %s (%ad)' --date=short; }
apply() {
  /opt/athervin-venv/bin/pip install -q --disable-pip-version-check -r "$REPO/server/requirements.txt" || return 1
  install -m 755 "$REPO/deploy/athervin" /usr/local/bin/athervin
  athervin migrate -v 0 && athervin load_catalogue >/dev/null && athervin collectstatic --noinput -v 0 || return 1
  cp "$REPO"/deploy/athervin-*.service "$REPO"/deploy/athervin-*.timer /etc/systemd/system/
  systemctl daemon-reload
  systemctl restart athervin-web athervin-worker || return 1
  HOST=$(. /etc/athervin.env; echo "${ALLOWED_HOSTS%%,*}")
  for _ in $(seq 15); do
    # the page itself is checked too, not only that the server answers
    PAGE=$(curl -fs -m 10 -H "Host: $HOST" http://127.0.0.1:8001/ 2>/dev/null || true)
    [[ "$PAGE" == *'id="ath"'* ]] && return 0
    sleep 1
  done
  return 1
}
main "$@"; exit
