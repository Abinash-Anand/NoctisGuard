#!/usr/bin/env bash
# Phase 1: build one track's MVP task by task from PRD-<track>.md.
#
# Usage:   TRACK=backend  bash scripts/mvp-loop.sh [max_iterations]      (Claude by default)
#          TRACK=frontend bash scripts/mvp-loop.sh [max_iterations]      (Codex by default)
#          PUSH=1 TRACK=backend bash scripts/mvp-loop.sh                  (also push after each good checkpoint)
#
# Each iteration: the agent does one task (or one request / fix), then:
#   ownership check → it may only change its own track's files (AGENTS.md §2)
#   verify.sh <track> → must pass
#   both OK → git checkpoint commit (+ push if PUSH=1)
#   otherwise → no commit; the problem is logged and the next iteration fixes it first
# Stops when no open tasks remain, after MAX_FAILS failed iterations in a row, or after 2 idle iterations.
set -uo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"

MAX_ITERS="${1:-${MAX_ITERS:-15}}"
MAX_FAILS="${MAX_FAILS:-3}"

set_track
require_cli
ensure_git

if [ "$TRACK" = "backend" ] && [ -z "$(ls -A backend/pipeline/raw 2>/dev/null)" ]; then
  echo "WARNING: backend/pipeline/raw/ is empty. Run 'bash scripts/get-data.sh' first, or B3/B4 will be marked blocked."
fi

read -r -d '' PROMPT <<EOF
You are one iteration of an autonomous build loop. TRACK=$TRACK. AGENTS.md is your instruction file; follow it exactly.

1. Read AGENTS.md, $PRD_FILE, the last ~80 lines of $PROGRESS_FILE, contracts/protocol.md and contracts/REQUESTS.md.
2. Choose ONE piece of work in the order AGENTS.md §7 gives: fix a VERIFY FAILED / OWNERSHIP VIOLATION from your log first;
   else one small open request addressed to "$TRACK"; else the first "- [ ]" task in $PRD_FILE whose dependencies are all "- [x]".
3. Implement only that, using the PLAN.md sections and contract sections it references.
   Only edit files your track owns (AGENTS.md §2). Need something from the other track? Add a request to contracts/REQUESTS.md.
4. Run the task's acceptance checks, then \`bash scripts/verify.sh $TRACK\`.
5. If everything passes, tick the boxes in $PRD_FILE. If the task can't be done right now, mark it blocked (AGENTS.md §7).
6. Append your block to $PROGRESS_FILE (AGENTS.md §8).

Never ask questions: choose sensible defaults and log them as DECISION lines. Never run git commit/push/merge/reset/checkout/stash. Stop any server you start.
Finish with exactly one line: "RESULT: <id> DONE" or "RESULT: <id> BLOCKED" or "RESULT: <id> IN PROGRESS" or "RESULT: NOTHING TO DO".
EOF

fails=0
idle=0
for ((i = 1; i <= MAX_ITERS; i++)); do
  open_before=$(count_open)
  blocked_before=$(count_blocked)
  if [ "$open_before" -eq 0 ]; then
    info "No open tasks left in $PRD_FILE."
    break
  fi

  info "[$TRACK] iteration $i/$MAX_ITERS · open: $open_before · blocked: $blocked_before"
  stamp="$(date +%Y%m%d-%H%M%S)"
  snap_before="$LOG_DIR/$TRACK-$stamp-before.snap"
  snap_after="$LOG_DIR/$TRACK-$stamp-after.snap"
  snapshot >"$snap_before"
  run_agent "$PROMPT" "$LOG_DIR/$TRACK-$stamp-agent.log" || info "Agent exited non-zero (continuing to checks)."
  snapshot >"$snap_after"

  violations="$(ownership_violations "$snap_before" "$snap_after")"
  verify_log="$LOG_DIR/$TRACK-$stamp-verify.log"
  if [ -n "$violations" ]; then
    fails=$((fails + 1))
    log_progress "OWNERSHIP VIOLATION after iteration $i (not committed). These files belong to the other track or to humans; undo your changes to them:
$violations"
    info "Ownership violation ($fails/$MAX_FAILS in a row):"; echo "$violations"
  elif run_verify "$verify_log"; then
    fails=0
    done_task=$(git diff -U0 "$PRD_FILE" | grep -E '^\+- \[x\] \*\*[BF][0-9]+' | head -1 | sed -E 's/^\+- \[x\] \*\*([BF][0-9]+).*/\1/')
    newly_blocked=$(git diff -U0 "$PRD_FILE" | grep -E '^\+- \[!\] \*\*[BF][0-9]+' | head -1 | sed -E 's/^\+- \[!\] \*\*([BF][0-9]+).*/\1/')
    if [ -n "$done_task" ]; then
      checkpoint "$TRACK: $done_task done (iteration $i)"; idle=0
    elif [ -n "$newly_blocked" ]; then
      checkpoint "$TRACK: $newly_blocked blocked (iteration $i)"; idle=0
    else
      checkpoint "$TRACK: work in progress (iteration $i)"
      if [ "$(count_open)" -eq "$open_before" ] && [ "$(count_blocked)" -eq "$blocked_before" ]; then
        idle=$((idle + 1))
      fi
    fi
  else
    fails=$((fails + 1))
    log_progress "VERIFY FAILED after iteration $i (not committed). Log: ${verify_log#"$ROOT"/}
$(tail -n 30 "$verify_log")"
    info "verify.sh FAILED ($fails/$MAX_FAILS in a row). Changes kept uncommitted for the next iteration."
  fi

  if [ "$fails" -ge "$MAX_FAILS" ]; then
    info "Stopping: $MAX_FAILS failed iterations in a row. Inspect with 'git diff' and the logs in .loop-logs/."
    exit 1
  fi
  if [ "$idle" -ge 2 ]; then
    info "Stopping: 2 iterations without progress (see $PROGRESS_FILE for NOTHING TO DO / blocked reasons)."
    break
  fi
done

echo
info "[$TRACK] Open: $(count_open) · Blocked: $(count_blocked) · Done: $(count_done)"
grep -E '^- \[!\]' -A12 "$PRD_FILE" | grep -E '^- \[!\]|Blocked:' || true
