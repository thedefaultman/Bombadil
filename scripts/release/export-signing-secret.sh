#!/usr/bin/env bash
# Makes the value of the GitHub secret BOMBADIL_SIGNING_KEY again, from the backup of the master key, and puts it where the
# owner says without ever printing it. GitHub does not show a saved secret again, so this is how the secret is moved (into the
# environment "release", for one) or replaced (after the subkey was extended or replaced: docs/architecture/releases.md).
#
#   scripts/release/export-signing-secret.sh BACKUP                         to the clipboard (the default)
#   scripts/release/export-signing-secret.sh BACKUP --github OWNER/REPO [ENVIRONMENT]
#                                                                           straight into the secret of that repository's
#                                                                           environment (default release), with the GitHub CLI
#   scripts/release/export-signing-secret.sh BACKUP --file PATH             into a file only the owner can read
#
# BACKUP is master-key-backup.asc.gpg, the file scripts/release/make-signing-key.sh wrote. It asks for its passphrase, in the
# terminal, with nothing shown as it is typed. On Windows run it in WSL (open PowerShell, type  wsl -d bombadil  and
# keep the files in the Linux home), where the clipboard is Windows' own (clip.exe).
#
# What it does, in a GnuPG home of its own that is gone when it ends: opens the backup, takes the signing subkey out of the
# master key (the value holds the subkey and not the master key), and runs the check the release workflows run on the secret
# (scripts/release/ci-signing-key.sh: it is a key the repository trusts, it can sign, it does not end before the public key
# file says) before it gives the value to anything. A value that fails is thrown away.
#
# Environment: BOMBADIL_KEYRING_ASC is the public key file to check against (the repository's own by default), for the
# tests; BOMBADIL_KEY_PASSPHRASE is the passphrase, for the tests. Do not set it yourself, so it is not in your history.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
die() { echo "Error: $*" >&2; exit 1; }

backup="${1:-}"; shift || true
[[ -n "$backup" && "$backup" != -* ]] || die "usage: $0 BACKUP [--github OWNER/REPO [ENVIRONMENT] | --file PATH]"
[[ -r "$backup" ]] || die "$backup cannot be read: it is master-key-backup.asc.gpg, from the folder make-signing-key.sh made"

sink=clipboard; repo=""; environment=release; dest=""
while (( $# )); do
  case "$1" in
    --github) sink=github; repo="${2:-}"; [[ "$repo" == */* ]] || die "--github needs OWNER/REPO"
              shift 2
              if [[ "${1:-}" != "" && "${1:-}" != --* ]]; then environment="$1"; shift; fi ;;
    --file)   sink="file"; dest="${2:-}"; [[ -n "$dest" ]] || die "--file needs a path"; shift 2 ;;
    *) die "unknown argument $1" ;;
  esac
done

command -v gpg >/dev/null || die "gpg is not installed (Debian and Ubuntu: sudo apt install gnupg)"
command -v base64 >/dev/null || die "base64 is not installed"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) die "this is Git Bash (or another Windows shell), which cannot keep a folder private. Open PowerShell, type  wsl -d bombadil  and run it there." ;;
esac
if [[ "$sink" == file ]]; then
  [[ ! -e "$dest" ]] || die "$dest exists already, and is not overwritten"
  [[ -d "$(dirname "$dest")" ]] || die "the folder of $dest does not exist"
fi
if [[ "$sink" == github ]]; then
  command -v gh >/dev/null || die "the GitHub CLI (gh) is not installed here: use the clipboard, which is the default, and paste the value into the page of the environment"
fi
clipboard_command() {   # the first program that can put text on the clipboard of this computer
  local c
  for c in clip.exe pbcopy wl-copy; do command -v "$c" >/dev/null && { echo "$c"; return 0; }; done
  command -v xclip >/dev/null && { echo "xclip -selection clipboard"; return 0; }
  command -v xsel >/dev/null && { echo "xsel --clipboard --input"; return 0; }
  return 1
}
clip=""
if [[ "$sink" == clipboard ]]; then
  clip="$(clipboard_command)" || die "this computer has no program that fills the clipboard (clip.exe in WSL, pbcopy, wl-copy, xclip or xsel). Use --file, or --github OWNER/REPO"
fi

work="$(mktemp -d)"
cleanup() {
  [[ -d "$work/home" ]] && GNUPGHOME="$work/home" gpgconf --kill gpg-agent >/dev/null 2>&1 || true
  [[ -d "$work/ci" ]] && GNUPGHOME="$work/ci" gpgconf --kill gpg-agent >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT
chmod 700 "$work"
export GNUPGHOME="$work/home"
mkdir -m 700 "$GNUPGHOME"
echo "allow-loopback-pinentry" > "$GNUPGHOME/gpg-agent.conf"
# The home is made, and the agent started, before the two gpg of the pipe below use it at once: two that meet an empty home
# race to make its files, and one of them then reads a half-written keybox ("Invalid packet").
gpg --batch --quiet --list-keys >/dev/null 2>&1 || true
gpgconf --launch gpg-agent >/dev/null 2>&1 || true

# The backup holds the master key, locked with the passphrase. Typed at the terminal (gpg asks, and shows nothing). What gpg says
# goes to a file in the private folder, and is shown only when the backup does not open.
echo "Opening the backup. It asks for its passphrase; nothing shows as you type." >&2
opened=0
if [[ -n "${BOMBADIL_KEY_PASSPHRASE:-}" ]]; then
  gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt "$backup" 3<<<"$BOMBADIL_KEY_PASSPHRASE" 2>"$work/gpg.err" \
    | gpg --batch --quiet --import 2>>"$work/gpg.err" && opened=1
else
  [[ -t 0 ]] || die "this asks for a passphrase and needs a terminal"
  gpg --quiet --pinentry-mode loopback --decrypt "$backup" 2>"$work/gpg.err" </dev/tty \
    | gpg --batch --quiet --import 2>>"$work/gpg.err" && opened=1
fi
(( opened )) || die "the backup did not open (is the passphrase right, and is this the backup file?). Nothing was done.
$(tail -n 3 "$work/gpg.err")"
secret_keys="$(gpg --batch --with-colons --list-secret-keys)"
fpr="$(awk -F: '/^sec:/ { want = 1; next } /^fpr:/ && want { print $10; exit }' <<<"$secret_keys")"
[[ -n "$fpr" ]] || die "the backup holds no secret key"
[[ "$(grep -c '^sec:' <<<"$secret_keys")" == 1 ]] || die "the backup holds more than one key, and this is made for the master key of scripts/release/make-signing-key.sh"

# The value is the signing subkey and not the master key, in base64, in one line: what make-signing-key.sh wrote.
value="$(gpg --batch --armor --export-secret-subkeys "$fpr" | base64 | tr -d '\n')"
[[ -n "$value" ]] || die "the backup holds no signing subkey"

# The check of the release workflows, on this value, before it goes anywhere.
SIGNING_KEY="$value" "$here/ci-signing-key.sh" "$work/ci" >/dev/null \
  || die "the value did not pass the check the workflows run on the secret (above). Nothing was done."

case "$sink" in
  clipboard)
    printf '%s' "$value" | $clip
    echo "The value of BOMBADIL_SIGNING_KEY is on the clipboard: paste it into the secret (GitHub, the repository's Settings, Environments, the environment, Add environment secret, name BOMBADIL_SIGNING_KEY)." >&2
    if [[ -t 0 ]]; then
      read -r -p "Press Enter when it is saved, and the clipboard is cleared: " _ || true
      $clip < /dev/null || true
      echo "Cleared." >&2
    else
      echo "The clipboard is still filled: clear it when you have pasted it." >&2
    fi ;;
  github)
    printf '%s' "$value" | gh secret set BOMBADIL_SIGNING_KEY --repo "$repo" --env "$environment" \
      || die "gh could not set the secret of $repo, environment $environment (is gh signed in, and does the environment exist?)"
    echo "Set BOMBADIL_SIGNING_KEY in the environment $environment of $repo." >&2 ;;
  file)
    ( umask 077; printf '%s\n' "$value" > "$dest" )
    echo "Written to $dest, for you alone. Delete it when the secret is saved." >&2 ;;
esac
unset value
