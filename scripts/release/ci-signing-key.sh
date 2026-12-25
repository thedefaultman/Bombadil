#!/usr/bin/env bash
# Takes the signing key a workflow was given and makes sure it is the key the repository trusts, before anything is signed
# with it. Both release workflows (Packages and Image) run this, so that what they check is the same:
#
#   SIGNING_KEY=... scripts/release/ci-signing-key.sh GNUPGHOME
#
# SIGNING_KEY is the secret BOMBADIL_SIGNING_KEY: the signing subkey, exported and in base64 (scripts/release/make-signing-key.sh
# makes it). GNUPGHOME is a folder this makes, private to the user, and imports the key into; the workflow removes it when the
# job ends. On stdout, one line, BOMBADIL_SIGN_KEY=<the key's fingerprint>, for $GITHUB_ENV. Everything else goes to stderr and
# to the job's summary. It stops, with a line that says what is wrong, when:
#   - the secret is empty or is not a key, or holds the master key (the secret is to hold the signing subkey only);
#   - its key is none of the keys in packaging/bombadil-keyring/signing-key.asc, or its signing subkey is not one that file
#     lists (a key that was replaced, or a secret that was made for another repository);
#   - its signing subkey has ended, or ends before the end the public key says: the owner extended the subkey and published the
#     new public key but did not replace the secret, so that the next signature would be refused by every computer;
#   - a file signed with it does not verify against the repository's public key;
#   - the signing key ends within 30 days or has ended (scripts/release/key-status.sh); within 120 days it is a warning.
# BOMBADIL_KEYRING_ASC (the public key file) and NOW (epoch seconds) are for the tests.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
asc="${BOMBADIL_KEYRING_ASC:-$root/packaging/bombadil-keyring/signing-key.asc}"
now="${NOW:-$(date +%s)}"
home="${1:?usage: SIGNING_KEY=... $0 GNUPGHOME}"

say() { echo "$*" >&2; [[ -z "${GITHUB_STEP_SUMMARY:-}" ]] || echo "$*" >> "$GITHUB_STEP_SUMMARY"; }
fail() { if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::error::$*" >&2; else echo "Error: $*" >&2; fi; exit 1; }

[[ -n "${SIGNING_KEY:-}" ]] || fail "The secret BOMBADIL_SIGNING_KEY is empty or not set: a release is signed with the owner's key (scripts/release/make-signing-key.sh makes it)."
[[ -s "$asc" ]] || fail "There is no $asc: the repository does not say which key to trust."

mkdir -p "$home"; chmod 700 "$home"
export GNUPGHOME="$home"
printf '%s' "$SIGNING_KEY" | base64 -d 2>/dev/null | gpg --batch --quiet --import 2>/dev/null \
  || fail "The secret BOMBADIL_SIGNING_KEY is not a key (it is the base64 text that scripts/release/make-signing-key.sh wrote)."
secret="$(gpg --batch --with-colons --list-secret-keys)"

# The primary fingerprints of a key file, and its subkeys: fingerprint, end ("" never), capabilities.
primaries_of() { awk -F: '/^(pub|sec):/ { want = 1; next } /^fpr:/ && want { print $10; want = 0 }'; }
subkeys_of() { awk -F: '/^(sub|ssb):/ { want = 1; end = $7; cap = $12; next } /^fpr:/ && want { print $10, (end == "" ? "never" : end), cap; want = 0 }'; }

fpr="$(primaries_of <<<"$secret" | head -n 1)"
[[ -n "$fpr" ]] || fail "The secret BOMBADIL_SIGNING_KEY holds no key."
# (In GnuPG's colon listing a master key whose secret part is not there has "#" in field 15.)
awk -F: '/^sec:/ { n++; if ($15 != "#") bad = 1 } END { exit !(n == 1 && !bad) }' <<<"$secret" \
  || fail "The secret holds the master key. It is to hold the signing subkey only (scripts/release/make-signing-key.sh makes it so)."

pub="$(gpg --batch --show-keys --with-colons "$asc" 2>/dev/null)"
grep -qx "$fpr" <<<"$(primaries_of <<<"$pub")" \
  || fail "The secret BOMBADIL_SIGNING_KEY is a key of $fpr, and that is none of the keys in ${asc#"$root"/}."

# The signing subkeys of the secret: each is one the public file lists, and none has ended or ends before what the file says.
found=0
while read -r sub end cap; do
  [[ "$cap" == *[sS]* ]] || continue
  found=1
  line="$(subkeys_of <<<"$pub" | awk -v f="$sub" '$1 == f')"
  [[ -n "$line" ]] || fail "The signing subkey $sub of the secret is not in ${asc#"$root"/}: the file lists other subkeys (was the key replaced, or the secret made again?)."
  pub_end="$(awk '{ print $2 }' <<<"$line")"
  if [[ "$end" != never ]] && (( end <= now )); then
    fail "The signing subkey $sub in the secret ended on $(date -u -d "@$end" +%Y-%m-%d 2>/dev/null || echo "$end"): export the subkey again from the master key and replace the secret (docs/architecture/releases.md, \"When the key changes\")."
  fi
  if [[ "$end" != never ]] && { [[ "$pub_end" == never ]] || (( end < pub_end )); }; then
    fail "The signing subkey $sub in the secret ends before the end the public key file says: the subkey was extended and the secret was not replaced. Export it again with gpg --export-secret-subkeys and replace the secret BOMBADIL_SIGNING_KEY (docs/architecture/releases.md, \"When the key changes\")."
  fi
done < <(subkeys_of <<<"$secret")
(( found )) || fail "The secret holds no signing subkey."

# A file signed with the secret verifies against the repository's public key, as every computer will check it.
probe="$(mktemp -d)"; chmod 700 "$probe"
trap 'rm -rf "$probe"' EXIT
echo ok > "$probe/probe"
gpg --batch --quiet --local-user "$fpr" --detach-sign --output "$probe/probe.sig" "$probe/probe" 2>/dev/null \
  || fail "The secret's key cannot sign."
check="$(mktemp -d)"; chmod 700 "$check"
GNUPGHOME="$check" gpg --batch --quiet --import "$asc" 2>/dev/null
if ! GNUPGHOME="$check" gpg --batch --quiet --verify "$probe/probe.sig" "$probe/probe" 2>/dev/null; then
  gpgconf --homedir "$check" --kill gpg-agent 2>/dev/null || true; rm -rf "$check"
  fail "A signature made with the secret does not verify against ${asc#"$root"/}."
fi
gpgconf --homedir "$check" --kill gpg-agent 2>/dev/null || true; rm -rf "$check"
say "The signing key $fpr signs, and the repository's key verifies it."

status=0; msg="$("$root/scripts/release/key-status.sh" "$asc")" || status=$?
say "$msg"
if [[ $status == 3 ]]; then
  [[ -z "${GITHUB_ACTIONS:-}" ]] || echo "::warning::$msg" >&2
elif [[ $status != 0 ]]; then
  fail "$msg"
fi
echo "BOMBADIL_SIGN_KEY=$fpr"
