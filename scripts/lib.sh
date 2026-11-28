# shellcheck shell=bash
# Shared helpers for mvp-loop.sh and polish-loop.sh. Sourced, not run directly.
#
# Environment variables (all optional):
#   AGENT=claude|codex        which CLI to drive (default: claude)
#   AGENT_TIMEOUT=45m         max time for one agent run
#   CLAUDE_FLAGS="..."        replaces the default Claude permission flags below
#   CODEX_FLAGS="..."         replaces the default Codex flags (default: --full-auto)

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

AGENT="${AGENT:-claude}"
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
  "Bash(bash scripts/verify.sh)" "Bash(bash scripts/verify.sh:*)"
  "Bash(cd:*)" "Bash(ls:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)" "Bash(cat:*)"
  "Bash(grep:*)" "Bash(find:*)" "Bash(mkdir:*)" "Bash(mv:*)" "Bash(cp:*)"
  "Bash(git status:*)" "Bash(git diff:*)" "Bash(git log:*)"
)

die()  { echo "ERROR: $*" >&2; exit 1; }
info() { echo ">>> $*"; }

# Append a note from the loop script itself to progress.txt
log_progress() {
  printf '\n## %s · loop-script\n%s\n' "$(date -Iseconds)" "$*" >> "$ROOT/progress.txt"
}

require_cli() {
  case "$AGENT" in
    claude) command -v claude >/dev/null 2>&1 || die "'claude' not found on PATH. Install Claude Code, or run with AGENT=codex." ;;
    codex)  command -v codex  >/dev/null 2>&1 || die "'codex' not found on PATH. Install the Codex CLI, or run with AGENT=claude." ;;
    *)      die "AGENT must be 'claude' or 'codex' (got '$AGENT')." ;;
  esac
}

# Make sure we're in a git repo with a first commit, so every iteration has a checkpoint to fall back to.
ensure_git() {
  git config user.email >/dev/null 2>&1 || die "git user.email is not set. Run: git config --global user.email you@example.com"
  if [ ! -d "$ROOT/.git" ]; then
    info "No git repo yet. Creating one with an initial checkpoint."
    git init -q -b main
    git add -A
    git update-index --chmod=+x scripts/*.sh 2>/dev/null || true
    git commit -q -m "chore: plan and autonomous build setup" || die "initial commit failed"
  fi
}

# Commit everything as a checkpoint. Does nothing if the tree is clean.
checkpoint() {
  local msg="$1"
  git add -A
  if git diff --cached --quiet; then
    info "Nothing to commit for: $msg"
  else
    git commit -q -m "$msg" && info "Checkpoint: $msg"
  fi
}

# Run the agent once with a prompt (sent on stdin) and tee its output to a log file.
run_agent() {
  local prompt="$1" logfile="$2" rc=0
  local t=()
  command -v timeout >/dev/null 2>&1 && t=(timeout "$AGENT_TIMEOUT")
  info "Running $AGENT (log: ${logfile#"$ROOT"/})"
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
      # --full-auto = sandboxed workspace writes without prompts. If pip/npm installs fail inside the
      # sandbox, allow network in ~/.codex/config.toml:  [sandbox_workspace_write]  network_access = true
      # shellcheck disable=SC2086
      "${t[@]}" codex exec ${CODEX_FLAGS:---full-auto} "$prompt" 2>&1 | tee "$logfile"
      rc=${PIPESTATUS[0]}
      ;;
  esac
  return "$rc"
}

# Run verify.sh, saving the full output; returns its exit code.
run_verify() {
  local logfile="$1"
  info "Verifying (log: ${logfile#"$ROOT"/})"
  bash "$ROOT/scripts/verify.sh" >"$logfile" 2>&1
}

count_open()    { grep -c '^- \[ \]' "$ROOT/PRD.md" || true; }
count_blocked() { grep -c '^- \[!\]' "$ROOT/PRD.md" || true; }
