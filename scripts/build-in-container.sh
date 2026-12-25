#!/usr/bin/env bash
# Build the ISO from any Linux with Docker (or Podman): runs scripts/build-iso.sh inside an
# archlinux container with archiso installed. Output lands in ./out like the native build.
#
#   scripts/build-in-container.sh
#   BOMBADIL_TEST_ENTRIES=1 scripts/build-in-container.sh     for the VM tests: adds the boot entries they use
#   BOMBADIL_NO_DRIVERS=1 scripts/build-in-container.sh       without the NVIDIA and Broadcom driver sets: about 490 MB
#                                                             smaller, for a quick test build
#   scripts/build-in-container.sh package                     only the package, as a pacman repository in ./out/repo
#                                                             (BOMBADIL_COMMIT, BOMBADIL_PKGREL and BOMBADIL_PKGVER choose
#                                                             what it says it is; MODE=update of scripts/test-vm.sh uses it)
#   BOMBADIL_DEV_SERVER=1 scripts/build-in-container.sh package
#                                                             a package whose repository file also lists the test VM's
#                                                             host (10.0.2.2:8123). Only the package build is given the
#                                                             switch: an image build with BOMBADIL_TEST_ENTRIES=1 sets it
#                                                             itself, and one without is a release, which never lists it
#
# Signing (docs/architecture/releases.md): every build is signed. With none of the BOMBADIL_SIGN_* settings, a development key is made
# in out/dev-signing on the first build and signs every build after it, which is what the test VMs and the laptop VM use. A release
# sets BOMBADIL_RELEASE, BOMBADIL_RELEASES_URL, BOMBADIL_SIGN_KEY and BOMBADIL_GNUPGHOME (the host folder that holds the key's secret,
# which the container sees as /bombadil-gnupg). BOMBADIL_REUSE_DIR names a folder of packages that are already published: one this
# build would make again under the same name is taken from there as it is (scripts/build-package.sh says why).
# A release image is built in two runs, so that the key is never in the container that installs npm packages as root:
#   BOMBADIL_RELEASE=1 ... BOMBADIL_GNUPGHOME=... scripts/build-in-container.sh package      builds and signs, in out/repo
#   BOMBADIL_RELEASE=1 ... BOMBADIL_SIGN_KEY=FPR BOMBADIL_PREBUILT_REPO=out/repo scripts/build-in-container.sh
#                                                              builds the image from them, with no key (build-iso.sh checks them)
#
# Behind an HTTP(S) proxy, export HTTPS_PROXY (and SSL_CERT_FILE for a private CA) and set
# BOMBADIL_HOST_NET=1 if the proxy listens on localhost; both are passed through to pacman.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
runtime="${CONTAINER_RUNTIME:-$(command -v docker || command -v podman)}"
image="${BOMBADIL_BUILD_IMAGE:-archlinux:base}"
mkdir -p "$root/out"

args=(--rm --privileged -v "$root:/src" -w /src -e SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$root" log -1 --format=%ct 2>/dev/null || date +%s)}")
# The commit is read here: inside the container the checkout belongs to another user, and git refuses to read it.
args+=(-e BOMBADIL_COMMIT="${BOMBADIL_COMMIT:-$(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo unknown)}")
# The package's release number counts the commits, so each build of a later commit is an update of the one before.
args+=(-e BOMBADIL_PKGREL="${BOMBADIL_PKGREL:-$(git -C "$root" rev-list --count HEAD 2>/dev/null || echo 1)}")
[[ "${BOMBADIL_PKGVER:-}" ]] && args+=(-e BOMBADIL_PKGVER="$BOMBADIL_PKGVER")
[[ "${BOMBADIL_HOST_NET:-}" ]] && args+=(--network host)
[[ "${BOMBADIL_TEST_ENTRIES:-}" ]] && args+=(-e BOMBADIL_TEST_ENTRIES="$BOMBADIL_TEST_ENTRIES")
[[ "${BOMBADIL_NO_DRIVERS:-}" ]] && args+=(-e BOMBADIL_NO_DRIVERS="$BOMBADIL_NO_DRIVERS")
# The switch goes only to the build of a package: an image build decides it from BOMBADIL_TEST_ENTRIES (see build-iso.sh),
# so one left in the shell cannot reach a release.
[[ "${BOMBADIL_DEV_SERVER:-}" && "${1:-iso}" == package ]] && args+=(-e BOMBADIL_DEV_SERVER="$BOMBADIL_DEV_SERVER")
for v in BOMBADIL_RELEASE BOMBADIL_RELEASES_URL BOMBADIL_SIGN_KEY; do
  [[ "${!v:-}" ]] && args+=(-e "$v=${!v}")
done
if [[ "${BOMBADIL_GNUPGHOME:-}" ]]; then
  [[ -d "$BOMBADIL_GNUPGHOME" ]] || { echo "BOMBADIL_GNUPGHOME ($BOMBADIL_GNUPGHOME) is not a folder" >&2; exit 2; }
  args+=(-v "$BOMBADIL_GNUPGHOME:/bombadil-gnupg" -e BOMBADIL_GNUPGHOME=/bombadil-gnupg)
fi
if [[ "${BOMBADIL_REUSE_DIR:-}" ]]; then
  [[ -d "$BOMBADIL_REUSE_DIR" ]] || { echo "BOMBADIL_REUSE_DIR ($BOMBADIL_REUSE_DIR) is not a folder" >&2; exit 2; }
  args+=(-v "$BOMBADIL_REUSE_DIR:/bombadil-published:ro" -e BOMBADIL_REUSE_DIR=/bombadil-published)
fi
if [[ "${BOMBADIL_PREBUILT_REPO:-}" ]]; then
  [[ "${1:-iso}" == iso ]] || { echo "BOMBADIL_PREBUILT_REPO is for the image build" >&2; exit 2; }
  [[ -z "${BOMBADIL_GNUPGHOME:-}" ]] || { echo "BOMBADIL_PREBUILT_REPO and BOMBADIL_GNUPGHOME are both set: an image built from signed packages is built with no key" >&2; exit 2; }
  [[ -d "$BOMBADIL_PREBUILT_REPO" ]] || { echo "BOMBADIL_PREBUILT_REPO ($BOMBADIL_PREBUILT_REPO) is not a folder" >&2; exit 2; }
  prebuilt="$(cd "$BOMBADIL_PREBUILT_REPO" && pwd)"
  [[ "$prebuilt" == "$root/out/"* ]] || { echo "BOMBADIL_PREBUILT_REPO has to be a folder of the checkout's out/ (the container sees the checkout)" >&2; exit 2; }
  args+=(-e BOMBADIL_PREBUILT_REPO="/src/${prebuilt#"$root/"}")
fi
[[ -z "${BOMBADIL_DEV_KEY_DIR:-}" ]] || { echo "BOMBADIL_DEV_KEY_DIR is not passed into the container: the development key lives in out/dev-signing" >&2; exit 2; }
for v in HTTP_PROXY HTTPS_PROXY http_proxy https_proxy NO_PROXY no_proxy; do
  [[ "${!v:-}" ]] && args+=(-e "$v=${!v}")
done
if [[ "${SSL_CERT_FILE:-}" ]]; then
  args+=(-v "$SSL_CERT_FILE:/etc/bombadil-ca.crt:ro" -e SSL_CERT_FILE=/etc/bombadil-ca.crt -e CURL_CA_BUNDLE=/etc/bombadil-ca.crt -e NODE_EXTRA_CA_CERTS=/etc/bombadil-ca.crt)
fi
[[ -d "${PACMAN_CACHE:-}" ]] && args+=(-v "$PACMAN_CACHE:/var/cache/pacman/pkg")

case "${1:-iso}" in
  iso) steps='
    pacman -Syu --noconfirm --needed archiso git nodejs npm fakeroot binutils
    WORK=/tmp/bombadil-work OUT=/src/out /src/scripts/build-iso.sh
  ' ;;
  package) steps='
    pacman -Syu --noconfirm --needed fakeroot binutils
    WORK=/tmp/bombadil-work /src/scripts/build-package.sh /src/out/repo
  ' ;;
  *) echo "usage: $0 [package]" >&2; exit 2 ;;
esac

exec "$runtime" run "${args[@]}" "$image" bash -euo pipefail -c "$steps"
