#!/usr/bin/env bash
# Phase 1: build the MVP task by task from PRD.md.
#
# Usage:   bash scripts/mvp-loop.sh [max_iterations]        (default 15)
#          AGENT=codex bash scripts/mvp-loop.sh
#
# Each iteration: the agent does one PRD task, then verify.sh runs.
#   verify passes → git checkpoint commit
#   verify fails  → no commit; the failure is logged to progress.txt and the next iteration fixes it first
# Stops when no open tasks remain, after MAX_FAILS failed verifies in a row, or after 2 idle iterations.
set -uo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"

MAX_ITERS="${1:-${MAX_ITERS:-15}}"
MAX_FAILS="${MAX_FAILS:-3}"

require_cli
ensure_git

if [ -z "$(ls -A backend/pipeline/raw 2>/dev/null)" ]; then
  echo "WARNING: backend/pipeline/raw/ is empty. Run 'bash scripts/get-data.sh' first,"
  echo "         or the data tasks (T3, T4) will be marked blocked."
fi

read -r -d '' PROMPT <<'EOF'
You are one iteration of an autonomous build loop for this repository. AGENTS.md is your instruction file; follow it exactly.

1. Read AGENTS.md, PRD.md, and the last ~80 lines of progress.txt.
2. If the latest progress.txt entry says "VERIFY FAILED", fix that failure first (see the verify log it names).
3. Otherwise pick the FIRST "- [ ]" task in PRD.md whose "Depends on" tasks are all "- [x]".
4. Implement ONLY that task, using the PLAN.md sections it references.
5. Run the task's acceptance checks, then `bash scripts/verify.sh`.
6. If everything passes, tick the task and its acceptance boxes in PRD.md. If the task can't be done right now, mark it blocked as described in AGENTS.md §6.
7. Append your block to progress.txt (AGENTS.md §7).

Never ask questions: choose sensible defaults and log them as DECISION lines. Never run git commit/reset/checkout/stash. Stop any server you start.
Finish with exactly one line: "RESULT: <task id> DONE" or "RESULT: <task id> BLOCKED" or "RESULT: <task id> IN PROGRESS" or "RESULT: NOTHING TO DO".
EOF

fails=0
idle=0
for ((i = 1; i <= MAX_ITERS; i++)); do
  open_before=$(count_open)
  blocked_before=$(count_blocked)
  if [ "$open_before" -eq 0 ]; then
    info "No open tasks left in PRD.md."
    break
  fi

  info "MVP iteration $i/$MAX_ITERS · open tasks: $open_before · blocked: $blocked_before"
  stamp="$(date +%Y%m%d-%H%M%S)"
  run_agent "$PROMPT" "$LOG_DIR/mvp-$stamp-agent.log" || info "Agent exited non-zero (continuing to verify)."

  verify_log="$LOG_DIR/mvp-$stamp-verify.log"
  if run_verify "$verify_log"; then
    fails=0
    done_task=$(git diff -U0 PRD.md | grep -E '^\+- \[x\] \*\*T[0-9]+' | head -1 | sed -E 's/^\+- \[x\] \*\*(T[0-9]+)[^*]*\*\*.*/\1/')
    newly_blocked=$(git diff -U0 PRD.md | grep -E '^\+- \[!\] \*\*T[0-9]+' | head -1 | sed -E 's/^\+- \[!\] \*\*(T[0-9]+)[^*]*\*\*.*/\1/')
    if [ -n "$done_task" ]; then
      checkpoint "mvp: $done_task done (iteration $i)"
      idle=0
    elif [ -n "$newly_blocked" ]; then
      checkpoint "mvp: $newly_blocked blocked (iteration $i)"
      idle=0
    else
      checkpoint "mvp: work in progress (iteration $i)"
      if [ "$(count_open)" -eq "$open_before" ] && [ "$(count_blocked)" -eq "$blocked_before" ]; then
        idle=$((idle + 1))
      fi
    fi
  else
    fails=$((fails + 1))
    log_progress "VERIFY FAILED after iteration $i (not committed). Log: ${verify_log#"$ROOT"/}
$(tail -n 30 "$verify_log")"
    info "verify.sh FAILED ($fails/$MAX_FAILS in a row). Changes kept uncommitted for the next iteration."
    if [ "$fails" -ge "$MAX_FAILS" ]; then
      info "Stopping: $MAX_FAILS failed verifies in a row. Inspect with 'git diff' and $verify_log."
      exit 1
    fi
  fi

  if [ "$idle" -ge 2 ]; then
    info "Stopping: 2 iterations without progress (see progress.txt for NOTHING TO DO / blocked reasons)."
    break
  fi
done

echo
info "Done. Open: $(count_open) · Blocked: $(count_blocked) · Done: $(grep -c '^- \[x\] \*\*T' PRD.md || true)"
grep -E '^- \[!\]' -A3 PRD.md | grep -E '^- \[!\]|Blocked:' || true
