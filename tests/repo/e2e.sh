#!/usr/bin/env bash
# Real pacman against a real signed repository: the keys a build trusts, the signature on every update, and what a
# computer does with an update that is not what it should be. It builds the repository with scripts/build-package.sh,
# serves it over HTTP on this machine and installs Bombadil's packages the way an installed computer takes an update.
#
#   tests/repo/e2e.sh
#
# It installs the packages into the machine's own root, so it runs only in a throwaway Arch container (Docker's
# archlinux image; the release workflow's job container): it refuses to run anywhere else. The container needs
# fakeroot, binutils, git, gnupg, python and pacman, and a network only for the first `pacman -Sy` of its keyring.
# tests/repo/run.sh starts one. docs/architecture/releases.md says what each step proves.
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[[ -e /.dockerenv || -e /run/.containerenv || -n "${BOMBADIL_E2E_THROWAWAY:-}" ]] \
  || { echo "tests/repo/e2e.sh installs packages into the root of the machine it runs on; run it in a throwaway container (tests/repo/run.sh)" >&2; exit 2; }
[[ $EUID -eq 0 ]] || { echo "tests/repo/e2e.sh must run as root, in a container" >&2; exit 2; }

T="$(mktemp -d)"; chmod 755 "$T"   # the build user reads the work folders under it
port="${PORT:-18123}"
fails=0; passes=0
trap 'kill "${server:-}" 2>/dev/null || true' EXIT
git config --global --add safe.directory "$root" 2>/dev/null || true

ok()   { passes=$((passes + 1)); echo "ok - $1"; }
nok()  { local line; fails=$((fails + 1)); echo "not ok - $1"; [[ -z "${2:-}" ]] || while IFS= read -r line; do echo "    $line"; done <<<"$2"; }
check() { local name="$1" out; shift; if out="$("$@" 2>&1)"; then ok "$name"; else nok "$name" "$out"; fi; }
# A command that has to fail, and has to say something that matches.
refused() { local name="$1" pattern="$2" out rc; shift 2; out="$("$@" 2>&1)"; rc=$?
  if (( rc != 0 )) && grep -Eqi "$pattern" <<<"$out"; then ok "$name"; else nok "$name (exit $rc, wanted /$pattern/)" "$out"; fi; }

# -- the pieces ----------------------------------------------------------------------------------------------------------
build() {  # build NAME PKGREL [ENV=VALUE...]: a signed repository of this checkout, in $T/NAME
  local name="$1" rel="$2"; shift 2
  env BOMBADIL_PKGREL="$rel" BOMBADIL_COMMIT="e2e$rel" SOURCE_DATE_EPOCH=1796000000 WORK="$T/work-$name" "$@" \
    "$root/scripts/build-package.sh" "$T/$name" >"$T/build-$name.log" 2>&1 || { cat "$T/build-$name.log" >&2; return 1; }
}
point() { ln -sfn "$T/$1" "$T/web/current"; }   # what the server shows from now on
conf="$T/pacman.conf"   # [options] of the real file, and only Bombadil's repository
# A cache of its own for every call: pacman would otherwise take a package of the same name from an earlier one.
# (pacman downloads as its own user, which has to be able to write there.)
pac() { local c; c="$(mktemp -d -p "$T" cache.XXXXXX)"; chmod 777 "$c"; pacman --config "$conf" --cachedir "$c" "$@"; }
update() { pac -Syyu -dd --noconfirm; }   # what the agent's "update" runs, minus the other repositories
installed() { pacman -Q bombadil | awk '{ print $2 }'; }
fingerprint() { cat "$1/fingerprint"; }
trusted() { local keys; keys="$(pacman-key --list-keys 2>/dev/null | tr -d ' ')"; grep -q "$1" <<<"$keys"; }

mkdir -p "$T/web"
# pacman's keyring needs its own key, the one it signs the keys it trusts with; a fresh container has the keys and not that.
[[ "$(gpg --homedir /etc/pacman.d/gnupg --list-secret-keys 2>/dev/null)" == *sec* ]] \
  || { pacman-key --init >/dev/null 2>&1 && pacman-key --populate archlinux >/dev/null 2>&1; } \
  || { echo "BAIL OUT: pacman's keyring could not be made"; exit 1; }
export BOMBADIL_DEV_KEY_DIR="$T/key1"
"$root/scripts/release/dev-key.sh" "$T/key1" >/dev/null
"$root/scripts/release/dev-key.sh" "$T/key2" >/dev/null
K1="$(fingerprint "$T/key1")"; K2="$(fingerprint "$T/key2")"
echo "# the first key is $K1, the second $K2"

# -- 1. a repository, signed by the key its keyring holds --------------------------------------------------------------
build v1 1 || { echo "BAIL OUT: the first build failed"; exit 1; }
build v2 2 || { echo "BAIL OUT: the second build failed"; exit 1; }
check "the repository verifies against its own keyring" "$root/scripts/release/verify-repo.sh" "$T/v1" "$T/key1/public.asc"
# A file that is published never changes under its name: the next build takes the keyring (and what else is the same name)
# from what is published, signature too, so the database another channel holds still matches it.
build v1b 3 BOMBADIL_REUSE_DIR="$T/v1" || { echo "BAIL OUT: the build that reuses published files failed"; exit 1; }
check "a package that is already published is taken as it was, with its signature" bash -c "
  cd $T && k=\$(cd v1 && ls bombadil-keyring-*.pkg.tar.zst) &&
  [[ \"\$(sha256sum < v1/\$k)\" == \"\$(sha256sum < v1b/\$k)\" && \"\$(sha256sum < v1/\$k.sig)\" == \"\$(sha256sum < v1b/\$k.sig)\" ]]"
check "and the build that reused it still verifies" "$root/scripts/release/verify-repo.sh" "$T/v1b" "$T/key1/public.asc"
# A keyring that is published under a version is not swallowed by a tree that holds another key or another revoked list under
# the same version: a computer takes a keyring only when its version is higher, so the change would never arrive.
printf '%s\n' "$K2" > "$T/revoked-extra"
refused "a keyring of the same version with another revoked list is refused, not quietly replaced by the published one" \
  "published already|later version" build v1c 3 BOMBADIL_REUSE_DIR="$T/v1" BOMBADIL_KEYRING_REVOKED="$T/revoked-extra"
check "every package, and the database, has a signature" bash -c "cd $T/v1 && for f in bombadil-*.pkg.tar.zst bombadil.db.tar.zst bombadil.files.tar.zst; do test -s \$f.sig || exit 1; done"
check "the keyring package holds the key and trusts it" bash -c "
  cd $T && mkdir k && bsdtar -xf v1/bombadil-keyring-*.pkg.tar.zst -C k && test -s k/usr/share/pacman/keyrings/bombadil.gpg &&
  grep -qx '$K1:4:' k/usr/share/pacman/keyrings/bombadil-trusted"
# (flipped, as further down: the letter once written here can already be there, and then nothing changed)
check "a tampered file is found by the check that ships with the build" bash -c "
  cp -r $T/v1 $T/v1-bad && python3 -c 'import sys; p = sys.argv[1]; d = bytearray(open(p, \"rb\").read()); d[40] ^= 0xff; open(p, \"wb\").write(d)' $T/v1-bad/bombadil.db.tar.zst &&
  ! $root/scripts/release/verify-repo.sh $T/v1-bad $T/key1/public.asc"

# -- 2. the first computer: the keyring package brings the key, the package brings the repository file -----------------
mkdir "$T/boot"; cp "$T"/v1/bombadil-keyring-*.pkg.tar.zst "$T/boot/"   # without its .sig: the key is not here yet
check "installing the keyring package loads its key into pacman's keyring" bash -c "
  pacman -U --noconfirm -dd $T/boot/bombadil-keyring-*.pkg.tar.zst >/dev/null 2>&1 &&
  pacman-key --list-keys | tr -d ' ' | grep -q $K1"
cp "$T"/v1/bombadil-2026*.pkg.tar.zst "$T/boot/"
check "installing the bombadil package puts the repository above core and the channel file in place" bash -c "
  pacman -U --noconfirm -dd $T/boot/bombadil-2026*.pkg.tar.zst >/dev/null 2>&1 &&
  awk '/^\\[bombadil\\]/ { b = NR } /^\\[core\\]/ { c = NR } END { exit !(b && c && b < c) }' /etc/pacman.conf &&
  test -f /etc/pacman.d/bombadil-channel && test -f /etc/pacman.d/bombadil.conf"
check "the repository file requires a signature on packages and database" bash -c "
  o=\$(pacman-conf -r bombadil SigLevel) && grep -qx PackageRequired <<<\"\$o\" && grep -qx DatabaseRequired <<<\"\$o\" &&
  grep -qx PackageTrustedOnly <<<\"\$o\""
# This build was made with no address for releases, so it names no server: the test is the server.
check "a build with no release address names no server on the internet" bash -c "! grep -qE '^Server' /etc/pacman.d/bombadil-channel"
printf 'Server = http://127.0.0.1:%s/current\n' "$port" >> /etc/pacman.d/bombadil-channel
awk '/^\[options\]/ { o = 1; print; next } /^\[/ { o = 0 } o' /etc/pacman.conf > "$conf"
printf '\n[bombadil]\nInclude = /etc/pacman.d/bombadil.conf\n' >> "$conf"
python3 -m http.server "$port" --bind 127.0.0.1 --directory "$T/web" >"$T/server.log" 2>&1 &
server=$!
sleep 1

# -- 3. an update, signed ------------------------------------------------------------------------------------------------
point v1
db_is_read() { pac -Syy >/dev/null 2>&1 && [[ "$(pac -Si bombadil 2>/dev/null)" == *2026* ]]; }
check "the database is read, and verified, from the server" db_is_read
point v2
check "an update signed by the trusted key installs" update
check "the installed package is the update" bash -c "[[ \"\$(pacman -Q bombadil | awk '{ print \$2 }')\" == *-2 ]]"
v2_version="$(installed)"
check "the package owns what it ships" bash -c "[[ \"\$(pacman -Qoq /usr/bin/agentd 2>/dev/null)\" == bombadil ]]"

# -- 4. an update that is not what it should be: nothing is installed, and the installed package stays ---------------------
build v3 3 || { echo "BAIL OUT: the third build failed"; exit 1; }
untouched() { [[ "$(installed)" == "$v2_version" ]]; }
attack() {  # attack NAME PATTERN SETUP: a copy of the third build, changed by SETUP (run in it), is refused
  local name="$1" pattern="$2" setup="$3"
  rm -rf "$T/attack"; cp -R "$T/v3" "$T/attack"; ( cd "$T/attack" && eval "$setup" )
  point attack
  refused "refused: $name" "$pattern" update
  check "and the installed package stays: $name" untouched
}
pkg3() { ls "$T"/attack/bombadil-2026*.pkg.tar.zst; }
sign_with() {  # sign_with GNUPGHOME FPR FILE...: detached signatures of files, by another key
  local home="$1" fpr="$2"; shift 2
  for f in "$@"; do GNUPGHOME="$home/gnupg" gpg --batch --yes --quiet --detach-sign --local-user "$fpr" --output "$f.sig" "$f"; done
}
# shellcheck disable=SC2016  # the commands are run later, by eval, inside the copy
# (the byte is flipped, not overwritten: a fixed letter is already there in one package in 256, and then nothing changed)
attack "a package with one byte changed" "corrupt|checksum|signature" 'python3 -c "import sys; p = sys.argv[1]; d = bytearray(open(p, \"rb\").read()); d[300] ^= 0xff; open(p, \"wb\").write(d)" bombadil-2026*.pkg.tar.zst'
attack "a package with no signature" "signature|missing|failed retrieving" 'rm bombadil-2026*.pkg.tar.zst.sig'
attack "a database with no signature" "signature|missing|[.]sig" 'rm bombadil.db.tar.zst.sig'
attack "a package signed by a key that is not trusted" "unknown|missing from keyring|trust|signature" "sign_with $T/key2 $K2 bombadil-2026*.pkg.tar.zst"
attack "a database signed by a key that is not trusted" "unknown|missing|trust|signature" "sign_with $T/key2 $K2 bombadil.db.tar.zst"
attack "a signature that belongs to another package" "signature|missing|unknown|corrupt" 'cp bombadil-keyring-*.pkg.tar.zst.sig bombadil-2026*.pkg.tar.zst.sig'
v3_installs() { update >/dev/null 2>&1 && [[ "$(installed)" == *-3 ]]; }
point v3
check "the clean third build installs after all of that" v3_installs
v3_version="$(installed)"

# -- 5. no network: the copy on the image ---------------------------------------------------------------------------------
mkdir -p /var/lib/bombadil; rm -rf /var/lib/bombadil/repo; cp -a "$T/v1" /var/lib/bombadil/repo
rm -f "$T/web/current"
copy_answers() { pac -Syy >/dev/null 2>&1 && [[ "$(pac -Si bombadil 2>/dev/null)" == *2026* ]]; }
check "with no server the signed copy on the image answers" copy_answers
# What the copy does not cover, written down as it happens (docs/architecture/releases.md, "Known gaps"): the second Server
# answers when the first cannot be reached; when the first answers with an HTTP error and the local database is not older
# than the copy, pacman reports the error of both and stops. Nothing is asserted: this is a note for the next reader.
pac -Syy >/dev/null 2>&1; pac -Syu --noconfirm -dd >/dev/null 2>&1; note_rc=$?
echo "# note: with the server answering 404 and the database already synced, a plain pacman -Syu exits $note_rc"
check "and an older copy does not replace a newer installed package" bash -c "[[ \"\$(pacman -Q bombadil | awk '{ print \$2 }')\" == '$v3_version' ]]"

# -- 6. replacing the key --------------------------------------------------------------------------------------------------
# The new key rides a release that the old key signs; only the release after it is signed by the new key.
cat "$T/key1/public.asc" "$T/key2/public.asc" > "$T/both.asc"
build x4 4 BOMBADIL_SIGN_KEY="$K2" BOMBADIL_GNUPGHOME="$T/key2/gnupg" BOMBADIL_KEYRING_ASC="$T/both.asc" BOMBADIL_KEYRING_PKGVER=99990101 \
  || { echo "BAIL OUT: building the release the new key signs failed"; exit 1; }
point x4
refused "a release signed by a key this computer has never heard of is refused" "unknown|missing from keyring|trust|signature" update
build r4 4 BOMBADIL_SIGN_KEY="$K1" BOMBADIL_GNUPGHOME="$T/key1/gnupg" BOMBADIL_KEYRING_ASC="$T/both.asc" BOMBADIL_KEYRING_PKGVER=99990101
point r4
check "a release the old key signs, that carries the new key, installs" update
check "and the new key is now in pacman's keyring" trusted "$K2"
point x4
check "the release after it, signed by the new key, installs" update
# The old key leaks: a keyring that lists it as revoked turns it off.
printf '%s\n' "$K1" > "$T/revoked"
build r5 5 BOMBADIL_SIGN_KEY="$K2" BOMBADIL_GNUPGHOME="$T/key2/gnupg" BOMBADIL_KEYRING_ASC="$T/key2/public.asc" BOMBADIL_KEYRING_PKGVER=99990102 BOMBADIL_KEYRING_REVOKED="$T/revoked"
point r5
check "a keyring that revokes the old key installs, signed by the new one" update
build r6 6 BOMBADIL_SIGN_KEY="$K1" BOMBADIL_GNUPGHOME="$T/key1/gnupg" BOMBADIL_KEYRING_ASC="$T/key1/public.asc" BOMBADIL_KEYRING_PKGVER=99990103
point r6
after_r5="$(installed)"
refused "a release signed by the revoked key is refused" "disabled|revoked|unknown|trust|signature|invalid" update
check "and the installed package stays" bash -c "[[ \"\$(pacman -Q bombadil | awk '{ print \$2 }')\" == '$after_r5' ]]"

echo
echo "$passes passed, $fails failed"
(( fails == 0 ))
