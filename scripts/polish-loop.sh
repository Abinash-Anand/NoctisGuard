#!/usr/bin/env bash
# Phase 2 (frontend track only): polish the UI/UX and demo against SCORECARD.md until the score reaches the target.
#
# Usage:   bash scripts/polish-loop.sh [max_iterations]                  (default 6, Codex by default)
#          TARGET=92 AGENT=claude PUSH=1 bash scripts/polish-loop.sh
#
# Each iteration: the agent scores the app, fixes the 1–3 weakest items, re-scores; then the ownership check and verify.sh frontend run.
#   both OK → git checkpoint commit with the score (+ push if PUSH=1)
#   otherwise → that iteration's code changes are stashed (recoverable with 'git stash list'); the notes are committed
# Stops when POLISH_SCORE ≥ TARGET or after max iterations.
set -uo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"

TRACK=frontend
MAX_ITERS="${1:-${MAX_ITERS:-6}}"
TARGET="${TARGET:-90}"

set_track
require_cli
ensure_git

if [ "$(count_open)" -gt 0 ] && [ "${FORCE:-0}" != "1" ]; then
  die "$PRD_FILE still has open tasks. Finish the MVP first (TRACK=frontend scripts/mvp-loop.sh), or run with FORCE=1."
fi
if [ -n "$(git status --porcelain)" ]; then
  die "Working tree has uncommitted changes. Commit or stash them before polishing."
fi

read -r -d '' PROMPT <<EOF
You are one iteration of an autonomous POLISH loop. TRACK=frontend. AGENTS.md is your instruction file; follow it exactly.

1. Read AGENTS.md, SCORECARD.md, contracts/protocol.md, contracts/REQUESTS.md, and the last ~120 lines of $PROGRESS_FILE (earlier scores and fixes).
2. Score EVERY SCORECARD.md item from the code, the build output and computed values. Give no credit without evidence.
3. Fix the 1–3 items with the most missing points that you can finish in this run, following the SCORECARD.md polish rules.
   Only edit frontend files. If an item needs a backend change, add a request to contracts/REQUESTS.md.
4. Run \`bash scripts/verify.sh frontend\`. It must pass.
5. Append your block to $PROGRESS_FILE: the score table (ID | points | evidence), what you changed, and as the LAST line "POLISH_SCORE: <total>".

The target is $TARGET/100. Never ask questions; log defaults as DECISION lines. Never run git commit/push/merge/reset/checkout/stash. Stop any server you start.
Finish with exactly one line: "RESULT: POLISH_SCORE <total>".
EOF

last_score() { grep -oE 'POLISH_SCORE: [0-9]+' "$ROOT/$PROGRESS_FILE" | tail -1 | grep -oE '[0-9]+' || echo 0; }

reject() {  # keep the notes, stash the code changes
  local why="$1" stamp="$2" i="$3"
  cp "$PROGRESS_FILE" "$LOG_DIR/progress.keep"
  git stash push -u -q -m "polish iteration $i rejected: $why ($stamp)" || true
  cp "$LOG_DIR/progress.keep" "$PROGRESS_FILE"
  log_progress "POLISH ITERATION $i REJECTED ($why). Code changes stashed as 'polish iteration $i rejected: $why ($stamp)'.
$4"
  checkpoint "frontend polish: iteration $i rejected ($why), notes only"
  info "Rejected ($why). Changes stashed; continuing from the last good checkpoint."
}

for ((i = 1; i <= MAX_ITERS; i++)); do
  scores_before=$(grep -c 'POLISH_SCORE:' "$PROGRESS_FILE" || true)
  info "Polish iteration $i/$MAX_ITERS · last score: $(last_score)/100 · target: $TARGET"
  stamp="$(date +%Y%m%d-%H%M%S)"
  snapshot >"$LOG_DIR/polish-$stamp-before.snap"
  run_agent "$PROMPT" "$LOG_DIR/polish-$stamp-agent.log" || info "Agent exited non-zero (continuing to checks)."
  snapshot >"$LOG_DIR/polish-$stamp-after.snap"

  violations="$(ownership_violations "$LOG_DIR/polish-$stamp-before.snap" "$LOG_DIR/polish-$stamp-after.snap")"
  verify_log="$LOG_DIR/polish-$stamp-verify.log"
  if [ -n "$violations" ]; then
    reject "ownership violation" "$stamp" "$i" "Files outside the frontend lane: $violations"
  elif run_verify "$verify_log"; then
    if [ "$(grep -c 'POLISH_SCORE:' "$PROGRESS_FILE" || true)" -le "$scores_before" ]; then
      log_progress "WARNING: polish iteration $i wrote no POLISH_SCORE line."
    fi
    score=$(last_score)
    checkpoint "frontend polish: iteration $i (score $score/100)"
    if [ "$score" -ge "$TARGET" ]; then
      info "Target reached: $score/100."
      break
    fi
  else
    reject "verify failed" "$stamp" "$i" "Log: ${verify_log#"$ROOT"/}
$(tail -n 30 "$verify_log")"
  fi
done

info "Polish finished. Final score: $(last_score)/100 (target $TARGET)."
