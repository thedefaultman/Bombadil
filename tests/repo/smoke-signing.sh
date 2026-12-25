#!/usr/bin/env bash
# The VM smoke test's checks of a signed image, run against real pacman and a real signed repository, with no VM. The checks are
# functions of packaging/bombadil/root/usr/bin/bombadil-smoke (the package-* checks of the repository file, the keyring, the signed
# copy on the image and the refusal of what is not signed); this builds a repository the way a test image's is built, puts a machine
# in the state the image leaves (the keyring package installed and its keys loaded, the repository file in place, the signed copy
# on the disk), runs those functions on it and wants them to pass, then breaks the machine in the ways they are for, one at a
# time, and wants each of them to fail. What only a booted image can show (the stick's pacman-init.service, the installer's
# pacman-key --populate, the host serving an update) is left to scripts/test-vm.sh.
#
#   tests/repo/smoke-signing.sh
#
# Like tests/repo/e2e.sh it installs packages into the root of the machine it runs on, so it runs only in a throwaway Arch
# container, with the tools tests/repo/run.sh installs for e2e.sh (fakeroot, binutils, git and python):
#   docker run --rm -v "$PWD":/src -w /src archlinux:base bash -c \
#     'pacman -Syu --noconfirm --needed fakeroot binutils git python >/dev/null && /src/tests/repo/smoke-signing.sh'
# About a quarter of a minute without the install of the tools. It exits 0 when every line is "ok".
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
smoke="$root/packaging/bombadil/root/usr/bin/bombadil-smoke"
[[ -e /.dockerenv || -e /run/.containerenv || -n "${BOMBADIL_E2E_THROWAWAY:-}" ]] \
  || { echo "tests/repo/smoke-signing.sh installs packages into the root of the machine it runs on; run it in a throwaway container" >&2; exit 2; }
[[ $EUID -eq 0 ]] || { echo "tests/repo/smoke-signing.sh must run as root, in a container" >&2; exit 2; }

T="$(mktemp -d)"; chmod 755 "$T"   # the build user reads the work folders under it
fails=0; passes=0
git config --global --add safe.directory "$root" 2>/dev/null || true

ok()  { passes=$((passes + 1)); echo "ok - $1"; }
nok() { fails=$((fails + 1)); echo "not ok - $1"; [[ -z "${2:-}" ]] || printf '    %s\n' "${2//$'\n'/$'\n    '}"; }
passes_on_the_machine() {  # passes_on_the_machine NAME FUNCTION: the smoke's own function, as the image would run it
  local out
  if out="$("${@:2}" 2>&1)"; then ok "$1"; else nok "$1" "$out"; fi
}
# A break, and what the check does with it: APPLY changes the machine, the check has to fail, RESTORE puts it back.
fails_when() {  # fails_when "WHAT IS BROKEN" FUNCTION APPLY RESTORE
  local what="$1" fn="$2" apply="$3" restore="$4" out rc
  eval "$apply"
  out="$($fn 2>&1)"; rc=$?
  eval "$restore"
  if (( rc != 0 )); then ok "$fn fails when $what"; else nok "$fn passes when $what" "$out"; fi
}

# -- the machine ---------------------------------------------------------------------------------------------------------
if ! grep -q '^sec' < <(gpg --homedir /etc/pacman.d/gnupg --list-secret-keys 2>/dev/null); then
  { pacman-key --init && pacman-key --populate archlinux; } >/dev/null 2>&1 \
    || { echo "BAIL OUT: pacman's keyring could not be made"; exit 1; }
fi
export BOMBADIL_DEV_KEY_DIR="$T/key"
"$root/scripts/release/dev-key.sh" "$T/key" >/dev/null
K1="$(cat "$T/key/fingerprint")"
# A test image's repository: signed with the development key, the VM's host first in its repository file, no address for releases.
env BOMBADIL_DEV_SERVER=1 BOMBADIL_PKGREL=1 BOMBADIL_COMMIT=smoke SOURCE_DATE_EPOCH=1796000000 WORK="$T/work" \
  "$root/scripts/build-package.sh" "$T/repo" >"$T/build.log" 2>&1 || { cat "$T/build.log" >&2; echo "BAIL OUT: the build failed"; exit 1; }
# What the image has once it is installed: the keyring package (whose scriptlet loads its keys), the package, and the copy.
mkdir "$T/boot"; cp "$T"/repo/*.pkg.tar.zst "$T/boot/"   # without their .sig: the key is not in the keyring yet
{ pacman -U --noconfirm -dd "$T"/boot/bombadil-keyring-*.pkg.tar.zst \
  && pacman -U --noconfirm -dd "$T"/boot/bombadil-[0-9]*.pkg.tar.zst; } >"$T/install.log" 2>&1 \
  || { cat "$T/install.log" >&2; echo "BAIL OUT: the packages did not install"; exit 1; }
mkdir -p /var/lib/bombadil; rm -rf /var/lib/bombadil/repo; cp -a "$T/repo" /var/lib/bombadil/repo
echo "# the development key is $K1"

# -- the smoke's functions -----------------------------------------------------------------------------------------------
wanted=(repo_has_its_servers repo_requires_signatures channel_answers owned_by_bombadil owned_by_keyring keyring_owns_its_files
        keyring_complete keyring_is_loaded signed_copy_verifies scratch_pac scratch_repo refusals unsigned_is_refused)
python3 - "$smoke" "${wanted[@]}" >"$T/smoke-functions.sh" <<'PY' || { echo "BAIL OUT: could not read the smoke test's functions"; exit 1; }
import re, sys

lines = open(sys.argv[1]).read().splitlines()
for name in sys.argv[2:]:
    for i, line in enumerate(lines):
        m = re.match(rf"^(\s*){re.escape(name)}\(\) \{{", line)
        if not m:
            continue
        if line.rstrip().endswith("}"):
            print(line)
        else:
            end = next(j for j in range(i + 1, len(lines)) if lines[j] == f"{m.group(1)}}}")
            print("\n".join(lines[i : end + 1]))
        break
    else:
        sys.exit(f"no function {name}")
for var in ("keyring_dir", "scratch"):
    print(next(ln for ln in lines if ln.startswith(f"{var}=")))
PY
# shellcheck source=/dev/null
. "$T/smoke-functions.sh"
: "${scratch:?the scratch folder of the smoke test was not read}"

# -- a machine that is what a signed test image is ---------------------------------------------------------------------------
passes_on_the_machine "the repository file lists the host of the VM first and the copy on the image last" repo_has_its_servers
passes_on_the_machine "pacman requires a signature on every package and on the database" repo_requires_signatures
passes_on_the_machine "bombadil-channel names no server, as the build says" channel_answers
passes_on_the_machine "the channel file is the package's" owned_by_bombadil /etc/pacman.d/bombadil-channel
passes_on_the_machine "the keyring package owns its three files" keyring_owns_its_files
passes_on_the_machine "none of the keyring package's files is missing" keyring_complete
passes_on_the_machine "the keys of the keyring are in pacman's keyring, with full validity" keyring_is_loaded
passes_on_the_machine "the signed copy on the image verifies against pacman's keyring" signed_copy_verifies
passes_on_the_machine "a scratch repository is read, and what is not signed is refused" unsigned_is_refused
passes_on_the_machine "and it leaves nothing behind" bash -c "! test -e $scratch"

# -- the ways it can go wrong --------------------------------------------------------------------------------------------------
conf=/etc/pacman.d/bombadil.conf
cp "$conf" "$T/bombadil.conf.good"
fails_when "the repository file asks for no signature (SigLevel = Optional TrustAll)" repo_requires_signatures \
  "sed -i 's/^SigLevel = .*/SigLevel = Optional TrustAll/' $conf" "cp $T/bombadil.conf.good $conf"
fails_when "the repository file asks for no signature, and a package without one is taken" unsigned_is_refused \
  "sed -i 's/^SigLevel = .*/SigLevel = Optional TrustAll/' $conf" "cp $T/bombadil.conf.good $conf"
fails_when "the repository file only asks for the packages to be signed" repo_requires_signatures \
  "sed -i 's/^SigLevel = .*/SigLevel = Required DatabaseOptional/' $conf" "cp $T/bombadil.conf.good $conf"
fails_when "the host of the VM is not listed" repo_has_its_servers \
  "sed -i '/10.0.2.2/d' $conf" "cp $T/bombadil.conf.good $conf"
fails_when "the copy on the image is not the last server" repo_has_its_servers \
  "sed -i 's|^Server = file:///var/lib/bombadil/repo|Server = file:///elsewhere|' $conf" "cp $T/bombadil.conf.good $conf"

repo=/var/lib/bombadil/repo
fails_when "a package of the copy has lost its signature" signed_copy_verifies \
  "mv $repo/bombadil-keyring-*.pkg.tar.zst.sig $T/" "mv $T/bombadil-keyring-*.pkg.tar.zst.sig $repo/"
fails_when "a database of the copy has lost its signature" signed_copy_verifies \
  "mv $repo/bombadil.db.tar.zst.sig $T/" "mv $T/bombadil.db.tar.zst.sig $repo/"
cp "$repo"/bombadil-keyring-*.pkg.tar.zst "$T/keyring.save"
fails_when "a package of the copy was changed after it was signed" signed_copy_verifies \
  "printf X | dd of=$(echo "$repo"/bombadil-keyring-*.pkg.tar.zst) bs=1 seek=100 conv=notrunc 2>/dev/null" \
  "cp $T/keyring.save $(echo "$repo"/bombadil-keyring-*.pkg.tar.zst)"

fails_when "a file of the keyring package is gone" keyring_complete \
  "mv /usr/share/pacman/keyrings/bombadil-revoked $T/" "mv $T/bombadil-revoked /usr/share/pacman/keyrings/"
fails_when "the keyring package's key is not in pacman's keyring" keyring_is_loaded \
  "pacman-key --delete $K1 >/dev/null 2>&1" "pacman-key --populate bombadil >/dev/null 2>&1"
fails_when "the keyring package's key is not in pacman's keyring, so the signed copy does not verify" signed_copy_verifies \
  "pacman-key --delete $K1 >/dev/null 2>&1" "pacman-key --populate bombadil >/dev/null 2>&1"
fails_when "the key is in pacman's keyring and nobody vouches for it (no local signature)" keyring_is_loaded \
  "pacman-key --delete $K1 >/dev/null 2>&1; gpg --homedir /etc/pacman.d/gnupg --batch --import $T/key/public.asc 2>/dev/null" \
  "pacman-key --delete $K1 >/dev/null 2>&1; pacman-key --populate bombadil >/dev/null 2>&1"
fails_when "bombadil-channel is not there" channel_answers \
  "mv /usr/bin/bombadil-channel $T/" "mv $T/bombadil-channel /usr/bin/"

# The machine is as it was after all of that: the checks pass again.
passes_on_the_machine "put back, the machine passes the checks again (the servers)" repo_has_its_servers
passes_on_the_machine "put back, the machine passes the checks again (the signatures)" repo_requires_signatures
passes_on_the_machine "put back, the machine passes the checks again (the keys)" keyring_is_loaded
passes_on_the_machine "put back, the machine passes the checks again (the signed copy)" signed_copy_verifies
passes_on_the_machine "put back, the machine passes the checks again (the refusals)" unsigned_is_refused

echo
echo "$passes passed, $fails failed"
(( fails == 0 ))
