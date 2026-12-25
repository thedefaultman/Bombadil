#!/usr/bin/env bash
# Runs tests/repo/e2e.sh in a throwaway Arch container (Docker or Podman): real pacman, real signatures, the whole path of an
# update from a repository that scripts/build-package.sh made. About a minute, and a network for the container's own packages.
#
#   tests/repo/run.sh
#
# Behind an HTTP(S) proxy, export HTTPS_PROXY (and SSL_CERT_FILE for a private CA) and set BOMBADIL_HOST_NET=1 if the proxy
# listens on localhost, as for scripts/build-in-container.sh.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
runtime="${CONTAINER_RUNTIME:-$(command -v docker || command -v podman)}"
image="${BOMBADIL_BUILD_IMAGE:-archlinux:base}"

args=(--rm -v "$root:/src" -w /src)
[[ "${BOMBADIL_HOST_NET:-}" ]] && args+=(--network host)
for v in HTTP_PROXY HTTPS_PROXY http_proxy https_proxy NO_PROXY no_proxy; do
  [[ "${!v:-}" ]] && args+=(-e "$v=${!v}")
done
if [[ "${SSL_CERT_FILE:-}" ]]; then
  args+=(-v "$SSL_CERT_FILE:/etc/bombadil-ca.crt:ro" -e SSL_CERT_FILE=/etc/bombadil-ca.crt -e CURL_CA_BUNDLE=/etc/bombadil-ca.crt)
fi
[[ -n "${PACMAN_CACHE:-}" && -d "$PACMAN_CACHE" ]] && args+=(-v "$PACMAN_CACHE:/var/cache/pacman/pkg")

exec "$runtime" run "${args[@]}" "$image" bash -euo pipefail -c '
  pacman -Syu --noconfirm --needed fakeroot binutils git python >/dev/null
  /src/tests/repo/e2e.sh
'
