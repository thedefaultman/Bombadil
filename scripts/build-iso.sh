#!/usr/bin/env bash
# Build the Bombadil ISO. Needs an Arch host (or container) with archiso, fakeroot and binutils installed:
#   sudo pacman -S archiso fakeroot binutils   or   podman run --privileged -v "$PWD":/src archlinux ...
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
work="${WORK:-/tmp/bombadil-work}"
out="${OUT:-$root/out}"
profile="$work/profile"
# One build time for everything: the image, the package and the VERSION file inside it.
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date +%s)}"
rm -rf "$profile"; mkdir -p "$profile" "$out"
cp -a "$root/iso/." "$profile/"
# A release has none of the test machinery: no boot entry that installs without asking, no host of a test VM, and the
# key in the repository (BOMBADIL_RELEASE, which scripts/build-package.sh holds to). One that asks for both is wrong.
if [[ -n "${BOMBADIL_RELEASE:-}" && -n "${BOMBADIL_TEST_ENTRIES:-}" ]]; then
  echo "Error: BOMBADIL_RELEASE and BOMBADIL_TEST_ENTRIES are both set; a release has no test entries" >&2; exit 1
fi
# The test entries of the boot menu (a serial console with the smoke test, and one that installs to
# /dev/vda without asking) are only in builds made for the VM tests, never in a release. The safe graphics entry is 10-,
# so it stays in both: the second line of a release's menu, and the last one of a test build's.
if [[ -z "${BOMBADIL_TEST_ENTRIES:-}" ]]; then
  rm -f "$profile"/efiboot/loader/entries/0[2-9]-*.conf
  # A BOMBADIL_DEV_SERVER left in the shell (it is meant for a package build for a test VM) must not put the VM's host
  # into the package of a release.
  if [[ -n "${BOMBADIL_DEV_SERVER:-}" ]]; then
    echo "Note: BOMBADIL_DEV_SERVER is ignored, because this is a release build (BOMBADIL_TEST_ENTRIES is not set)" >&2
  fi
  unset BOMBADIL_DEV_SERVER
else
  # The same builds are the ones a test VM installs from and updates from, so the package they carry also lists the
  # VM's host as a server (see stage_tree in scripts/build-package.sh). A release never does.
  export BOMBADIL_DEV_SERVER=1
fi
# Bombadil comes into the image as a package, like everything else on it: built into a repository here, read by
# pacstrap from a copy of iso/pacman.conf that names it, and left on the image for the installer and the first update.
# The package and the keyring beside it are signed by scripts/build-package.sh (docs/architecture/releases.md): the image
# trusts that key, checks every later update against it, and a release is built with the release key and no other.
# (BOMBADIL_COMMIT and BOMBADIL_PKGREL come from scripts/build-in-container.sh, which can read the checkout where the
# container cannot.)
rm -rf "$work/repo"
if [[ -n "${BOMBADIL_PREBUILT_REPO:-}" ]]; then
  # The packages were built and signed by an earlier run (scripts/build-in-container.sh package), and this one has no key:
  # the image build installs npm packages from the internet as root, and nothing that can sign is to be there while it does.
  # What is taken is checked as a computer would check it, against the key of the repository.
  [[ -n "${BOMBADIL_RELEASE:-}" ]] || { echo "Error: BOMBADIL_PREBUILT_REPO is for a release build (BOMBADIL_RELEASE)" >&2; exit 1; }
  [[ -z "${BOMBADIL_GNUPGHOME:-}" ]] || { echo "Error: BOMBADIL_PREBUILT_REPO and BOMBADIL_GNUPGHOME are both set: an image built from signed packages is built with no key" >&2; exit 1; }
  [[ "${BOMBADIL_SIGN_KEY:-}" =~ ^[0-9A-F]{40}$ ]] || { echo "Error: BOMBADIL_SIGN_KEY is the full fingerprint of the key that signed the packages" >&2; exit 1; }
  [[ -d "$BOMBADIL_PREBUILT_REPO" ]] || { echo "Error: BOMBADIL_PREBUILT_REPO ($BOMBADIL_PREBUILT_REPO) is not a folder" >&2; exit 1; }
  mkdir -p "$work"
  printf 'sign_key=%q\nkeyring_asc=%q\n' "$BOMBADIL_SIGN_KEY" "$root/packaging/bombadil-keyring/signing-key.asc" > "$work/signing.env"
  "$root/scripts/release/verify-repo.sh" "$BOMBADIL_PREBUILT_REPO" "$root/packaging/bombadil-keyring/signing-key.asc" >/dev/null \
    || { echo "Error: the packages in $BOMBADIL_PREBUILT_REPO do not verify against packaging/bombadil-keyring/signing-key.asc" >&2; exit 1; }
  cp -a "$BOMBADIL_PREBUILT_REPO" "$work/repo"
else
  WORK="$work" "$root/scripts/build-package.sh" "$work/repo"
fi
"$root/scripts/pacman-conf-with-repo.sh" "$root/iso/pacman.conf" "$profile/pacman.conf" "$work/repo"
for pkg in bombadil bombadil-keyring; do
  grep -qx "$pkg" "$profile/packages.x86_64" || echo "$pkg" >> "$profile/packages.x86_64"
done
mkdir -p "$profile/airootfs/var/lib/bombadil"; chmod 755 "$profile/airootfs/var/lib/bombadil"
cp -a "$work/repo" "$profile/airootfs/var/lib/bombadil/repo"
# Bake the provider CLIs in, so the first-run picker only has to log in.
if [[ -z "${BOMBADIL_NO_CLIS:-}" ]]; then
  npm install -g --no-fund --no-audit --allow-scripts=@anthropic-ai/claude-code \
    --prefix "$profile/airootfs/usr" @anthropic-ai/claude-code @openai/codex
fi
# The drivers only some computers need, as package files the installer picks from. Last before the image is made, so
# the mirror has little time to change between them and the image's own packages (verify_drivers finds out if it did).
WORK="$work" "$root/scripts/driver-sets.sh" "$profile"
# A work directory that is reused skips pacstrap, which would leave the last build's package in the image.
rm -rf "$work/build"
mkarchiso -v -w "$work/build" -o "$out" "$profile"

# What the package was meant to leave in the image is read back from the tree it was made from, before the
# image is read back: a unit that is not enabled or a command that is not a link is found here.
verify_package() {
  local rootfs="$work/build/x86_64/airootfs" kind unit n=0 found leak conf
  for kind in system user; do
    [[ -r "$rootfs/usr/share/bombadil/enable.$kind" ]] || { echo "Error: the image has no list of $kind units to enable" >&2; exit 1; }
    [[ -d "$rootfs/etc/systemd/$kind" ]] || { echo "Error: the image has no /etc/systemd/$kind, so it enables no $kind unit" >&2; exit 1; }
    while read -r unit || [[ -n "$unit" ]]; do
      [[ -z "$unit" || "$unit" == "#"* ]] && continue
      n=$((n + 1))
      # (A find that fails must not end the build without a word: set -e would, in an assignment.)
      found=$(find "$rootfs/etc/systemd/$kind" -path "*.wants/$unit" -type l -print -quit 2>/dev/null || true)
      [[ -n "$found" ]] || { echo "Error: the image does not enable $unit ($kind)" >&2; exit 1; }
    done < "$rootfs/usr/share/bombadil/enable.$kind"
  done
  (( n > 0 )) || { echo "Error: the package lists no units to enable" >&2; exit 1; }
  [[ -L "$rootfs/usr/bin/agentd" ]] || { echo "Error: /usr/bin/agentd is not a link into /usr/share/bombadil/bin" >&2; exit 1; }
  awk '/^\[bombadil\]/ { b = NR } /^\[core\]/ { c = NR } END { exit !(b && c && b < c) }' "$rootfs/etc/pacman.conf" \
    || { echo "Error: /etc/pacman.conf in the image does not name [bombadil] above [core]" >&2; exit 1; }
  # The laptop's host is a server of a build made for the VM tests and of no other: a release that lists it would
  # trust whatever answers at that address. What the image should hold is decided by the test entries of the boot menu
  # (BOMBADIL_TEST_ENTRIES), never by BOMBADIL_DEV_SERVER: that one is what a stray setting in the shell could change.
  conf="$rootfs/etc/pacman.d/bombadil.conf"
  [[ -r "$conf" ]] || { echo "Error: the image has no /etc/pacman.d/bombadil.conf" >&2; exit 1; }
  if grep -qF 10.0.2.2 "$conf"; then
    [[ -n "${BOMBADIL_TEST_ENTRIES:-}" ]] || { echo "Error: /etc/pacman.d/bombadil.conf in the image lists 10.0.2.2, and this is not a test build" >&2; exit 1; }
  elif [[ -n "${BOMBADIL_TEST_ENTRIES:-}" ]]; then
    echo "Error: /etc/pacman.d/bombadil.conf in the image does not list the host of the VM, and this is a test build" >&2; exit 1
  fi
  # The build-time repository is a path on this machine: it must not have leaked into anything the image keeps.
  leak=$(grep -rIlF -- "$work/repo" "$rootfs/etc" "$rootfs/var" "$rootfs/root" 2>/dev/null | head -n 1 || true)
  [[ -z "$leak" ]] || { echo "Error: ${leak#"$rootfs"} mentions the build directory $work/repo" >&2; exit 1; }
  echo "The image holds the package, its units, its commands and its repository entry."
}
verify_package

# A driver set fits only the Linux it was packed with. Both come from the package mirror, moments apart, and one that got
# a new kernel in between makes an image whose NVIDIA driver loads on no computer. That is found here, not on a laptop.
verify_drivers() {
  local rootfs="$work/build/x86_64/airootfs" sets set file files release releases linux
  if [[ -n "${BOMBADIL_NO_DRIVERS:-}" ]]; then
    echo "Note: this image has no driver sets, so it installs without NVIDIA's driver and Broadcom's Wi-Fi driver"; return 0
  fi
  moved() {
    echo "Error: $1. The package mirror changed while the image was being built: build it again." >&2; exit 1
  }
  sets="$rootfs/var/lib/bombadil/drivers"
  releases=$(cd "$rootfs/usr/lib/modules" && printf '%s\n' */vmlinuz)
  release="${releases%/vmlinuz}"
  [[ -f "$rootfs/usr/lib/modules/$release/vmlinuz" ]] || { echo "Error: the image does not have one kernel: $releases" >&2; exit 1; }
  linux=$(cd "$rootfs/var/lib/pacman/local" && printf '%s\n' linux-[0-9]*)
  for set in nvidia broadcom; do
    files=("$sets/$set"/*.pkg.tar.zst)
    [[ -f "${files[0]}" ]] || { echo "Error: the image has no $set driver set" >&2; exit 1; }
    # Asked of the image's own list of packages: with nothing but these files, would they install?
    pacman --config "$work/profile/pacman.conf" --root "$rootfs" --dbpath "$rootfs/var/lib/pacman" --noconfirm \
      -U --print-format '%n' "${files[@]}" >/dev/null || moved "the $set drivers do not fit the packages in the image"
  done
  file=$(printf '%s\n' "$sets"/nvidia/nvidia-open-[0-9]*.pkg.tar.zst)
  releases=$(tar -tf "$file" | sed -n 's|^usr/lib/modules/\([^/]*\)/.*nvidia\.ko.*|\1|p' | sort -u)
  [[ "$releases" == "$release" ]] || moved "NVIDIA's driver is for Linux ${releases:-(none)}, and the image has $release"
  file=$(printf '%s\n' "$sets"/broadcom/linux-headers-[0-9]*.pkg.tar.zst); file="${file##*/linux-headers-}"
  [[ "${file%-*}" == "${linux#linux-}" ]] || moved "the headers are for Linux ${file%-*}, and the image has ${linux#linux-}"
  for set in nvidia broadcom; do
    echo "Driver set $set: $(du -ch "$sets/$set"/*.pkg.tar.zst | awk 'END { print $1 }') on the image, for Linux $release"
  done
}
verify_drivers

# The image trusts the key this build signed with, and checks every update it takes against it. Read back from the tree
# the image was made from: the keyring files hold that key and only that key, the repository file requires a signature,
# the channel is where releases are published, and the copy of the repository on the image verifies.
fingerprints_of() {  # fingerprints_of KEYFILE: the fingerprint of each primary key in it, sorted
  local home; home="$(mktemp -d)"; chmod 700 "$home"
  GNUPGHOME="$home" gpg --batch --with-colons --show-keys "$1" 2>/dev/null \
    | awk -F: '/^pub:/ { want = 1 } /^fpr:/ && want { print $10; want = 0 }' | sort
  rm -rf "$home"
}
verify_signing() {
  local rootfs="$work/build/x86_64/airootfs" keyrings conf chan want have f sign_key keyring_asc
  keyrings="$rootfs/usr/share/pacman/keyrings" conf="$rootfs/etc/pacman.d/bombadil.conf" chan="$rootfs/etc/pacman.d/bombadil-channel"
  # shellcheck source=/dev/null
  . "$work/signing.env"
  for f in bombadil.gpg bombadil-trusted bombadil-revoked; do
    [[ -e "$keyrings/$f" ]] || { echo "Error: the image has no /usr/share/pacman/keyrings/$f, so it would trust no signature of Bombadil's" >&2; exit 1; }
  done
  want="$(fingerprints_of "$keyring_asc")"
  [[ -n "$want" ]] || { echo "Error: could not read a key from $keyring_asc" >&2; exit 1; }
  have="$(fingerprints_of "$keyrings/bombadil.gpg")"
  [[ "$have" == "$want" ]] || { echo "Error: the keyring in the image holds ${have:-no key}, and this build's keyring file holds $want" >&2; exit 1; }
  [[ "$(cut -d: -f1 "$keyrings/bombadil-trusted" | sort)" == "$want" ]] || { echo "Error: the image trusts other keys than the ones in its keyring" >&2; exit 1; }
  grep -qx "$sign_key" <<<"$want" || { echo "Error: the image does not hold the key $sign_key that signed this build" >&2; exit 1; }
  grep -qx 'SigLevel = Required DatabaseRequired' "$conf" || { echo "Error: /etc/pacman.d/bombadil.conf in the image does not require a signature on packages and database" >&2; exit 1; }
  grep -qx 'Include = /etc/pacman.d/bombadil-channel' "$conf" || { echo "Error: /etc/pacman.d/bombadil.conf in the image does not include the channel file" >&2; exit 1; }
  [[ -r "$chan" ]] || { echo "Error: the image has no /etc/pacman.d/bombadil-channel" >&2; exit 1; }
  if [[ -n "${BOMBADIL_RELEASE:-}" ]]; then
    grep -qxF "Server = $BOMBADIL_RELEASES_URL/stable" "$chan" || { echo "Error: the channel file in the image does not name $BOMBADIL_RELEASES_URL/stable" >&2; exit 1; }
    [[ "$(sha256sum < "$keyring_asc")" == "$(sha256sum < "$root/packaging/bombadil-keyring/signing-key.asc")" ]] || { echo "Error: a release must trust packaging/bombadil-keyring/signing-key.asc and no other key" >&2; exit 1; }
  elif grep -q '^Server = https' "$chan" && [[ -z "${BOMBADIL_RELEASES_URL:-}" ]]; then
    echo "Error: the channel file in the image names a server, and this build was given no address for releases" >&2; exit 1
  fi
  "$root/scripts/release/verify-repo.sh" "$rootfs/var/lib/bombadil/repo" "$keyring_asc" >/dev/null \
    || { echo "Error: the copy of the repository on the image does not verify against its own key" >&2; exit 1; }
  echo "The image trusts $(tr '\n' ' ' <<<"$want")and requires it on every update, and holds a signed copy of the repository."
}
verify_signing

# The image is read back and compared with the tree it was made from: a file the image holds wrongly is
# found here, not as a driver that will not load on someone's laptop (see profiledef.sh).
verify_image() {
  local iso rootfs="$work/build/x86_64/airootfs" tmp differ
  iso=$(find "$out" -maxdepth 1 -name 'bombadil-*.iso' -printf '%T@ %p\n' | sort -n | tail -n 1 | cut -d' ' -f2-)
  if [[ $EUID -ne 0 ]] || ! command -v xorriso >/dev/null || [[ ! -d "$rootfs" ]]; then
    echo "Note: the image was not read back (needs root, xorriso and the tree it was made from)"; return 0
  fi
  tmp=$(mktemp -d); mkdir "$tmp/mnt"
  xorriso -osirrox on -indev "$iso" -extract /arch/x86_64/airootfs.erofs "$tmp/airootfs.erofs" >/dev/null 2>&1 \
    || { echo "Note: could not take the image out of $iso; not read back"; rm -rf "$tmp"; return 0; }
  if ! mount -t erofs -o ro,loop "$tmp/airootfs.erofs" "$tmp/mnt" 2>/dev/null; then
    echo "Note: this system cannot mount the image; it was not read back"; rm -rf "$tmp"; return 0
  fi
  differ=$(diff -rq "$rootfs" "$tmp/mnt" 2>&1 | grep ' differ$' || true)
  umount "$tmp/mnt"; rm -rf "$tmp"
  if [[ -n "$differ" ]]; then
    echo "Error: the image does not hold these files as they were:" >&2; head -n 20 <<<"$differ" >&2; exit 1
  fi
  echo "The image was read back and matches the tree it was made from."
}
verify_image
echo "ISO in $out"
