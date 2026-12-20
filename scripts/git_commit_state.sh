#!/usr/bin/env bash
# Commits+pushes state/ and logs/ changes without ever losing the duplicate-post/upload latch
# (state/<episode>.json) to a git race. Several workflows (render, publish, youtube, generate)
# can finish around the same time and all try to push to main.
#
# Two non-critical, append-only tracking files collide often because every run touches them:
# state/sheet-queue.jsonl and state/cinematic-video-log.csv (local fallback when Google Sheets
# secrets aren't set). Losing a row there is harmless. Everything else under state/ (the
# per-episode state/<id>.json "have we already posted this" latch) must never be silently
# discarded - if THAT can't be merged cleanly, we retry the whole rebase rather than guess.
#
# Usage: scripts/git_commit_state.sh "<commit message>"
set -euo pipefail
export GIT_EDITOR=true  # CI has no interactive editor; "rebase --continue" needs one to write the merge commit message
MSG="${1:?commit message required}"
NONCRITICAL=("state/sheet-queue.jsonl" "state/cinematic-video-log.csv")

git add state logs 2>/dev/null || true
if git diff --cached --quiet; then
  echo "nothing to commit"
  exit 0
fi
git commit -m "$MSG"

for attempt in 1 2 3 4 5; do
  if git push origin main 2>/dev/null; then
    echo "pushed on attempt $attempt"
    exit 0
  fi
  echo "push rejected (attempt $attempt) - fetching and rebasing"
  git fetch origin main
  if git rebase origin/main 2>/tmp/rebase.log; then
    continue  # rebased clean, loop back to push
  fi
  # Rebase hit conflicts - only auto-resolve the two known non-critical tracking files.
  conflicted=$(git diff --name-only --diff-filter=U || true)
  safe=true
  for f in $conflicted; do
    is_noncritical=false
    for nc in "${NONCRITICAL[@]}"; do
      [ "$f" = "$nc" ] && is_noncritical=true
    done
    if [ "$is_noncritical" = true ]; then
      git checkout --ours -- "$f"
      git add "$f"
    else
      safe=false
    fi
  done
  if [ "$safe" = true ] && [ -n "$conflicted" ]; then
    git rebase --continue
    continue
  fi
  echo "::warning::conflict touched a critical file ($conflicted) - aborting this rebase and retrying fresh"
  git rebase --abort || true
  sleep $(( (RANDOM % 10) + 5 ))
done

echo "::error::could not push '$MSG' after 5 attempts - state not recorded, re-run needed"
exit 1
