#!/usr/bin/env bash
# A signing key for a build that is not a release: a test image, the laptop VM, a fork's first build. It is made
# once, in a folder of its own, and every build after it signs with the same key, so a test machine that trusted it
# can take a package the next build signs. Nothing trusts it but the images that were built with it, and a release
# build refuses it (scripts/build-package.sh, BOMBADIL_RELEASE).
#
#   scripts/release/dev-key.sh DIR       prints the key's fingerprint; DIR/gnupg is the GnuPG home, DIR/public.asc the public key
set -euo pipefail

dir="${1:?usage: dev-key.sh DIR}"
mkdir -p "$dir"
dir="$(cd "$dir" && pwd)"
home="$dir/gnupg"

if [[ -s "$dir/fingerprint" && -s "$dir/public.asc" && -d "$home" ]]; then
  cat "$dir/fingerprint"
  exit 0
fi

# Anything half-made by an earlier run that stopped is thrown away: it is a test key, and it costs a second.
rm -rf "$home" "$dir/fingerprint" "$dir/public.asc"
mkdir -m 700 "$home"
export GNUPGHOME="$home"
# gpg-agent talks over a socket in this folder, and a socket path has a limit of about 100 characters.
(( ${#home} < 80 )) || { echo "Error: $home is too long for GnuPG's agent socket; pick a shorter DIR" >&2; exit 1; }
echo "allow-loopback-pinentry" > "$home/gpg-agent.conf"
gpg --batch --quiet --passphrase '' --pinentry-mode loopback \
    --quick-generate-key "Bombadil development key (not for release)" ed25519 cert,sign never 2>/dev/null
fpr="$(gpg --batch --with-colons --list-keys 2>/dev/null | awk -F: '/^fpr:/ { print $10; exit }')"
[[ ${#fpr} -eq 40 ]] || { echo "Error: could not read the development key's fingerprint" >&2; exit 1; }
gpg --batch --armor --export "$fpr" > "$dir/public.asc"
gpgconf --kill gpg-agent 2>/dev/null || true
printf '%s\n' "$fpr" > "$dir/fingerprint"
printf '%s\n' "$fpr"
