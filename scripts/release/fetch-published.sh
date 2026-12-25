#!/usr/bin/env bash
# The packages a channel already holds, as files in a folder: what BOMBADIL_REUSE_DIR is given, so that a build that would
# make a package again under the name of one that is published takes the published one, signature and all
# (scripts/build-package.sh says why). Run by the release workflows.
#
#   scripts/release/fetch-published.sh DIR [TAG]      TAG defaults to testing
#
# Environment: GH_TOKEN (for gh), GITHUB_REPOSITORY (OWNER/REPO). A channel that does not exist yet has nothing, and that is
# fine. Any other failure ends it: a build that went on with an empty folder would make its own packages under the names of the
# published ones, and the publish would then stop on "already published, with other contents".
set -euo pipefail
dir="${1:?usage: $0 DIR [TAG]}"
tag="${2:-testing}"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY (OWNER/REPO) is not set}"
die() { echo "Error: $*" >&2; exit 1; }
mkdir -p "$dir"

out="$(gh api "repos/$repo/releases/tags/$tag" --jq .id 2>&1)" || {
  if grep -q 'HTTP 404' <<<"$out"; then echo "Nothing is published yet: there is no $tag release."; exit 0; fi
  die "cannot read the $tag release: $out"
}
names="$(gh api "repos/$repo/releases/$out/assets?per_page=100" --paginate --jq '.[].name')" || die "cannot list the files of the $tag release"
n=0
while IFS= read -r name; do
  case "$name" in bombadil-*.pkg.tar.*) ;; *) continue ;; esac
  for try in 1 2 3; do
    if gh release download "$tag" --repo "$repo" --pattern "$name" --dir "$dir" --clobber >/dev/null 2>&1; then break; fi
    (( try < 3 )) || die "cannot download $name from the $tag release"
    sleep $((try * ${BOMBADIL_RETRY_SLEEP:-5}))
  done
  n=$((n + 1))
done <<<"$names"
echo "$n published files of the $tag release are in $dir."
