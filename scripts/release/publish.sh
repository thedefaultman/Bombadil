#!/usr/bin/env bash
# Puts Bombadil's packages where computers read them: a channel is a GitHub release that holds a pacman repository, and
# the address in /etc/pacman.d/bombadil-channel is that release's download folder (docs/architecture/releases.md).
# Only the release workflows run this, with a token that may write to the repository's releases; nothing here signs, so a
# publish needs no key: it passes on files that were signed when they were built, and checks them again first.
#
#   scripts/release/publish.sh build REPO_DIR    a build of main goes to the testing channel (REPO_DIR is scripts/build-package.sh's)
#   scripts/release/publish.sh promote ID        a build that testing already holds goes to the stable channel
#   scripts/release/publish.sh builds TAG FILE   the builds.json of a channel, as FILE (an empty list for a channel with none)
#
# Environment: GH_TOKEN (for gh), GITHUB_REPOSITORY (OWNER/REPO), BOMBADIL_COMMIT (the full hash of the commit that was
# built, for build; default HEAD), BOMBADIL_KEEP_BUILDS (how many builds a channel keeps, default 5), BOMBADIL_KEYRING_ASC
# (the public key every file has to be signed by; default packaging/bombadil-keyring/signing-key.asc, as the tests change it).
# The tests also set BOMBADIL_NOW (the clock), BOMBADIL_RETRY_SLEEP (seconds between tries of a download) and BOMBADIL_SOAK_DAYS.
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
#
# A channel's builds.json is read before anything changes, and a read that fails is an error: "this channel has no
# builds.json" is decided from the list of the release's files and never from a failed download, so a flaky answer cannot
# make a channel forget its builds or go back. A build that builds.json already names is not published again (a run of
# the workflow that is repeated finds it there): only its two packages are checked to be the files that were published.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY (OWNER/REPO) is not set}"
keep="${BOMBADIL_KEEP_BUILDS:-5}"
channels="$root/scripts/release/channels.py"
keyring_asc="${BOMBADIL_KEYRING_ASC:-$root/packaging/bombadil-keyring/signing-key.asc}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

die() { echo "Error: $*" >&2; exit 1; }
now() { echo "${BOMBADIL_NOW:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"; }   # BOMBADIL_NOW: the tests' clock

ensure_release() {  # ensure_release TAG TITLE [gh flags]: the release is made once, and then only gets files
  local tag="$1" title="$2"; shift 2
  gh release view "$tag" --repo "$repo" >/dev/null 2>&1 && return 0
  gh release create "$tag" --repo "$repo" --target "${BOMBADIL_COMMIT:-$(git -C "$root" rev-parse HEAD)}" --title "$title" "$@" \
    --notes "Bombadil's $tag packages, as a pacman repository. This is a download folder that computers read through /etc/pacman.d/bombadil-channel, not a version to download by hand. How the channels work: docs/architecture/releases.md in the repository."
}

asset_names() {  # asset_names TAG: every file of the release, one a line (a failure ends the run)
  local id names
  id="$(gh api "repos/$repo/releases/tags/$1" --jq .id)" || die "cannot read the release $1"
  names="$(gh api "repos/$repo/releases/$id/assets?per_page=100" --paginate --jq '.[].name')" || die "cannot list the files of the release $1"
  printf '%s\n' "$names"
}

# gh, again a few times when it fails: the release API and its downloads answer with an error now and then.
retry() {
  local n
  for n in 1 2 3; do "$@" && return 0; (( n == 3 )) || sleep $((n * ${BOMBADIL_RETRY_SLEEP:-5})); done
  return 1
}

fetch_builds() {  # fetch_builds TAG: the channel's builds.json as $work/TAG.json, and no file when the release has none yet
  local d="$work/dl-$1" names
  rm -rf "$d" "$work/$1.json"; mkdir -p "$d"
  names="$(asset_names "$1")"   # (an assignment, so that a failure ends the run: inside a here-string it would not)
  if grep -qxF builds.json <<<"$names"; then
    retry gh release download "$1" --repo "$repo" --pattern builds.json --dir "$d" >/dev/null || die "cannot download builds.json of the $1 channel: nothing is changed"
    mv "$d/builds.json" "$work/$1.json"
  fi
}

# channels.py newer: 0 when no later build is there, 1 when one is, anything else is an error that stops the run.
no_later_build() {  # no_later_build FILE ID
  local rc=0
  "$channels" newer "$@" || rc=$?
  case "$rc" in 0) return 0 ;; 1) return 1 ;; *) die "channels.py cannot read $1 (status $rc): nothing is changed" ;; esac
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

# stage_build TAG DIR ID: DIR holds one build as scripts/build-package.sh leaves it. Checks it and lays out what goes up in
# $work/stage-TAG: the two packages with their signatures, the databases under the build's own name, and in db/ the databases
# as the channel's current ones. Sets pkg and kpkg to the names of its two packages, for what is recorded next.
stage_build() {
  local tag="$1" dir="$2" id="$3" stage="$work/stage-$1" kind name
  pkg="$(cd "$dir" && printf '%s\n' bombadil-[0-9]*-any.pkg.tar.zst | head -n 1)"
  kpkg="$(cd "$dir" && printf '%s\n' bombadil-keyring-*-any.pkg.tar.zst | head -n 1)"
  [[ -f "$dir/$pkg" && -f "$dir/$kpkg" ]] || die "$dir holds no bombadil and bombadil-keyring package"
  [[ "$pkg" == "bombadil-$id-any.pkg.tar.zst" ]] || die "the package in $dir is $pkg, and the build is $id"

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
}

# put_files TAG DIR ID [replace]: moves the channel to the build. The databases under the build's own name (repo-ID.*) are
# made again by every run of the build (repo-add does not make the same bytes twice), and nothing names them until
# builds.json does: with "replace" a run that stopped halfway and is made again puts them up anew; without it (a promotion,
# which takes them from the testing channel) they have to be the files that are there.
put_files() {
  local tag="$1" dir="$2" id="$3" replace="${4:-}" stage="$work/stage-$1"
  stage_build "$tag" "$dir" "$id"
  upload_new "$tag" "$stage" "$pkg" "$pkg.sig" "$kpkg" "$kpkg.sig"
  if [[ -n "$replace" ]]; then
    gh release upload "$tag" --repo "$repo" --clobber \
      "$stage/repo-$id.db.tar.zst" "$stage/repo-$id.db.tar.zst.sig" "$stage/repo-$id.files.tar.zst" "$stage/repo-$id.files.tar.zst.sig"
  else
    upload_new "$tag" "$stage" "repo-$id.db.tar.zst" "repo-$id.db.tar.zst.sig" "repo-$id.files.tar.zst" "repo-$id.files.tar.zst.sig"
  fi
  gh release upload "$tag" --repo "$repo" --clobber \
    "$stage/db/bombadil.db" "$stage/db/bombadil.db.sig" "$stage/db/bombadil.files" "$stage/db/bombadil.files.sig"
}

# finish TAG ID: the channel's builds.json, which names the build, goes up; then the files no kept build uses are deleted.
finish() {
  local tag="$1" id="$2" gone name flags=()
  # Testing also keeps the newest build that is old enough to promote, however many builds came after it.
  [[ "$tag" == testing ]] && flags=(--now "$(now)" --soak-days "${BOMBADIL_SOAK_DAYS:-3}")
  gone="$("$channels" prune "$work/$tag.json" --keep "$keep" "${flags[@]}")"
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
    pkg="$(cd "$dir" && printf '%s\n' bombadil-[0-9]*-any.pkg.tar.zst | head -n 1)"
    [[ -f "$dir/$pkg" ]] || die "$src holds no bombadil package"
    id="${pkg#bombadil-}"; id="${id%-any.pkg.tar.zst}"
    ensure_release testing "Bombadil packages: testing" --prerelease --latest=false
    fetch_builds testing
    if "$channels" has "$work/testing.json" "$id"; then
      # A run that is made again finds its build there: the two packages have to be the files that were published, and nothing else changes.
      stage_build testing "$dir" "$id"
      upload_new testing "$work/stage-testing" "$pkg" "$pkg.sig" "$kpkg" "$kpkg.sig"
      echo "Nothing to publish: testing holds the build $id already."
      exit 0
    fi
    if ! no_later_build "$work/testing.json" "$id"; then
      echo "Nothing is published: a later build is already in testing, and a channel does not go back."
      exit 0
    fi
    put_files testing "$dir" "$id" replace
    "$channels" record "$work/testing.json" --channel testing --id "$id" --commit "$commit" --built-at "$(now)" \
      --package "$pkg" --keyring "$kpkg"
    finish testing "$id"
    ;;
  promote)
    [[ $# == 2 ]] || die "usage: $0 promote ID"
    id="$2"
    gh release view testing --repo "$repo" >/dev/null 2>&1 || die "the testing channel has no builds"
    fetch_builds testing
    [[ -f "$work/testing.json" ]] || die "the testing channel has no builds"
    names="$("$channels" files "$work/testing.json" "$id")" || die "the testing channel has no build $id"
    mkdir -p "$work/from"
    while IFS= read -r name; do
      retry gh release download testing --repo "$repo" --pattern "$name" --dir "$work/from" >/dev/null || die "cannot download $name from the testing channel"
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
    if "$channels" has "$work/stable.json" "$id"; then
      echo "Nothing to publish: stable holds the build $id already."
      exit 0
    fi
    if ! no_later_build "$work/stable.json" "$id"; then
      echo "Nothing is published: stable already holds a later build, and a channel does not go back."
      exit 0
    fi
    put_files stable "$work/build" "$id"
    "$channels" copy "$work/testing.json" "$id" "$work/stable.json" --channel stable --promoted-at "$(now)"
    finish stable "$id"
    ;;
  builds)
    [[ $# == 3 ]] || die "usage: $0 builds TAG FILE"
    if ! gh api "repos/$repo/releases/tags/$2" >/dev/null 2>&1; then echo '{"builds": []}' > "$3"; exit 0; fi
    fetch_builds "$2"
    if [[ -f "$work/$2.json" ]]; then cp "$work/$2.json" "$3"; else echo '{"builds": []}' > "$3"; fi
    ;;
  *) die "usage: $0 build REPO_DIR | promote ID | builds TAG FILE" ;;
esac
