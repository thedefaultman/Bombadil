#!/usr/bin/env bash
# Put the driver sets on the image. A driver only some computers need must not be on every machine: nvidia-utils switches
# nouveau off, and broadcom-wl-dkms switches off the drivers most Broadcom chips use. So they ride on the stick as package
# files, and the installer adds a set to a computer that has the hardware (the live stick adds Broadcom's by itself).
#
#   scripts/driver-sets.sh PROFILE       PROFILE is the archiso profile scripts/build-iso.sh has put together
#
# A set lands in PROFILE/airootfs/var/lib/bombadil/drivers/SET/: its packages and everything they pull in that the image
# does not have, so it installs with no network. The file `packages` beside them names the ones that were asked for.
# pacman works both lists out against a database of its own with the profile's pacman.conf, as mkarchiso does later.
#
# Environment:
#   BOMBADIL_NO_DRIVERS=1   leave the sets out (quick test builds: they are about 490 MB)
#   BOMBADIL_PKG_CACHE      where packages are kept between builds (default /var/cache/pacman/pkg, as for mkarchiso)
#   WORK                    scratch space (default /tmp/bombadil-work)
set -euo pipefail

SETS=(nvidia broadcom)
declare -A SET_PACKAGES=(
  [nvidia]="nvidia-open nvidia-utils libva-nvidia-driver"
  # The headers are what the module is built against on the computer; dkms, gcc and make come with the package.
  [broadcom]="broadcom-wl-dkms linux-headers"
)

die() { echo "Error: $*" >&2; exit 1; }

[[ $# == 1 && -r "$1/pacman.conf" && -r "$1/packages.x86_64" ]] || { echo "usage: $0 PROFILE" >&2; exit 2; }
profile="$1"
dest="$profile/airootfs/var/lib/bombadil/drivers"
rm -rf "$dest"
if [[ -n "${BOMBADIL_NO_DRIVERS:-}" ]]; then
  echo "Note: BOMBADIL_NO_DRIVERS is set, so this image has no driver sets (NVIDIA, Broadcom Wi-Fi)"
  exit 0
fi

work="${WORK:-/tmp/bombadil-work}"
db="$work/drivers-db"
rm -rf "$db"; mkdir -p "$db"
cache="${BOMBADIL_PKG_CACHE:-/var/cache/pacman/pkg}"
[[ -d "$cache" && -w "$cache" ]] || { cache="$work/drivers-cache"; mkdir -p "$cache"; }

pac() { pacman --config "$profile/pacman.conf" --dbpath "$db" --cachedir "$cache" --noconfirm "$@"; }

# "name file" for each package of a closure, from the image's list and then the names given. The image's come first, so
# what it has answers what a set needs before pacman picks a provider of its own.
closure() { pac -Sp --print-format '%n %f' "${image_packages[@]}" "$@"; }

mapfile -t image_packages < <(sed 's/#.*//' "$profile/packages.x86_64" | awk 'NF { print $1 }')
(( ${#image_packages[@]} )) || die "$profile/packages.x86_64 lists no packages"
pac -Sy >/dev/null || die "the package lists could not be downloaded"
on_image=$(closure) || die "pacman cannot work out what the image's own packages pull in"

for set in "${SETS[@]}"; do
  read -ra asked <<<"${SET_PACKAGES[$set]}"
  both=$(closure "${asked[@]}") || die "pacman cannot put the $set drivers beside the image's packages"
  names=(); files=()
  while read -r name file; do names+=("$name"); files+=("$file"); done \
    < <(awk 'NR == FNR { have[$1]; next } !($1 in have)' <(printf '%s\n' "$on_image") <(printf '%s\n' "$both"))
  for name in "${asked[@]}"; do
    [[ " ${names[*]} " == *" $name "* ]] || die "$name is in the image's own packages, so the $set set does not hold it"
  done
  # -dd: the list is complete already. Without it pacman downloads the image's packages again, as if nothing were there.
  pac -Swdd "${names[@]}" >/dev/null || die "the $set drivers could not be downloaded"
  mkdir -p "$dest/$set"
  for file in "${files[@]}"; do
    [[ -f "$cache/$file" ]] || die "pacman downloaded no $file"
    cp -L "$cache/$file" "$dest/$set/$file"
  done
  printf '%s\n' "${asked[@]}" >"$dest/$set/packages"
  printf 'Driver set %s: %d packages, %s (%s)\n' "$set" "${#names[@]}" \
    "$(du -ch "$dest/$set"/*.pkg.tar.* | awk 'END { print $1 }')" "${names[*]}"
done
rm -rf "$db"
# The installer, and pacman's own download user, read these on the image.
chmod 755 "$profile/airootfs/var" "$profile/airootfs/var/lib" "$profile/airootfs/var/lib/bombadil"
chmod -R u=rwX,go=rX "$dest"
