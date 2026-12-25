#!/usr/bin/env bash
# Puts Bombadil's packages where computers read them: a channel is a GitHub release that holds a pacman repository, and
# the address in /etc/pacman.d/bombadil-channel is that release's download folder (docs/architecture/releases.md).
# Only the release workflows run this, with a token that may write to the repository's releases; nothing here signs, so a
# publish needs no key: it passes on files that were signed when they were built, and checks them again first.
#
#   scripts/release/publish.sh build REPO_DIR    a build of main goes to the testing channel (REPO_DIR is scripts/build-package.sh's)
#   scripts/release/publish.sh promote ID        a build that testing already holds goes to the stable channel
#
# Environment: GH_TOKEN (for gh), GITHUB_REPOSITORY (OWNER/REPO), BOMBADIL_COMMIT (the full hash of the commit that was
# built, for build; default HEAD), BOMBADIL_KEEP_BUILDS (how many builds a channel keeps, default 5), BOMBADIL_KEYRING_ASC
# (the public key every file has to be signed by; default packaging/bombadil-keyring/signing-key.asc, as the tests change it).
#
# The order is what keeps computers working while it runs:
#   1. the packages and the databases under the build's own name go up first. A package file is never replaced: a file
#      that is there already has to be the same bytes, or the publish stops, because the database of a channel holds its
#      checksum;
#   2. then bombadil.db and bombadil.files with their signatures replace the channel's current ones, which is the moment
#      the channel moves. They go up as real copies, because a release has no links;
#   3. then builds.json, and last the files that no kept build uses any more are deleted.
# A computer that reads between the two database files sees a signature that does not match and refuses: it tries again
# on its next update, and has installed nothing.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY (OWNER/REPO) is not set}"
keep="${BOMBADIL_KEEP_BUILDS:-5}"
channels="$root/scripts/release/channels.py"
keyring_asc="${BOMBADIL_KEYRING_ASC:-$root/packaging/bombadil-keyring/signing-key.asc}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

die() { echo "Error: $*" >&2; exit 1; }
now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

ensure_release() {  # ensure_release TAG TITLE [gh flags]: the release is made once, and then only gets files
  local tag="$1" title="$2"; shift 2
  gh release view "$tag" --repo "$repo" >/dev/null 2>&1 && return 0
  gh release create "$tag" --repo "$repo" --target "${BOMBADIL_COMMIT:-$(git -C "$root" rev-parse HEAD)}" --title "$title" "$@" \
    --notes "Bombadil's $tag packages, as a pacman repository. This is a download folder that computers read through /etc/pacman.d/bombadil-channel, not a version to download by hand. How the channels work: docs/architecture/releases.md in the repository."
}

asset_names() {  # asset_names TAG
  local id
  id="$(gh api "repos/$repo/releases/tags/$1" --jq .id)"
  gh api "repos/$repo/releases/$id/assets?per_page=100" --jq '.[].name'
}

fetch_builds() {  # fetch_builds TAG: the channel's builds.json as $work/TAG.json, and no file when it has none yet
  local d="$work/dl-$1"
  rm -rf "$d" "$work/$1.json"; mkdir -p "$d"
  gh release download "$1" --repo "$repo" --pattern builds.json --dir "$d" >/dev/null 2>&1 || true
  if [[ -f "$d/builds.json" ]]; then mv "$d/builds.json" "$work/$1.json"; fi
}

upload_new() {  # upload_new TAG DIR NAME...: files that are not on the release yet; one that is has to be the same file
  local tag="$1" dir="$2" have name; shift 2
  local new=()
  have="$(asset_names "$tag")"
  mkdir -p "$work/there"
  for name in "$@"; do
    [[ -s "$dir/$name" ]] || die "$name is not in $dir"
    if grep -qxF -- "$name" <<<"$have"; then
      rm -f "$work/there/$name"
      gh release download "$tag" --repo "$repo" --pattern "$name" --dir "$work/there" >/dev/null
      [[ "$(sha256sum < "$work/there/$name")" == "$(sha256sum < "$dir/$name")" ]] \
        || die "$name is already published, with other contents. A file never changes under its name, so this stops: make a build with another release number."
    else
      new+=("$dir/$name")
    fi
  done
  if (( ${#new[@]} )); then gh release upload "$tag" --repo "$repo" "${new[@]}"; fi
}

# put_files TAG DIR ID: DIR holds one build as scripts/build-package.sh leaves it. Moves the channel to it, and sets
# pkg and kpkg to the names of its two packages, for what is recorded next.
put_files() {
  local tag="$1" dir="$2" id="$3" stage="$work/stage-$1" kind name
  pkg="$(cd "$dir" && printf '%s\n' bombadil-[0-9]*-x86_64.pkg.tar.zst | head -n 1)"
  kpkg="$(cd "$dir" && printf '%s\n' bombadil-keyring-*-any.pkg.tar.zst | head -n 1)"
  [[ -f "$dir/$pkg" && -f "$dir/$kpkg" ]] || die "$dir holds no bombadil and bombadil-keyring package"
  [[ "$pkg" == "bombadil-$id-x86_64.pkg.tar.zst" ]] || die "the package in $dir is $pkg, and the build is $id"

  # Nothing is trusted because it is here: a channel only ever holds what the key in the repository signed.
  "$root/scripts/release/verify-repo.sh" "$dir" "$keyring_asc" >/dev/null

  rm -rf "$stage"; mkdir -p "$stage/db"
  for name in "$pkg" "$kpkg"; do cp -L "$dir/$name" "$dir/$name.sig" "$stage/"; done
  for kind in db files; do
    cp -L "$dir/bombadil.$kind.tar.zst" "$stage/repo-$id.$kind.tar.zst"
    cp -L "$dir/bombadil.$kind.tar.zst.sig" "$stage/repo-$id.$kind.tar.zst.sig"
    cp -L "$dir/bombadil.$kind.tar.zst" "$stage/db/bombadil.$kind"
    cp -L "$dir/bombadil.$kind.tar.zst.sig" "$stage/db/bombadil.$kind.sig"
  done

  upload_new "$tag" "$stage" "$pkg" "$pkg.sig" "$kpkg" "$kpkg.sig" \
    "repo-$id.db.tar.zst" "repo-$id.db.tar.zst.sig" "repo-$id.files.tar.zst" "repo-$id.files.tar.zst.sig"
  gh release upload "$tag" --repo "$repo" --clobber \
    "$stage/db/bombadil.db" "$stage/db/bombadil.db.sig" "$stage/db/bombadil.files" "$stage/db/bombadil.files.sig"
}

# finish TAG ID: the channel's builds.json, which names the build, goes up; then the files no kept build uses are deleted.
finish() {
  local tag="$1" id="$2" gone name
  gone="$("$channels" prune "$work/$tag.json" --keep "$keep")"
  mkdir -p "$work/up-$tag"; cp "$work/$tag.json" "$work/up-$tag/builds.json"
  gh release upload "$tag" --repo "$repo" --clobber "$work/up-$tag/builds.json"
  while IFS= read -r name; do
    [[ -n "$name" ]] || continue
    gh release delete-asset "$tag" "$name" --repo "$repo" --yes || true
  done <<<"$gone"
  echo "The $tag channel now holds $id: https://github.com/$repo/releases/download/$tag/"
}

case "${1:-}" in
  build)
    [[ $# == 2 ]] || die "usage: $0 build REPO_DIR"
    # The build, as real files: a folder that came through an upload has no links, and a release has none.
    src="$(cd "$2" && pwd)"; dir="$work/build"; mkdir -p "$dir"
    for f in "$src"/*.pkg.tar.* "$src"/bombadil.db.tar.* "$src"/bombadil.files.tar.*; do [[ -e "$f" ]] && cp -L "$f" "$dir/"; done
    ln -sf bombadil.db.tar.zst "$dir/bombadil.db"; ln -sf bombadil.files.tar.zst "$dir/bombadil.files"
    commit="${BOMBADIL_COMMIT:-$(git -C "$root" rev-parse HEAD)}"
    [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || die "BOMBADIL_COMMIT is the full hash of the commit that was built"
    pkg="$(cd "$dir" && printf '%s\n' bombadil-[0-9]*-x86_64.pkg.tar.zst | head -n 1)"
    id="${pkg#bombadil-}"; id="${id%-x86_64.pkg.tar.zst}"
    ensure_release testing "Bombadil packages: testing" --prerelease --latest=false
    fetch_builds testing
    if ! "$channels" newer "$work/testing.json" "$id"; then
      echo "Nothing is published: a later build is already in testing, and a channel does not go back."
      exit 0
    fi
    put_files testing "$dir" "$id"
    "$channels" record "$work/testing.json" --channel testing --id "$id" --commit "$commit" --built-at "$(now)" \
      --package "$pkg" --keyring "$kpkg"
    finish testing "$id"
    ;;
  promote)
    [[ $# == 2 ]] || die "usage: $0 promote ID"
    id="$2"
    fetch_builds testing
    [[ -f "$work/testing.json" ]] || die "the testing channel has no builds"
    names="$("$channels" files "$work/testing.json" "$id")" || die "the testing channel has no build $id"
    mkdir -p "$work/from"
    while IFS= read -r name; do
      gh release download testing --repo "$repo" --pattern "$name" --dir "$work/from" >/dev/null
    done <<<"$names"
    # The build as scripts/build-package.sh leaves it: its databases are under the build's own name in testing.
    mkdir -p "$work/build"
    while IFS= read -r name; do
      case "$name" in
        repo-"$id".*) cp "$work/from/$name" "$work/build/bombadil.${name#repo-"$id".}" ;;
        *) cp "$work/from/$name" "$work/build/$name" ;;
      esac
    done <<<"$names"
    ln -sf bombadil.db.tar.zst "$work/build/bombadil.db"; ln -sf bombadil.files.tar.zst "$work/build/bombadil.files"
    ensure_release stable "Bombadil packages: stable" --latest=false
    fetch_builds stable
    if ! "$channels" newer "$work/stable.json" "$id"; then
      echo "Nothing is published: stable already holds a later build, and a channel does not go back."
      exit 0
    fi
    put_files stable "$work/build" "$id"
    "$channels" copy "$work/testing.json" "$id" "$work/stable.json" --channel stable --promoted-at "$(now)"
    finish stable "$id"
    ;;
  *) die "usage: $0 build REPO_DIR | promote ID" ;;
esac
