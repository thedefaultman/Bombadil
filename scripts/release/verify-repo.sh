#!/usr/bin/env bash
# Checks a repository directory the way a computer will: every package and both databases have a signature, and
# every signature is a good one, made by a key in the keyring file (one of its primary keys, or a subkey of one) at a
# time when that key was valid and had not expired. It reads only what it is given and holds no key of its own.
#
#   scripts/release/verify-repo.sh REPO_DIR KEYRING_ASC
#
# KEYRING_ASC is the public key, as the bombadil-keyring package is made from it. Exit status 0 means all good.
set -euo pipefail

[[ $# == 2 ]] || { echo "usage: $0 REPO_DIR KEYRING_ASC" >&2; exit 2; }
repo="$(cd "$1" && pwd)"
asc="$2"
[[ -s "$asc" ]] || { echo "Error: no key file $asc" >&2; exit 2; }

work="$(mktemp -d)"
trap 'gpgconf --homedir "$work" --kill gpg-agent 2>/dev/null || true; rm -rf "$work"' EXIT
chmod 700 "$work"
export GNUPGHOME="$work"
gpg --batch --quiet --import "$asc" 2>/dev/null
primaries="$(gpg --batch --with-colons --list-keys 2>/dev/null | awk -F: '/^pub:/ { want = 1 } /^fpr:/ && want { print $10; want = 0 }')"
[[ -n "$primaries" ]] || { echo "Error: $asc holds no key" >&2; exit 2; }

n=0
bad=0
for f in "$repo"/*.pkg.tar.* "$repo"/bombadil.db.tar.* "$repo"/bombadil.files.tar.*; do
  [[ -e "$f" ]] || continue
  [[ "$f" == *.sig ]] && continue
  n=$((n + 1))
  name="$(basename "$f")"
  if [[ ! -s "$f.sig" ]]; then
    echo "NOT SIGNED  $name" >&2; bad=$((bad + 1)); continue
  fi
  status="$(gpg --batch --status-fd 1 --verify "$f.sig" "$f" 2>/dev/null || true)"
  # VALIDSIG <signing key> <date> <time> <expiry> ... <primary key>: good, and the key had not expired.
  signer="$(awk '$2 == "VALIDSIG" { print $NF }' <<<"$status")"
  if [[ -z "$signer" ]] || ! grep -qx "$signer" <<<"$primaries"; then
    echo "BAD SIGNATURE  $name ($(awk '$2 ~ /^(BADSIG|ERRSIG|EXPSIG|EXPKEYSIG|REVKEYSIG|NO_PUBKEY)$/ { print $2 }' <<<"$status" | head -n 1))" >&2
    bad=$((bad + 1)); continue
  fi
  if grep -q ' EXPKEYSIG \| REVKEYSIG \| EXPSIG ' <<<"$status"; then
    echo "KEY EXPIRED OR REVOKED  $name" >&2; bad=$((bad + 1)); continue
  fi
done

(( n > 0 )) || { echo "Error: $repo holds no package or database" >&2; exit 1; }
for db in bombadil.db bombadil.files; do
  [[ -e "$repo/$db" ]] || { echo "Error: $repo has no $db" >&2; bad=$((bad + 1)); }
done
(( bad == 0 )) || exit 1
echo "verified: $n files in $repo are signed by a key in $asc"
