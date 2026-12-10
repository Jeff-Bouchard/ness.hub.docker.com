#!/usr/bin/env bash
# push.sh — push THIS folder to github.com/Jeff-Bouchard/ness.hub.docker.com (master).
# Bash: Git Bash on Windows, Linux, macOS. Uses your own git sign-in.
#
#   cd ness.hub.docker.com      (or the unzipped hub/ folder)
#   ./push.sh                   commits this folder and pushes it to GitHub master. No questions:
#                               it shows what changes, pushes, and checks GitHub got it
#   ./push.sh --ask             ask before pushing
#   ./push.sh "my message"      same, with your commit message
#
# Works whether this folder is a git clone or a plain unzipped folder: in that case it
# fetches GitHub's master into a hidden .git-push/ and commits this folder on top of it.
# Never pushes secrets (.env, RPC passwords, private keys, wallet.dat): it stops instead.
set -euo pipefail

REPO_URL="https://github.com/Jeff-Bouchard/ness.hub.docker.com.git"
BRANCH="master"
NAME="Jeff Bouchard"
EMAIL="jeff@privateness.network"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
ASK=0; [ "${1:-}" = --ask ] && { ASK=1; shift; }
MSG="${1:-}"

command -v git >/dev/null 2>&1 || { echo "git not found — install Git (Git for Windows on Windows)"; exit 1; }

# The hub lives on master. A "main" or "dev" branch on GitHub (made by a web upload or a client
# whose default is main) splits the work: show it and offer to delete it (default: keep).
stray_branches() {
  local b sha line
  for b in main dev develop; do
    line="$("${G[@]}" ls-remote --heads origin "$b" 2>/dev/null | head -1)"; [ -n "$line" ] || continue
    sha="${line%%[[:space:]]*}"
    "${G[@]}" fetch -q origin "$b" 2>/dev/null || true
    echo
    echo "[push] GitHub also has a branch \"$b\": $("${G[@]}" log -1 --format='%h %ad %s' --date=short "$sha" 2>/dev/null || echo "$sha")"
    if "${G[@]}" merge-base --is-ancestor "$sha" "origin/$BRANCH" 2>/dev/null; then
      echo "       everything on it is already in $BRANCH."
    else
      echo "       it has commits that are not in $BRANCH (look first: https://github.com/Jeff-Bouchard/ness.hub.docker.com/compare/$BRANCH...$b)."
    fi
    read -rp "       Delete GitHub branch $b? [y/N] " a || a=""
    case "$a" in
      y|Y) "${G[@]}" push origin --delete "$b" && echo "[push] branch $b deleted on GitHub ($sha, recoverable with: git push origin $sha:refs/heads/$b)" ;;
      *)   echo "[push] branch $b kept" ;;
    esac
  done
}

# ── which git repository describes this folder ───────────────────────────────
if [ -d .git ]; then
  G=(git)
  git remote get-url origin >/dev/null 2>&1 || git remote add origin "$REPO_URL"
  echo "[push] fetching GitHub $BRANCH"
  git fetch origin "$BRANCH"
  cur="$(git rev-parse --abbrev-ref HEAD)"
  if [ "$cur" != "$BRANCH" ]; then
    # Your work is on another branch (e.g. native-no-docker): push it onto master if master is behind it.
    if git merge-base --is-ancestor "origin/$BRANCH" HEAD; then
      echo "[push] on branch $cur, which contains GitHub's $BRANCH — it will go to $BRANCH"
    else
      echo "[push] branch $cur does not contain GitHub's latest $BRANCH."
      echo "       Run: git pull --rebase origin $BRANCH   then ./push.sh again."
      exit 1
    fi
  else
    if ! git merge-base --is-ancestor "origin/$BRANCH" HEAD; then
      echo "[push] GitHub's $BRANCH has commits you don't have — bringing them in first"
      git pull --rebase origin "$BRANCH"
    fi
  fi
else
  # Plain folder (unzipped): keep git's data out of the way in .git-push/, use this folder as the work tree.
  export GIT_DIR="$HERE/.git-push" GIT_WORK_TREE="$HERE"
  G=(git)
  if [ ! -d "$GIT_DIR" ]; then
    echo "[push] this folder is not a git clone — preparing .git-push/ (one time)"
    git -c init.defaultBranch=master init -q   # master, never main
    git remote add origin "$REPO_URL"
  fi
  mkdir -p "$GIT_DIR/info"; grep -qx '.git-push/' "$GIT_DIR/info/exclude" 2>/dev/null || echo '.git-push/' >> "$GIT_DIR/info/exclude"
  echo "[push] fetching GitHub $BRANCH"
  git fetch origin "$BRANCH"
  # Point at GitHub's master without touching any file in this folder. A commit made by an
  # earlier run (not pushed yet) is kept as long as it still sits on top of GitHub's master.
  git symbolic-ref HEAD "refs/heads/$BRANCH"
  if ! git rev-parse -q --verify "refs/heads/$BRANCH" >/dev/null \
     || ! git merge-base --is-ancestor "origin/$BRANCH" "refs/heads/$BRANCH"; then
    git update-ref "refs/heads/$BRANCH" "origin/$BRANCH"
  fi
  git read-tree "refs/heads/$BRANCH"
fi

# ── stage everything, then refuse secrets ────────────────────────────────────
"${G[@]}" add -A
# Windows drops the exec bit: keep every script executable in the repo (mode 100755):
# every *.sh, the menu, and every file that starts with #! (the root wrappers, Python tools)
"${G[@]}" ls-files -s 2>/dev/null | awk '$1 == "100644" {sub(/^[^\t]*\t/, ""); print}' \
  | while IFS= read -r f; do
      case "$f" in *.sh|menu) ;; *) [ "$(head -c2 -- "$f" 2>/dev/null | tr -d '\0')" = '#!' ] || continue ;; esac
      "${G[@]}" update-index --chmod=+x -- "$f"
    done
bad="$("${G[@]}" diff --cached --name-only --diff-filter=AM | grep -E '(^|/)(\.env|\.env\.before-466xx|\.ness-secrets\.env|wallet\.dat|id_(rsa|ed25519|ecdsa)|.*\.key\.json|.*\.pem|.*\.p12)$' || true)"
leak="$("${G[@]}" diff --cached --diff-filter=AM -U0 | grep -E '^\+(-----BEGIN [A-Z ]*PRIVATE KEY-----$|[[:space:]-]*EMERCOIN_RPC_(PASS|AUTH)=['\''"]?[A-Za-z0-9_+/:-][^[:space:]]{7,}|.*ghp_[A-Za-z0-9]{36}|.*github_pat_[A-Za-z0-9_]{60,})' | head -3 || true)"
if [ -n "$bad$leak" ]; then
  echo "[push] STOPPED — this would publish a secret:"
  [ -n "$bad" ] && printf '   %s\n' $bad
  [ -n "$leak" ] && printf '   %s\n' "$leak"
  echo "       Remove it (or add it to .gitignore) and run ./push.sh again. Nothing was pushed."
  "${G[@]}" reset -q
  exit 1
fi

if ! "${G[@]}" diff --cached --quiet; then
  echo
  echo "[push] changes compared with GitHub $BRANCH:"
  "${G[@]}" diff --cached --stat | tail -25
  [ -n "$MSG" ] || MSG="Update from $(hostname 2>/dev/null || echo local) $(date +%Y-%m-%d)"
  "${G[@]}" -c user.name="$NAME" -c user.email="$EMAIL" commit -q -m "$MSG"
fi

ahead="$("${G[@]}" rev-list --count "origin/$BRANCH..HEAD")"
if [ "$ahead" = 0 ]; then echo "[push] nothing to push — GitHub $BRANCH already matches this folder"; stray_branches; exit 0; fi
echo
echo "[push] $ahead commit(s) to send to GitHub $BRANCH:"
"${G[@]}" log --oneline "origin/$BRANCH..HEAD"
a=y; [ "$ASK" = 1 ] && { read -rp "Push now? [Y/n] " a || a=""; }
case "$a" in
  n|N|no) echo "[push] not pushed (the commit is kept; ./push.sh again will push it)" ;;
  *)   "${G[@]}" push origin "HEAD:refs/heads/$BRANCH"
       # read GitHub back: master must now be exactly this commit
       there="$("${G[@]}" ls-remote origin "refs/heads/$BRANCH" | cut -f1)"; here="$("${G[@]}" rev-parse HEAD)"
       if [ "$there" = "$here" ]; then echo "[push] verified: GitHub $BRANCH is ${here:0:7} — https://github.com/Jeff-Bouchard/ness.hub.docker.com/commits/$BRANCH"
       else echo "[push] ! GitHub $BRANCH is ${there:0:7}, this folder is ${here:0:7}: the push did not land, run ./push.sh again"; exit 1; fi ;;
esac
stray_branches

