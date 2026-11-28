#!/usr/bin/env bash
# Verifies whatever exists so far for one track. Safe to run at any stage of the build.
#
# Usage:   bash scripts/verify.sh backend | frontend | all        (default: $TRACK, else all)
#   backend:  contract JSON is valid → Python compiles → pytest (the 7 unit tests) → WebSocket smoke script
#   frontend: npm install (first time only) → type-check + build
# Exit code 0 = everything that exists passed.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

WHAT="${1:-${TRACK:-all}}"
case "$WHAT" in backend|frontend|all) ;; *) echo "Usage: verify.sh backend|frontend|all"; exit 2 ;; esac

if   [ -x "$ROOT/.venv/Scripts/python.exe" ] || [ -x "$ROOT/.venv/Scripts/python" ]; then PY="$ROOT/.venv/Scripts/python"
elif [ -x "$ROOT/.venv/bin/python" ]; then PY="$ROOT/.venv/bin/python"
else PY="python"
fi

fail=0
ran=0
step() {
  local name="$1"; shift
  ran=1
  echo "== $name"
  if "$@"; then echo "   ok: $name"; else echo "   FAILED: $name"; fail=1; fi
}

check_contract_json() {
  "$PY" -I -c "
import json, pathlib, sys
bad = []
for p in pathlib.Path('contracts').rglob('*.json'):
    try: json.loads(p.read_text(encoding='utf-8'))
    except Exception as e: bad.append(f'{p}: {e}')
print('\n'.join(bad) or 'contracts: all JSON valid')
sys.exit(1 if bad else 0)"
}
run_pytest() { (cd backend && "$PY" -m pytest -q); }
run_smoke()  { (cd backend && "$PY" tests/smoke_ws.py); }

if [ "$WHAT" = "backend" ] || [ "$WHAT" = "all" ]; then
  [ -d contracts ] && step "contract JSON" check_contract_json
  if [ -d backend/app ]; then
    step "python compiles" "$PY" -m compileall -q backend/app
    if compgen -G "backend/tests/test_*.py" >/dev/null; then step "pytest" run_pytest; fi
    if [ -f backend/tests/smoke_ws.py ]; then step "websocket smoke" run_smoke; fi
  fi
fi

if [ "$WHAT" = "frontend" ] || [ "$WHAT" = "all" ]; then
  if [ -f frontend/package.json ]; then
    if [ ! -d frontend/node_modules ]; then step "npm install" npm --prefix frontend install --no-audit --no-fund; fi
    step "frontend build" npm --prefix frontend run build
  fi
fi

[ "$ran" -eq 0 ] && echo "Nothing to verify yet for '$WHAT'."
if [ "$fail" -eq 0 ]; then echo "VERIFY ($WHAT): PASS"; else echo "VERIFY ($WHAT): FAIL"; fi
exit "$fail"
