# NoctisGuard integrated dashboard

The reviewed dashboard now consumes FastAPI state through `/ws`. The backend owns decisions, distances, escalation, movement/collision, radio scans, sensors and SQLite history. The frontend renders those values and sends typed controls; it retains the approved palette, drawing, layout and devices.

## Run

Python 3.12 recommended; validated here with Python 3.14 and Node 24.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

Start backend in one terminal:

```powershell
cd backend
../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another: `npm --prefix frontend run dev`. Open <http://127.0.0.1:5173/>. Vite proxies `/api` and `/ws` to 8000. The model and three held-out night exports are committed. Runtime needs no external APIs, fonts or CDNs.

## Rehearse

- Live replay starts paused. Enable spoken guidance, select Auto and keep noise off for repeatable scenarios.
- Deep sleep → stairs drives recorded predictions and a simulated walk through voice, wake prompt and caregiver alert. Pause freezes the simulation and device feedback; Play resumes.
- “I'm awake” stops feedback and pauses Sleep Mode for ten simulated minutes. Select Auto or Reset before another escalation. Off intentionally suppresses interventions.
- Awake trip produces no intervention. Gentle redirection returns to a safe zone. Flat scenarios use the balcony thresholds.
- Sensor pins pauses replay. Add/move/name 3–24 spread-out pins, then Done editing applies atomically. Invalid/stale edits remain drafts. Escape discards; reopen after another browser edits. Per-layout configurations survive server restart/reset. Old isolated-preview localStorage pins are not silently imported.
- Reload during an active alert restores charts, history and caregiver state without replaying device commands.

Local English browser speech has no repeat queue. Desktop computers normally have only the visual vibration pulse; supported devices also receive `navigator.vibrate`. Actual speaker/haptic performance needs a human device check.

## Offline fixtures

<http://127.0.0.1:5173/?mock=1> dynamically loads real backend recordings; no WebSocket. Both layouts support deep/awake/redirect/ack recordings. Play/pause controls recording timing; Reset restarts. Live-only mode/speed/seek/noise/movement/sensor editing is disabled. MOCK DATA stays visible.

## Verify

```powershell
./scripts/verify.ps1 all
```

Git Bash equivalent: `bash scripts/verify.sh all`. Native PowerShell avoids MSYS startup restrictions on this machine. Checks include JSON, Python compilation, seven unit tests, WebSocket/integration smoke, strict TS and production build. Regenerate fixtures from backend with `../.venv/Scripts/python tests/smoke_ws.py --record`.

Causal preprocessing was rerun on 30 retained subjects / 25,805 epochs. Subject-separated five-fold evaluation: sleep/wake balanced accuracy 76.9%, kappa 0.476; always-asleep plain-accuracy baseline 91.5%. The final model excludes all three demo subjects. Raw PSG retains W/N1/N2/N3/REM; model predictions remain wake/non-deep/deep. These metrics do not validate sleepwalking detection or intervention efficacy. Location, BLE, movement and notifications are simulated.

See [Claude's integration handoff](../contracts/INTEGRATION_REVIEW.md). Collaborator review is required before merge.
