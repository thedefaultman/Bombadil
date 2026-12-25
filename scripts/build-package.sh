#!/usr/bin/env bash
# Build Bombadil's two packages, bombadil and bombadil-keyring, into a signed pacman repository directory: both
# packages, a signature for each, bombadil.db and bombadil.files with theirs, and nothing else of Bombadil's.
# build-iso.sh uses it for the image; the laptop's update command uses it to serve a newer build; the release
# workflow uses it to make what is published (docs/architecture/releases.md).
#
#   scripts/build-package.sh REPO_DIR
#
# Every build is signed, and a computer checks the signature (SigLevel = Required in /etc/pacman.d/bombadil.conf), so
# there is no unsigned build. Which key signs, and which key the keyring package trusts, depends on what the build is:
#   a release (BOMBADIL_RELEASE set, by the release workflow): the key in BOMBADIL_SIGN_KEY, with its secret in
#       BOMBADIL_GNUPGHOME; the keyring is packaging/bombadil-keyring/signing-key.asc, which has to hold that key.
#       There is no fallback: a release that cannot sign stops here.
#   anything else (a test image, the laptop VM, a fork's first build): the development key in
#       BOMBADIL_DEV_KEY_DIR (default out/dev-signing, made on first use), which the keyring package then holds. An
#       image built so trusts that key and no other, and takes updates only from a build that is signed with it.
#
# Environment:
#   BOMBADIL_COMMIT    the commit in the VERSION file (git cannot read a checkout that another user owns, as in a container)
#   BOMBADIL_PKGVER    the package version, YYYY.MM.DD (default: the UTC day of SOURCE_DATE_EPOCH)
#   BOMBADIL_PKGREL    the release number; a build with a higher one is an update (default 1)
#   BOMBADIL_RELEASE   set for a release: the build must sign with BOMBADIL_SIGN_KEY, must know where releases are
#                      published (BOMBADIL_RELEASES_URL) and refuses BOMBADIL_DEV_SERVER
#   BOMBADIL_SIGN_KEY  the fingerprint of the key that signs (a primary key, whose signing subkey is used)
#   BOMBADIL_GNUPGHOME the GnuPG home that holds that key's secret (default: GNUPGHOME)
#   BOMBADIL_KEYRING_ASC  the public key the keyring package holds (default: packaging/bombadil-keyring/signing-key.asc with
#                      BOMBADIL_SIGN_KEY, the development key's public key without it)
#   BOMBADIL_KEYRING_PKGVER  the keyring's version in a build that is not a release (default: the UTC day, YYYYMMDD); the tests
#                      use it to make a keyring that is an update of the one before
#   BOMBADIL_KEYRING_REVOKED  a file of fingerprints for the keyring's revoked list in a build that is not a release (default:
#                      packaging/bombadil-keyring/revoked)
#   BOMBADIL_DEV_KEY_DIR where the development key lives (default: out/dev-signing)
#   BOMBADIL_REUSE_DIR a folder of packages that are already published (with their .sig): one this build would make again under
#                      the same name is taken from there, signature too, instead of being the new bytes (see build_package)
#   BOMBADIL_RELEASES_URL where releases are published, for example https://github.com/OWNER/REPO/releases/download: the
#                      computer takes updates from URL/stable. Without it the package names no server on the internet.
#   BOMBADIL_DEV_SERVER  set for a build that a test VM on a laptop installs or updates from: its pacman repository file
#                      also lists the VM's host (10.0.2.2:8123), first. Never set for a release (see stage_tree).
#   SOURCE_DATE_EPOCH  the build time, for file times and the default version
#   WORK               scratch space (default /tmp/bombadil-work)
#
# Run as root, it makes the system user bombadil-build (makepkg will not run as root) and deletes the host's cached
# bombadil-* packages (the cache, never an installed package). Both are meant for a throwaway container; on a
# native host they stay.
#
# Sourced by the tests, which call stage_tree and keyring_files; run directly it builds.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# The package version a build time gets: its UTC day. The local day would depend on the host's time zone, and a host
# west of UTC would name an update older than the package it updates (pkgver is compared before pkgrel).
day_of() {  # day_of EPOCH
  date -u --date="@$1" +%Y.%m.%d
}

# The package's files laid out as they are on a machine: packaging/bombadil/root, and the tree at
# /usr/share/bombadil with its VERSION. Nothing a running system wrote (bytecode) goes in.
stage_tree() {  # stage_tree DEST VERSION_LINE
  local stage="$1" version="$2" share conf tmp channel
  share="$stage/usr/share/bombadil"
  rm -rf "$stage"; mkdir -p "$stage"
  cp -a "$root/packaging/bombadil/root/." "$stage/"
  # A test VM on a laptop is served from its host, which QEMU and WSL guests see at 10.0.2.2, so a build made for one
  # lists that first. A release must not: whatever answers at that address on the network a machine happens to be on
  # would be a source of packages for it (they would still have to be signed, but a release lists only what it means to).
  # An update built for such a VM carries the same file, or pacman replaces the unmodified copy on the disk and drops
  # the line.
  if [[ -n "${BOMBADIL_DEV_SERVER:-}" ]]; then
    conf="$stage/etc/pacman.d/bombadil.conf"
    tmp="$(awk '{ print } /^SigLevel = / { print "# The host of a test VM, from a build made for one. It is tried first."
                                           print "Server = http://10.0.2.2:8123" }' "$conf")"
    printf '%s\n' "$tmp" > "$conf"
    grep -qx 'Server = http://10.0.2.2:8123' "$conf" || { echo "Error: no SigLevel line in $conf to put the host after" >&2; return 1; }
  fi
  # Where releases are published is the address of whoever builds the package (a fork has its own), so the source holds a
  # placeholder and the build writes the address in. A build that was given none names no server on the internet.
  channel="$stage/etc/pacman.d/bombadil-channel"
  if [[ -n "${BOMBADIL_RELEASES_URL:-}" ]]; then
    case "$BOMBADIL_RELEASES_URL" in
      # A space, a quote, a backslash, & or | would end in a Server line that is not an address: sed takes some for its own.
      *[!A-Za-z0-9._~:@%+=,/-]*) echo "Error: BOMBADIL_RELEASES_URL must be an https address with no slash at the end, not $BOMBADIL_RELEASES_URL (only letters, digits and . _ ~ : @ % + = , / - may be in it)" >&2; return 1 ;;
      https://*[!/]) ;;
      *) echo "Error: BOMBADIL_RELEASES_URL must be an https address with no slash at the end, not $BOMBADIL_RELEASES_URL" >&2; return 1 ;;
    esac
    tmp="$(sed "s|@RELEASES_URL@|$BOMBADIL_RELEASES_URL|" "$channel")"
  else
    tmp="$(sed -e 's|^Server = @RELEASES_URL@/.*$|# This build was made with no address to take releases from, so it takes updates only from the copy on the image and from the host of a test VM.|' "$channel")"
  fi
  printf '%s\n' "$tmp" > "$channel"
  if grep -q '@RELEASES_URL@' "$channel"; then echo "Error: $channel still holds its placeholder" >&2; return 1; fi
  mkdir -p "$share"
  tar -C "$root" --exclude=__pycache__ --exclude='*.pyc' -cf - bin src shell share install \
    | tar -C "$share" --no-same-owner -xf -
  cp "$root/iso/packages.x86_64" "$share/packages.x86_64"
  echo "$version" > "$share/VERSION"
}

# The three files pacman-key --populate reads, made from a public key file: the keys themselves, the fingerprint of each
# primary key (all of them are trusted), and the fingerprints that are no longer trusted. The file may hold more than one
# key, which is how a key is replaced: the new one is added, a release signed by the old one carries it to every
# computer, and only then does the new one start to sign (docs/architecture/releases.md, "When the key changes"). Refuses a file
# with no key in it, and a key with nothing left that can sign (everything in it expired or revoked), because a keyring that
# cannot verify anything would be published as if it did. Prints the fingerprints of the primary keys, one per line.
keyring_files() {  # keyring_files ASC DEST
  local asc="$1" dest="$2" home list primaries
  [[ -s "$asc" ]] || { echo "Error: no key file $asc" >&2; return 1; }
  mkdir -p "$dest"
  home="$(mktemp -d)"; chmod 700 "$home"
  if ! GNUPGHOME="$home" gpg --batch --quiet --import "$asc" 2>/dev/null; then
    rm -rf "$home"; echo "Error: $asc is not a public key" >&2; return 1
  fi
  list="$(GNUPGHOME="$home" gpg --batch --with-colons --list-keys 2>/dev/null)"
  primaries="$(awk -F: '/^pub:/ { want = 1 } /^fpr:/ && want { print $10; want = 0 }' <<<"$list")"
  if [[ -z "$primaries" ]] || grep -qvE '^[0-9A-F]{40}$' <<<"$primaries"; then
    rm -rf "$home"; echo "Error: $asc holds no key" >&2; return 1
  fi
  # A key (the primary key or a subkey) that is neither expired (e), revoked (r) nor invalid (i), and can sign.
  if ! awk -F: '($1 == "pub" || $1 == "sub") && $2 !~ /^[eri]$/ && $12 ~ /[sS]/ { ok = 1 } END { exit !ok }' <<<"$list"; then
    rm -rf "$home"; echo "Error: $asc holds no key that can sign and is still valid" >&2; return 1
  fi
  GNUPGHOME="$home" gpg --batch --export > "$dest/bombadil.gpg"
  awk '{ print $0 ":4:" }' <<<"$primaries" > "$dest/bombadil-trusted"
  # pacman-key reads this file line by line and takes every line for a fingerprint, so only fingerprints go in.
  grep -E '^[0-9A-Fa-f]{40}$' "${BOMBADIL_KEYRING_REVOKED:-$root/packaging/bombadil-keyring/revoked}" > "$dest/bombadil-revoked" || : > "$dest/bombadil-revoked"
  gpgconf --homedir "$home" --kill gpg-agent 2>/dev/null || true
  rm -rf "$home"
  printf '%s\n' "$primaries"
}

# What signs, and what the keyring holds: sets sign_key, sign_home, keyring_asc and keyring_ver.
signing_setup() {  # signing_setup EPOCH
  local epoch="$1" devdir list digest want
  if [[ -n "${BOMBADIL_RELEASE:-}" ]]; then
    [[ -n "${BOMBADIL_SIGN_KEY:-}" ]] || { echo "Error: a release is signed, and BOMBADIL_SIGN_KEY is not set" >&2; return 1; }
    [[ -n "${BOMBADIL_RELEASES_URL:-}" ]] || { echo "Error: a release must name where releases are published (BOMBADIL_RELEASES_URL)" >&2; return 1; }
    [[ -z "${BOMBADIL_DEV_SERVER:-}" ]] || { echo "Error: a release never lists the host of a test VM, and BOMBADIL_DEV_SERVER is set" >&2; return 1; }
    keyring_asc="$root/packaging/bombadil-keyring/signing-key.asc"
    [[ -s "$keyring_asc" ]] || { echo "Error: a release is trusted through packaging/bombadil-keyring/signing-key.asc, and there is none: make the key with scripts/release/make-signing-key.sh" >&2; return 1; }
    # The keyring's version moves with its content: a computer takes a keyring only when its version is higher.
    local vfile="$root/packaging/bombadil-keyring/VERSION"
    [[ -s "$vfile" ]] || { echo "Error: packaging/bombadil-keyring/VERSION is missing or empty. It has two lines: version=YYYYMMDD and sha256=, the digest of signing-key.asc followed by revoked" >&2; return 1; }
    keyring_ver="$(sed -n 's/^version=//p' "$vfile")"
    want="$(sed -n 's/^sha256=//p' "$vfile")"
    [[ "$keyring_ver" =~ ^[0-9]{8}$ ]] || { echo "Error: packaging/bombadil-keyring/VERSION has no line version=YYYYMMDD (it has '${keyring_ver}')" >&2; return 1; }
    [[ "$want" =~ ^[0-9a-f]{64}$ ]] || { echo "Error: packaging/bombadil-keyring/VERSION has no line sha256= with 64 hexadecimal digits" >&2; return 1; }
    digest="$(cat "$keyring_asc" "$root/packaging/bombadil-keyring/revoked" | sha256sum | cut -d' ' -f1)"
    [[ "$want" == "$digest" ]] || { echo "Error: signing-key.asc or revoked changed and packaging/bombadil-keyring/VERSION did not: set its version to today and its sha256 to $digest" >&2; return 1; }
    sign_key="$BOMBADIL_SIGN_KEY"
    sign_home="${BOMBADIL_GNUPGHOME:-${GNUPGHOME:-}}"
  else
    if [[ -n "${BOMBADIL_SIGN_KEY:-}" ]]; then
      sign_key="$BOMBADIL_SIGN_KEY"
      sign_home="${BOMBADIL_GNUPGHOME:-${GNUPGHOME:-}}"
      keyring_asc="${BOMBADIL_KEYRING_ASC:-$root/packaging/bombadil-keyring/signing-key.asc}"
    else
      devdir="${BOMBADIL_DEV_KEY_DIR:-$root/out/dev-signing}"
      sign_key="$("$root/scripts/release/dev-key.sh" "$devdir")"
      sign_home="$(cd "$devdir" && pwd)/gnupg"
      keyring_asc="$(cd "$devdir" && pwd)/public.asc"
      echo "Signing with the development key $sign_key in $devdir: images built with it trust it and no other, and this is not a release"
    fi
    keyring_ver="${BOMBADIL_KEYRING_PKGVER:-$(date -u --date="@$epoch" +%Y%m%d)}"
  fi
  [[ "$sign_key" =~ ^[0-9A-F]{40}$ ]] || { echo "Error: BOMBADIL_SIGN_KEY is the full fingerprint of the key, 40 capital hex digits, and not $sign_key" >&2; return 1; }
  [[ -d "$sign_home" ]] || { echo "Error: the GnuPG home that holds the signing key ($sign_home) is not there; set BOMBADIL_GNUPGHOME" >&2; return 1; }
  list="$(GNUPGHOME="$sign_home" gpg --batch --with-colons --list-secret-keys "$sign_key" 2>/dev/null || true)"
  grep -q '^sec:' <<<"$list" || { echo "Error: there is no secret key $sign_key in $sign_home" >&2; return 1; }
  [[ -s "$keyring_asc" ]] || { echo "Error: no key file $keyring_asc for the keyring" >&2; return 1; }
}

# makepkg will not run as root: a throwaway user builds, and the package still holds root's name for every file.
ensure_build_user() {  # ensure_build_user HOME_DIR
  id bombadil-build >/dev/null 2>&1 \
    || useradd --system --no-create-home --home-dir "$1" --shell /usr/bin/nologin bombadil-build
}

# makepkg in a folder that holds a PKGBUILD, as the build user when this runs as root.
run_makepkg() {  # run_makepkg DIR ENV=VALUE...
  local dir="$1"; shift
  local build=(env "$@")
  if [[ $EUID -eq 0 ]]; then
    (cd "$dir" && runuser -u bombadil-build -- "${build[@]}" makepkg --nodeps --noconfirm --force --nocolor)
  else
    (cd "$dir" && "${build[@]}" makepkg --nodeps --noconfirm --force --nocolor)
  fi
}

# What a keyring package holds, as one text that two packages made from the same key file and revoked list share: the two
# lists as they are, and the keys of bombadil.gpg as GnuPG reads them (the export itself is not compared byte for byte, as its
# layout is GnuPG's to change). Used to find a keyring that is published under a version but is not the one in the tree.
keyring_summary() {  # keyring_summary DIR_WITH_THE_THREE_FILES
  local d="$1" home
  home="$(mktemp -d)"; chmod 700 "$home"
  sha256sum < "$d/bombadil-trusted"; sha256sum < "$d/bombadil-revoked"
  GNUPGHOME="$home" gpg --batch --with-colons --show-keys "$d/bombadil.gpg" 2>/dev/null \
    | awk -F: '$1 == "pub" || $1 == "sub" || $1 == "fpr" { print $1, $3, $4, $5, $6, $7, $12 }'
  rm -rf "$home"
}

build_package() {
  local repo="$1" work="${WORK:-/tmp/bombadil-work}" epoch ver rel commit stage pkg out
  local sign_key sign_home keyring_asc keyring_ver kstage kpkg kout primaries
  mkdir -p "$repo"; repo="$(cd "$repo" && pwd)"
  mkdir -p "$work"; work="$(cd "$work" && pwd)"  # absolute: makepkg runs after a cd, and its paths come from this one
  epoch="${SOURCE_DATE_EPOCH:-$(date +%s)}"
  ver="${BOMBADIL_PKGVER:-$(day_of "$epoch")}"
  rel="${BOMBADIL_PKGREL:-1}"
  commit="${BOMBADIL_COMMIT:-$(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo unknown)}"
  stage="$work/pkgstage" pkg="$work/pkg" out="$work/pkg/out"
  kstage="$work/keyring-stage" kpkg="$work/keyring-pkg" kout="$work/keyring-pkg/out"

  signing_setup "$epoch"
  # What signed this build and which key the keyring holds, for the image build that reads the repository back.
  printf 'sign_key=%q\nkeyring_asc=%q\n' "$sign_key" "$keyring_asc" > "$work/signing.env"

  mkdir -p "$work"; chmod 755 "$work"
  rm -rf "$pkg" "$kpkg" "$kstage"; mkdir -p "$pkg/home" "$out" "$pkg/build" "$kpkg/home" "$kout" "$kpkg/build"
  # What the image and the update say this build is: the date and the commit.
  stage_tree "$stage" "$ver ($commit)"
  cp "$root/packaging/bombadil/PKGBUILD" "$root/packaging/bombadil/bombadil.install" "$pkg/"
  chmod 755 "$pkg"
  # The keyring: the public key, as the three files pacman-key reads.
  primaries="$(keyring_files "$keyring_asc" "$kstage")"
  grep -qx "$sign_key" <<<"$primaries" || { echo "Error: the keyring ($keyring_asc) does not hold the key $sign_key that signs this build, so no computer could check it" >&2; return 1; }
  cp "$root/packaging/bombadil-keyring/PKGBUILD" "$root/packaging/bombadil-keyring/bombadil-keyring.install" "$kpkg/"
  chmod 755 "$kpkg"

  # pacman will not use a package file it already holds under the same name, and a download is skipped when
  # the cache has it: an older build with this version and release would be installed in place of this one.
  rm -f /var/cache/pacman/pkg/bombadil-*.pkg.tar.* 2>/dev/null || true

  local build=(env SOURCE_DATE_EPOCH="$epoch" BOMBADIL_STAGE="$stage" BOMBADIL_PKGVER="$ver" BOMBADIL_PKGREL="$rel"
               PKGDEST="$out" BUILDDIR="$pkg/build" HOME="$pkg/home")
  if [[ $EUID -eq 0 ]]; then
    ensure_build_user "$pkg/home"
    chown -R bombadil-build: "$stage" "$pkg" "$kstage" "$kpkg"
    (cd "$pkg" && runuser -u bombadil-build -- "${build[@]}" makepkg --nodeps --noconfirm --force --nocolor)
  else
    (cd "$pkg" && "${build[@]}" makepkg --nodeps --noconfirm --force --nocolor)
  fi
  run_makepkg "$kpkg" SOURCE_DATE_EPOCH="$epoch" BOMBADIL_KEYRING_STAGE="$kstage" BOMBADIL_KEYRING_PKGVER="$keyring_ver" \
    PKGDEST="$kout" BUILDDIR="$kpkg/build" HOME="$kpkg/home"

  # Only this build is in the repository: a repository that also holds an older one lets pacman pick either.
  rm -f "$repo"/bombadil-*.pkg.tar.* "$repo"/bombadil.db* "$repo"/bombadil.files*
  local built="" kbuilt="" f
  for f in "$out/bombadil-$ver-$rel-any.pkg.tar."*; do [[ "$f" == *.sig ]] || built="$f"; done
  [[ -f "$built" ]] || { echo "Error: makepkg left no package in $out" >&2; return 1; }
  for f in "$kout/bombadil-keyring-$keyring_ver-1-any.pkg.tar."*; do [[ "$f" == *.sig ]] || kbuilt="$f"; done
  [[ -f "$kbuilt" ]] || { echo "Error: makepkg left no keyring package in $kout" >&2; return 1; }
  cp "$built" "$kbuilt" "$repo/"
  built="$repo/$(basename "$built")"; kbuilt="$repo/$(basename "$kbuilt")"

  # A package that is already published stays as it was published, signature and all: a file never changes under its
  # name, because the database of a channel holds its checksum, and a build that made the same file again with other
  # bytes (the keyring is rebuilt by every build of main) would break the computers that read the older database.
  if [[ -n "${BOMBADIL_REUSE_DIR:-}" ]]; then
    local pub
    for f in "$built" "$kbuilt"; do
      if [[ -f "$BOMBADIL_REUSE_DIR/${f##*/}" && -f "$BOMBADIL_REUSE_DIR/${f##*/}.sig" ]]; then
        # A keyring of this version that is published has to be the keyring of the tree. Otherwise a key or a revocation
        # that was changed under the same version would be swallowed here, quietly, and never reach a computer (which
        # takes a keyring only when its version is higher).
        if [[ "$f" == "$kbuilt" ]]; then
          pub="$(mktemp -d)"
          bsdtar -xf "$BOMBADIL_REUSE_DIR/${f##*/}" -C "$pub" usr/share/pacman/keyrings
          [[ "$(keyring_summary "$pub/usr/share/pacman/keyrings")" == "$(keyring_summary "$kstage")" ]] || {
            rm -rf "$pub"
            echo "Error: bombadil-keyring $keyring_ver is published already, with another key or another revoked list than the ones in this tree. A computer takes a keyring only when its version is higher: give packaging/bombadil-keyring/VERSION a later version" >&2
            return 1
          }
          rm -rf "$pub"
        fi
        cp "$BOMBADIL_REUSE_DIR/${f##*/}" "$f"; cp "$BOMBADIL_REUSE_DIR/${f##*/}.sig" "$f.sig"
        echo "${f##*/} is already published, and stays as it is"
      fi
    done
  fi

  # Each package is signed on its own (a detached, binary signature next to it, as pacman reads), then the databases.
  export GNUPGHOME="$sign_home"
  for f in "$built" "$kbuilt"; do
    [[ -f "$f.sig" ]] || gpg --batch --yes --quiet --detach-sign --local-user "$sign_key" --output "$f.sig" "$f"
  done
  repo-add --quiet --sign --key "$sign_key" "$repo/bombadil.db.tar.zst" "$built" "$kbuilt"
  gpgconf --homedir "$sign_home" --kill gpg-agent 2>/dev/null || true
  unset GNUPGHOME
  # The cache user (DownloadUser = alpm) reads the repository, so it has to be open to everyone.
  chmod 755 "$repo"; chmod 644 "$repo"/*.tar.* "$repo"/*.sig
  # What a computer would do: check every signature against the key the keyring holds, before this is used for anything.
  "$root/scripts/release/verify-repo.sh" "$repo" "$keyring_asc" >/dev/null
  echo "Packages bombadil $ver-$rel ($commit) and bombadil-keyring $keyring_ver are in $repo, signed by $sign_key${BOMBADIL_DEV_SERVER:+ (a test build: its repository file lists the host of the VM first)}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  [[ $# == 1 ]] || { echo "usage: $0 REPO_DIR" >&2; exit 2; }
  build_package "$1"
fi
