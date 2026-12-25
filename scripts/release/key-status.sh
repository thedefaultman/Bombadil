#!/usr/bin/env bash
# How long the signing key still works. A signature from an expired subkey is refused by every computer, the signatures
# already made included, so the subkey has to be extended (with the master key, which the owner keeps) well before it ends.
#
#   scripts/release/key-status.sh [KEY_FILE [WARN_DAYS [FAIL_DAYS]]]
#
# KEY_FILE defaults to packaging/bombadil-keyring/signing-key.asc, WARN_DAYS to 120, FAIL_DAYS to 30. It says when the
# latest-ending signing subkey ends and exits 0 when that is more than WARN_DAYS away, 3 when it is within WARN_DAYS (a
# reminder, and a release still goes out), and 1 when it is within FAIL_DAYS or over, or when there is no usable
# signing subkey (a release does not go out). NOW (epoch seconds) is for the tests.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
file="${1:-$root/packaging/bombadil-keyring/signing-key.asc}"
warn="${2:-120}"
fail="${3:-30}"
now="${NOW:-$(date +%s)}"

[[ -s "$file" ]] || { echo "Error: there is no key file $file" >&2; exit 1; }
# With --show-keys nothing is imported: a throwaway home keeps it away from the person's own keys.
home="$(mktemp -d)"
trap 'gpgconf --homedir "$home" --kill gpg-agent 2>/dev/null || true; rm -rf "$home"' EXIT
chmod 700 "$home"
list="$(GNUPGHOME="$home" gpg --batch --show-keys --with-colons "$file" 2>/dev/null || true)"
# A subkey that can sign and is not revoked: its end, and 0 for one that never ends. The latest end wins.
end="$(awk -F: -v now="$now" '
  /^sub:/ && $12 ~ /s/ && $2 != "r" {
    e = ($7 == "") ? 4102444800 : $7        # no end: the year 2100
    if (e > best) best = e
  }
  END { print best + 0 }' <<<"$list")"
if [[ "$end" -eq 0 ]]; then
  echo "Error: $file holds no signing subkey that is not revoked" >&2
  exit 1
fi
days=$(( (end - now) / 86400 ))
date_of() { date -u -d "@$1" +%Y-%m-%d 2>/dev/null || date -u -r "$1" +%Y-%m-%d; }
if (( end <= now )); then
  echo "The signing key ended on $(date_of "$end"): every signature it made is refused. Extend it with the master key (docs/architecture/releases.md)."
  exit 1
elif (( days < fail )); then
  echo "The signing key ends on $(date_of "$end"), in $days days. A release needs it for longer: extend it with the master key (docs/architecture/releases.md)."
  exit 1
elif (( days < warn )); then
  echo "The signing key ends on $(date_of "$end"), in $days days. Extend it with the master key soon (docs/architecture/releases.md)."
  exit 3
fi
echo "The signing key works until $(date_of "$end"), $days days from now."
