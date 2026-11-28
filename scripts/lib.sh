# shellcheck shell=bash
# Shared helpers for mvp-loop.sh and polish-loop.sh. Sourced, not run directly.
#
# Environment variables:
#   TRACK=backend|frontend    REQUIRED for mvp-loop.sh (polish-loop.sh is always frontend)
#   AGENT=claude|codex        which CLI to drive (default: claude for backend, codex for frontend)
#   PUSH=1                    also push to origin after every successful checkpoint (default: off)
#   ALLOW_BRANCH=1            run even if the current branch name isn't the track name
#   AGENT_TIMEOUT=45m         max time for one agent run
#   CLAUDE_FLAGS="..."        replaces the default Claude permission flags below
#   CODEX_FLAGS="..."         replaces the default Codex flags (default: --full-auto)

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

AGENT_TIMEOUT="${AGENT_TIMEOUT:-45m}"
LOG_DIR="$ROOT/.loop-logs"
mkdir -p "$LOG_DIR"

# Tools Claude may use without asking in headless (-p) mode. Edits are auto-accepted;
# only these shell commands are allowed. Git is read-only on purpose: the loop makes the commits.
CLAUDE_ALLOWED_TOOLS=(
  "Read" "Edit" "Write" "Glob" "Grep"
  "Bash(python:*)" "Bash(.venv/Scripts/python:*)" "Bash(../.venv/Scripts/python:*)"
  "Bash(.venv/bin/python:*)" "Bash(../.venv/bin/python:*)"
  "Bash(npm:*)" "Bash(npx:*)" "Bash(node:*)"
  "Bash(bash scripts/verify.sh:*)"
  "Bash(cd:*)" "Bash(ls:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)" "Bash(cat:*)"
  "Bash(grep:*)" "Bash(find:*)" "Bash(mkdir:*)" "Bash(mv:*)" "Bash(cp:*)"
  "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)"
)

die()  { echo "ERROR: $*" >&2; exit 1; }
info() { echo ">>> $*"; }

# Pick the track's files, default agent, and the paths it may change.
set_track() {
  case "${TRACK:-}" in
    backend)
      ALLOWED_PATHS='^(backend/|scripts/|start\.ps1$|contracts/|PRD-backend\.md$|progress-backend\.txt$)'
      AGENT="${AGENT:-claude}" ;;
    frontend)
      ALLOWED_PATHS='^(frontend/|PRD-frontend\.md$|progress-frontend\.txt$|contracts/REQUESTS\.md$)'
      AGENT="${AGENT:-codex}" ;;
    *) die "Set TRACK=backend or TRACK=frontend (e.g. TRACK=backend bash scripts/mvp-loop.sh)." ;;
  esac
  PRD_FILE="PRD-$TRACK.md"
  PROGRESS_FILE="progress-$TRACK.txt"
  [ -f "$PRD_FILE" ] || die "$PRD_FILE not found."
  [ -f "$PROGRESS_FILE" ] || die "$PROGRESS_FILE not found."
}

# Append a note from the loop script itself to the track's progress log
log_progress() {
  printf '\n## %s · %s · loop-script\n%s\n' "$(date -Iseconds)" "$TRACK" "$*" >> "$ROOT/$PROGRESS_FILE"
}

require_cli() {
  case "$AGENT" in
    claude) command -v claude >/dev/null 2>&1 || die "'claude' not found on PATH. Install Claude Code, or run with AGENT=codex." ;;
    codex)  command -v codex  >/dev/null 2>&1 || die "'codex' not found on PATH. Install the Codex CLI, or run with AGENT=claude." ;;
    *)      die "AGENT must be 'claude' or 'codex' (got '$AGENT')." ;;
  esac
}

ensure_git() {
  git config user.email >/dev/null 2>&1 || die "git user.email is not set. Run: git config --global user.email you@example.com"
  [ -d "$ROOT/.git" ] || die "Not a git repo. Clone the repo first: git clone https://github.com/Abinash-Anand/NoctisGuard.git"
  local branch
  branch="$(git rev-parse --abbrev-ref HEAD)"
  if [ "$branch" != "$TRACK" ] && [ "${ALLOW_BRANCH:-0}" != "1" ]; then
    die "You're on branch '$branch', but TRACK=$TRACK. Run 'git checkout $TRACK' first (or set ALLOW_BRANCH=1)."
  fi
}

# Commit everything as a checkpoint (does nothing if the tree is clean); push if PUSH=1.
checkpoint() {
  local msg="$1"
  git add -A
  if git diff --cached --quiet; then
    info "Nothing to commit for: $msg"
    return 0
  fi
  git commit -q -m "$msg" && info "Checkpoint: $msg"
  if [ "${PUSH:-0}" = "1" ]; then
    git push -q -u origin HEAD && info "Pushed to origin/$(git rev-parse --abbrev-ref HEAD)" \
      || info "WARNING: push failed (commit is kept locally)."
  fi
}

# Snapshot of every changed/untracked file with a content hash, so we can tell what one agent run touched.
snapshot() {
  git status --porcelain --untracked-files=all | sed -E 's/^...//; s/.* -> //; s/^"(.*)"$/\1/' | while IFS= read -r f; do
    if [ -f "$f" ]; then echo "$f $(git hash-object "$f")"; else echo "$f deleted"; fi
  done | sort
}

# Prints files the run changed outside this track's lane (empty = fine).
ownership_violations() {
  local before="$1" after="$2"
  comm -13 "$before" "$after" | awk '{print $1}' | grep -vE "$ALLOWED_PATHS" || true
}

# Run the agent once with a prompt and tee its output to a log file.
run_agent() {
  local prompt="$1" logfile="$2" rc=0
  local t=()
  command -v timeout >/dev/null 2>&1 && t=(timeout "$AGENT_TIMEOUT")
  info "Running $AGENT for TRACK=$TRACK (log: ${logfile#"$ROOT"/})"
  case "$AGENT" in
    claude)
      if [ -n "${CLAUDE_FLAGS:-}" ]; then
        # shellcheck disable=SC2086
        printf '%s' "$prompt" | "${t[@]}" claude -p $CLAUDE_FLAGS 2>&1 | tee "$logfile"
        rc=${PIPESTATUS[1]}
      else
        printf '%s' "$prompt" | "${t[@]}" claude -p --permission-mode acceptEdits \
          --allowedTools "${CLAUDE_ALLOWED_TOOLS[@]}" 2>&1 | tee "$logfile"
        rc=${PIPESTATUS[1]}
      fi
      ;;
    codex)
      # --full-auto = sandboxed workspace writes without prompts. If npm/pip installs fail inside the
      # sandbox, allow network in ~/.codex/config.toml:  [sandbox_workspace_write]  network_access = true
      # shellcheck disable=SC2086
      "${t[@]}" codex exec ${CODEX_FLAGS:---full-auto} "$prompt" 2>&1 | tee "$logfile"
      rc=${PIPESTATUS[0]}
      ;;
  esac
  return "$rc"
}

# Run verify.sh for the track, saving the full output; returns its exit code.
run_verify() {
  local logfile="$1"
  info "Verifying $TRACK (log: ${logfile#"$ROOT"/})"
  bash "$ROOT/scripts/verify.sh" "$TRACK" >"$logfile" 2>&1
}

count_open()    { grep -c '^- \[ \]' "$ROOT/$PRD_FILE" || true; }
count_blocked() { grep -c '^- \[!\]' "$ROOT/$PRD_FILE" || true; }
count_done()    { grep -cE '^- \[x\] \*\*[BF][0-9]+' "$ROOT/$PRD_FILE" || true; }
