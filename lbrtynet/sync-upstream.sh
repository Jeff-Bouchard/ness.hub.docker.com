#!/usr/bin/env bash
# sync-upstream.sh — pull current LBRTYnet sources from GitLab and show
# exactly what changed against the vendored tree. Bash, Git Bash OK.
#
#   ./sync-upstream.sh              # compare against upstream master
#   ./sync-upstream.sh <ref>        # compare against a branch/tag/commit
#   ./sync-upstream.sh <ref> --apply  # replace upstream/ with that ref
#
# The vendored tree carries [fix] fixes (see UPSTREAM.md). --apply
# overwrites them; only use it once those fixes are merged upstream, or
# re-apply them after. Without --apply nothing in this folder changes.

set -euo pipefail

REPO="https://gitlab.com/FRXglobal/lbrtynet.git"
REF="${1:-master}"
APPLY="${2:-}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDORED="$HERE/upstream"
PATHS=(LICENSE VERSION src/weave src/blades/peerd)

command -v git >/dev/null || { echo "git not found"; exit 1; }

work="$(mktemp -d "${TMPDIR:-/tmp}/lbrtynet-sync.XXXXXX")"
trap 'rm -rf -- "$work"' EXIT

echo "fetching $REPO @ $REF"
git -c advice.detachedHead=false clone --quiet --no-checkout --filter=blob:none "$REPO" "$work/repo"
git -C "$work/repo" checkout --quiet "$REF" -- "${PATHS[@]}"
commit="$(git -C "$work/repo" rev-parse "$REF" 2>/dev/null || git -C "$work/repo" rev-parse "origin/$REF")"
echo "resolved: $commit"

fresh="$work/fresh"
mkdir -p "$fresh"
while IFS= read -r f; do
  case "$f" in *.bk|*/.gitkeep) continue ;; esac
  # never vendor committed binaries: the image builds from source
  if head -c 4 "$work/repo/$f" 2>/dev/null | grep -q $'\x7fELF'; then
    echo "skip committed binary: $f"
    continue
  fi
  mkdir -p "$fresh/$(dirname "$f")"
  cp -p "$work/repo/$f" "$fresh/$f"
done < <(git -C "$work/repo" ls-files -- "${PATHS[@]}")

echo
echo "=== vendored (left) vs $REF (right) ==="
if diff -ru "$VENDORED" "$fresh"; then
  echo "identical"
fi

if [[ "$APPLY" == "--apply" ]]; then
  echo
  echo "replacing $VENDORED with $commit"
  find "$VENDORED" -mindepth 1 -delete
  cp -pR "$fresh/." "$VENDORED/"
  echo "done. Update the pinned commit in Dockerfile and UPSTREAM.md to $commit"
fi
