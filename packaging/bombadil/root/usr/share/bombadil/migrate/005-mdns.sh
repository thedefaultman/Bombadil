#!/usr/bin/env bash
# /etc/nsswitch.conf belongs to filesystem. Printers and scanners are reached by names ending in .local, which
# nss-mdns (installed the first time one is set up) resolves only once the hosts line asks it to. It goes in before
# resolve, or before dns, and only when the module is there.
set -euo pipefail

root="${BOMBADIL_ROOT:-}"; root="${root%/}"
file="$root/etc/nsswitch.conf"
[[ -f "$file" && -e "$root/usr/lib/libnss_mdns_minimal.so.2" ]] || { echo already; exit 0; }

# Nothing to add when a hosts line already asks mDNS, in whatever form the person chose.
if grep -Eq '^[[:space:]]*hosts:.*[[:space:]]mdns' "$file"; then
  echo already; exit 0
fi
grep -Eq '^[[:space:]]*hosts:' "$file" || { echo "no hosts line in $file"; exit 1; }

tmp="$(mktemp "$file.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
awk '
  /^[[:space:]]*hosts:/ {
    if (!sub(/[[:space:]]resolve([[:space:]]|$)/, " mdns_minimal [NOTFOUND=return]&") &&
        !sub(/[[:space:]]dns([[:space:]]|$)/, " mdns_minimal [NOTFOUND=return]&"))
      sub(/[[:space:]]*$/, " mdns_minimal [NOTFOUND=return]")
  }
  { print }
' "$file" > "$tmp"
chmod --reference="$file" "$tmp"
chown --reference="$file" "$tmp" 2>/dev/null || true
mv -f "$tmp" "$file"
echo changed
