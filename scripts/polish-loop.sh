#!/usr/bin/env bash
# Phase 2: polish the UI/UX and demo against SCORECARD.md until the score reaches the target.
#
# Usage:   bash scripts/polish-loop.sh [max_iterations]     (default 6)
#          TARGET=92 AGENT=codex bash scripts/polish-loop.sh
#
# Each iteration: the agent scores the app, fixes the 1–3 weakest items, re-scores, then verify.sh runs.
#   verify passes → git checkpoint commit (with the score)
#   verify fails  → that iteration's changes are stashed (recoverable with 'git stash list'), and the note is committed
# Stops when POLISH_SCORE ≥ TARGET or after max iterations.
set -uo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"

MAX_ITERS="${1:-${MAX_ITERS:-6}}"
TARGET="${TARGET:-90}"

require_cli
ensure_git

if [ "$(count_open)" -gt 0 ] && [ "${FORCE:-0}" != "1" ]; then
  die "PRD.md still has open tasks. Finish the MVP first (scripts/mvp-loop.sh), or run with FORCE=1."
fi
if [ -n "$(git status --porcelain)" ]; then
  die "Working tree has uncommitted changes. Commit or stash them before polishing."
fi

read -r -d '' PROMPT <<EOF
You are one iteration of an autonomous POLISH loop for this repository. AGENTS.md is your instruction file; follow it exactly.

1. Read AGENTS.md, SCORECARD.md, and the last ~120 lines of progress.txt (earlier scores and what was already fixed).
2. Score EVERY SCORECARD.md item from the code, the build output and computed values. Give no credit without evidence.
3. Fix the 1–3 items with the most missing points that you can finish in this run. UI/UX and demo polish only, following the SCORECARD.md polish rules.
4. Run \`bash scripts/verify.sh\`. It must pass.
5. Append your block to progress.txt: the score table (ID | points | evidence), what you changed, and as the LAST line "POLISH_SCORE: <total>".

The target is $TARGET/100. Never ask questions; log defaults as DECISION lines. Never run git commit/reset/checkout/stash. Stop any server you start.
Finish with exactly one line: "RESULT: POLISH_SCORE <total>".
EOF

last_score() { grep -oE 'POLISH_SCORE: [0-9]+' "$ROOT/progress.txt" | tail -1 | grep -oE '[0-9]+' || echo 0; }

for ((i = 1; i <= MAX_ITERS; i++)); do
  scores_before=$(grep -c 'POLISH_SCORE:' progress.txt || true)
  info "Polish iteration $i/$MAX_ITERS · last score: $(last_score)/100 · target: $TARGET"
  stamp="$(date +%Y%m%d-%H%M%S)"
  run_agent "$PROMPT" "$LOG_DIR/polish-$stamp-agent.log" || info "Agent exited non-zero (continuing to verify)."

  verify_log="$LOG_DIR/polish-$stamp-verify.log"
  if run_verify "$verify_log"; then
    if [ "$(grep -c 'POLISH_SCORE:' progress.txt || true)" -le "$scores_before" ]; then
      log_progress "WARNING: polish iteration $i wrote no POLISH_SCORE line."
    fi
    score=$(last_score)
    checkpoint "polish: iteration $i (score $score/100)"
    if [ "$score" -ge "$TARGET" ]; then
      info "Target reached: $score/100."
      break
    fi
  else
    # Keep the agent's notes, throw away (stash) its code changes.
    cp progress.txt "$LOG_DIR/progress.keep"
    git stash push -u -q -m "polish iteration $i failed verify ($stamp)" || true
    cp "$LOG_DIR/progress.keep" progress.txt
    log_progress "VERIFY FAILED after polish iteration $i. Code changes stashed as 'polish iteration $i failed verify ($stamp)'. Log: ${verify_log#"$ROOT"/}
$(tail -n 30 "$verify_log")"
    checkpoint "polish: iteration $i rejected (verify failed), notes only"
    info "verify.sh FAILED. Changes stashed; continuing from the last good checkpoint."
  fi
done

info "Polish finished. Final score: $(last_score)/100 (target $TARGET)."
