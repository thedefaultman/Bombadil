#!/usr/bin/env bash
# Makes the key that signs Bombadil's packages and images. Run it once, on your own computer, with GnuPG
# installed (Linux, macOS, or WSL on Windows). Not in CI, and not on a machine other people use.
# On Windows use WSL and keep the folder in the Linux home (not under /mnt/c): Git Bash and the Windows drives
# cannot keep a folder private, so the script stops before it asks for anything.
#
#   scripts/release/make-signing-key.sh [DIR]          DIR defaults to ./bombadil-signing-key
#
# The key has two parts, so the power to sign can be handed to CI without handing over the key itself:
#   - a master key that can only certify (it says which subkeys are Bombadil's). It never leaves this computer.
#   - a signing subkey, which expires after two years. CI gets this one and nothing else.
# A machine trusts the master key (the bombadil-keyring package carries it), and so trusts what the subkey signs.
# When the subkey nears its end, the master key extends it, and a new bombadil-keyring carries the longer one.
# If the subkey leaks, the master key revokes it and a new subkey takes its place; the master key is not lost.
#
# What it writes to DIR (a folder only you can read):
#   bombadil-signing-public.asc               the public key. Safe to share. It goes into the repository.
#   github-secret-BOMBADIL_SIGNING_KEY.txt    one line: the signing subkey, the whole value of the GitHub secret
#   master-key-backup.asc.gpg                 the master key, locked with a passphrase you type. Keep it offline.
#   fingerprint.txt                           the master key's fingerprint
#
# Environment:
#   BOMBADIL_KEY_PASSPHRASE   the passphrase for the master key's backup, so a test can run without a keyboard.
#                             Do not set it yourself: type the passphrase when asked, so it is not in your history.
#   BOMBADIL_KEY_NAME         the name inside the key (default "Bombadil package signing")
#   BOMBADIL_KEY_SUBKEY_LIFE  how long the signing subkey lasts (default 2y)
set -euo pipefail

out="${1:-./bombadil-signing-key}"
name="${BOMBADIL_KEY_NAME:-Bombadil package signing}"
life="${BOMBADIL_KEY_SUBKEY_LIFE:-2y}"

command -v gpg >/dev/null || { echo "Error: gpg is not installed (Debian and Ubuntu: sudo apt install gnupg)" >&2; exit 1; }
command -v base64 >/dev/null || { echo "Error: base64 is not installed" >&2; exit 1; }
gpg_version="$(gpg --version | awk 'NR == 1 { print $3 }')"
case "$gpg_version" in
  2.[2-9]*|2.[1-9][0-9]*|[3-9].*) ;;
  *) echo "Error: this needs GnuPG 2.2 or newer, and found $gpg_version" >&2; exit 1 ;;
esac

if [[ -e "$out" ]]; then
  echo "Error: $out already exists. This makes a new key, and an old one is not to be overwritten: move it or pick another folder." >&2
  exit 1
fi

die() { echo "Error: $*" >&2; exit 1; }

# A key is only as private as the folder it is made in, so before anything is asked or made: can this computer keep
# a folder and a file private (700 and 600), where the secrets will be made and where they will be written? Git Bash
# on Windows cannot, and neither can a Windows drive seen from WSL (/mnt/c).
mode_of() { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1" 2>/dev/null; }
keeps_private() {   # DIR: true when a folder and a file made in DIR stay readable by the owner alone
  local dir="$1" probe ok=1
  probe="$(mktemp -d "$dir/.bombadil-probe.XXXXXX" 2>/dev/null)" || return 1
  if chmod 700 "$probe" 2>/dev/null && mkdir -m 700 "$probe/d" 2>/dev/null \
     && : > "$probe/f" && chmod 600 "$probe/f" 2>/dev/null \
     && [[ "$(mode_of "$probe")" == 700 && "$(mode_of "$probe/d")" == 700 && "$(mode_of "$probe/f")" == 600 ]]; then
    ok=0
  fi
  rm -rf "$probe"
  return "$ok"
}
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    die "this is Git Bash (or another Windows shell), which cannot keep a folder private, so nothing was made.
Run it in WSL instead: open PowerShell, type  wsl  and then, in the Linux shell, run it from the Linux home:
  bash make-signing-key.sh ~/bombadil-signing-key" ;;
esac
parent="$(dirname "$out")"
[[ -d "$parent" ]] || die "the folder $parent does not exist, so nothing was made"

# Everything secret is made in a folder that is gone when this ends, in a GnuPG home of its own, so the keys
# you already have are not read or touched.
work="$(mktemp -d)"
cleanup() {
  local h
  for h in "$work/home" "$work/check" "$work/verify"; do
    if [[ -d "$h" ]]; then GNUPGHOME="$h" gpgconf --kill gpg-agent >/dev/null 2>&1 || true; fi
  done
  rm -rf "$work"
}
trap cleanup EXIT
chmod 700 "$work" 2>/dev/null || true
keeps_private "$work" \
  || die "this computer's temporary folder ($work) cannot keep a folder private, so nothing was made.
That happens in Git Bash on Windows. Run it in WSL (open PowerShell, type  wsl) instead."
keeps_private "$parent" \
  || die "$parent cannot keep files private, so nothing was made. A Windows drive (/mnt/c in WSL) cannot.
Choose a folder in the Linux home, for example  ~/bombadil-signing-key"

passphrase="${BOMBADIL_KEY_PASSPHRASE:-}"
if [[ -z "$passphrase" ]]; then
  [[ -t 0 ]] || die "this asks for a passphrase and needs a terminal"
  echo "Choose a passphrase for the backup of the master key. You will need it only to extend or replace the signing subkey."
  echo "Keep it where you keep other passwords. Nothing shows as you type."
  read -r -s -p "Passphrase: " passphrase; echo
  read -r -s -p "Again: " again; echo
  [[ "$passphrase" == "$again" ]] || die "the two did not match, so nothing was made"
  unset again
fi
[[ ${#passphrase} -ge 12 ]] || die "the passphrase is under 12 characters, so nothing was made"

export GNUPGHOME="$work/home"
mkdir -m 700 "$GNUPGHOME"
echo "allow-loopback-pinentry" > "$GNUPGHOME/gpg-agent.conf"

# No passphrase on the working copy: it lives for seconds in a private folder. The master key's backup is locked below.
gpg --batch --quiet --passphrase '' --pinentry-mode loopback --quick-generate-key "$name" ed25519 cert never
fpr="$(gpg --batch --with-colons --list-keys "$name" | awk -F: '/^fpr:/ { print $10; exit }')"
[[ ${#fpr} -eq 40 ]] || { echo "Error: could not read the new key's fingerprint" >&2; exit 1; }
gpg --batch --quiet --passphrase '' --pinentry-mode loopback --quick-add-key "$fpr" ed25519 sign "$life"

mkdir -m 700 "$out"
out="$(cd "$out" && pwd)"
gpg --batch --yes --armor --export "$fpr" > "$out/bombadil-signing-public.asc"
printf '%s\n' "$fpr" > "$out/fingerprint.txt"
gpg --batch --armor --export-secret-subkeys "$fpr" | base64 | tr -d '\n' > "$out/github-secret-BOMBADIL_SIGNING_KEY.txt"
printf '\n' >> "$out/github-secret-BOMBADIL_SIGNING_KEY.txt"
gpg --batch --armor --export-secret-keys "$fpr" \
  | gpg --batch --quiet --symmetric --cipher-algo AES256 --pinentry-mode loopback --passphrase-fd 3 \
        --output "$out/master-key-backup.asc.gpg" 3<<<"$passphrase"
chmod 600 "$out"/*

# Check what was made, the way CI will use it: a fresh GnuPG home that holds only the secret to paste, which has
# to sign, with the public key verifying it, and which must not hold the master key.
check="$work/check"
mkdir -m 700 "$check"
echo "allow-loopback-pinentry" > "$check/gpg-agent.conf"
base64 -d "$out/github-secret-BOMBADIL_SIGNING_KEY.txt" | GNUPGHOME="$check" gpg --batch --quiet --import 2>/dev/null
secret_list="$(GNUPGHOME="$check" gpg --batch --with-colons --list-secret-keys)"
# In GnuPG's colon output a master key whose secret part is absent has "#" in field 15.
awk -F: '/^sec:/ { found = 1; if ($15 != "#") bad = 1 } END { exit !(found && !bad) }' <<<"$secret_list" \
  || { echo "Error: the secret to paste holds the master key's secret part. Nothing is to be pasted." >&2; exit 1; }
awk -F: '/^ssb:/ && $12 ~ /s/ { found = 1 } END { exit !found }' <<<"$secret_list" \
  || { echo "Error: the secret to paste holds no signing subkey" >&2; exit 1; }
printf 'Bombadil signing check\n' > "$work/data"
GNUPGHOME="$check" gpg --batch --quiet --local-user "$fpr" --detach-sign --output "$work/data.sig" "$work/data"
verify_home="$work/verify"
mkdir -m 700 "$verify_home"
GNUPGHOME="$verify_home" gpg --batch --quiet --import "$out/bombadil-signing-public.asc" 2>/dev/null
GNUPGHOME="$verify_home" gpg --batch --quiet --verify "$work/data.sig" "$work/data" 2>/dev/null \
  || { echo "Error: the public key does not verify what the subkey signed" >&2; exit 1; }
expires="$(GNUPGHOME="$verify_home" gpg --batch --with-colons --list-keys "$fpr" | awk -F: '/^sub:/ { print $7; exit }')"
expires_on="$(date -u -d "@$expires" +%Y-%m-%d 2>/dev/null || date -u -r "$expires" +%Y-%m-%d)"
unset passphrase

cat <<EOF

Done. The key's fingerprint is
  $fpr
The signing subkey works until $expires_on. Everything is in
  $out

What to do now:

1. Give CI the power to sign. In GitHub, open the repository's Settings, then Secrets and variables, then Actions,
   then New repository secret. Name it   BOMBADIL_SIGNING_KEY
   and paste the one line from
     $out/github-secret-BOMBADIL_SIGNING_KEY.txt
   Then delete that file: it is the power to sign, and GitHub now holds it.

2. Give the public key to the repository. It is not secret. Put the text of
     $out/bombadil-signing-public.asc
   into packaging/bombadil-keyring/signing-key.asc (or send it to whoever builds the keyring).

3. Keep master-key-backup.asc.gpg off the computer's main disk (a USB drive, a password manager's file storage),
   and keep its passphrase apart from it. Without the master key nobody can extend or replace the subkey, and every
   installed Bombadil would have to be given a new trusted key by hand. With it, nothing is ever lost.
EOF
