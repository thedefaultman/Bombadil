#!/usr/bin/env bash
# Undo for your own files takes two restore points of /home a turn, so the 30 the installer kept would be 15 turns:
# keep 60. Only the installer's own setting is changed, never a limit someone chose.
set -euo pipefail

root="${BOMBADIL_ROOT:-}"; root="${root%/}"
file="$root/etc/snapper/configs/home"
[[ -f "$file" ]] || { echo already; exit 0; }

if ! grep -qx 'NUMBER_LIMIT="30"' "$file" || ! grep -qx 'TIMELINE_CREATE="no"' "$file"; then
  echo already; exit 0
fi

tmp="$(mktemp "$file.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
sed 's|^NUMBER_LIMIT="30"$|NUMBER_LIMIT="60"|' "$file" > "$tmp"
chmod --reference="$file" "$tmp"
chown --reference="$file" "$tmp" 2>/dev/null || true
mv -f "$tmp" "$file"
echo changed
