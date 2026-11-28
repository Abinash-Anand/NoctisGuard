# AGENTS.md — rules for every coding agent working in this repo

Two developers build this repo in parallel, each with an agent, on different machines:

| Track | Who | Agent | Branch | Task list | Log |
|---|---|---|---|---|---|
| **backend** | backend dev | Claude (`claude -p`) | `backend` | `PRD-backend.md` | `progress-backend.txt` |
| **frontend** | frontend dev | Codex (`codex exec`) | `frontend` | `PRD-frontend.md` | `progress-frontend.txt` |

**Know your track before you do anything.** The loop tells you in its prompt (`TRACK=backend` or `TRACK=frontend`). If you're
running without the loop, your track is the branch name.

Read **this file, your PRD, the end of your progress log, `contracts/protocol.md` and `contracts/REQUESTS.md` on every run.**
`PLAN.md` is the full design reference: read the sections a task points to. **Where `PLAN.md` and this file or `contracts/` disagree,
this file and `contracts/` win.** Don't edit `PLAN.md` or this file.

---

## 1. Hard rules

1. **Never ask questions.** No human is watching. When something is unclear, pick the simplest reasonable default that fits
   `PLAN.md` and the contract, keep going, and log it as a `DECISION:` line (§8).
2. **Stay in your lane (§2).** Never edit files the other track owns. The loop rejects any run that does. If you need something
   from the other track, add a request to `contracts/REQUESTS.md` (§7).
3. **The contract is law.** All backend ⇄ front-end traffic follows `contracts/protocol.md`. Don't invent fields or messages.
4. **One task per run.** Do only the first unchecked task in your PRD whose dependencies are done (or one open request addressed to you, §7).
5. **Don't commit, push, branch, merge, tag, reset or stash.** The loop makes Git checkpoints; humans merge at sync points (§9).
   Read-only git (`git status`, `git diff`, `git log`) is fine.
6. **Keep it simple.** No auth, no accounts, no Docker, no extra services, no libraries beyond §4. Adding any other dependency
   → log a `DECISION:` with the reason.
7. **Tests: only the listed ones** (`PLAN.md` §11): 7 pytest tests in 2 files, plain `assert`s in the pipeline scripts, and the
   WebSocket smoke script `backend/tests/smoke_ws.py`. The front end has no test suite; its check is the build. No Playwright, no coverage tooling.
8. **Never commit or print the raw dataset.** `backend/pipeline/raw/` is gitignored. Look at big files with `head` only.
9. **No network at app runtime.** The app must work offline: no CDNs, no web fonts, no external APIs.
10. **Honesty in the UI.** Never show the lab-scored stage as a model prediction (`source: "oracle"` → "Lab-scored stage (model pending)").
    Sample/mock numbers are labeled as such. Never claim medical accuracy.
11. **Finish cleanly:** run the task's acceptance checks **and** `bash scripts/verify.sh <your track>`. Tick the boxes only if both pass.
    If a task can't be done right now, mark it blocked (§7) and stop. Stop any server you start.

---

## 2. Ownership: who may edit what

| Path | backend track | frontend track |
|---|---|---|
| `backend/**`, `scripts/**`, `start.ps1` | ✅ edit | ❌ never |
| `frontend/**` | ❌ never | ✅ edit |
| `contracts/protocol.md`, `contracts/layouts.json`, `contracts/fixtures/**` | ✅ edit (protocol §6 rules) | ❌ read only |
| `contracts/REQUESTS.md` | ✅ add / close requests | ✅ add / close requests |
| `PRD-backend.md`, `progress-backend.txt` | ✅ | ❌ |
| `PRD-frontend.md`, `progress-frontend.txt` | ❌ | ✅ (tick boxes, append to the log) |
| `AGENTS.md`, `CLAUDE.md`, `PLAN.md`, `SCORECARD.md` text, `.gitignore`, `.gitattributes` | ❌ humans only | ❌ humans only |

---

## 3. Folder structure (create files only where shown)

```
sleepwalk-safety/
  AGENTS.md  CLAUDE.md  PLAN.md  SCORECARD.md
  PRD-backend.md  progress-backend.txt  PRD-frontend.md  progress-frontend.txt
  start.ps1                       # (backend track) starts backend + front end for the demo (Windows)
  contracts/                      # shared contract (backend track edits; frontend reads)
    protocol.md  layouts.json  REQUESTS.md
    fixtures/*.json               # recorded message sequences for mock mode
    fixtures/api/*.json           # sample REST responses
  scripts/
    mvp-loop.sh  polish-loop.sh  verify.sh  get-data.sh  lib.sh
  backend/
    requirements.txt
    app/
      main.py  schemas.py  sim_loop.py  scenarios.py
      config/profile.json  config/layouts.py      # layouts.py LOADS contracts/layouts.json
      device_sim/virtual_watch.py  device_sim/beacon_radio.py
      watch_side/sleepcore/features.py
      watch_side/sleep_model.py  watch_side/sleep_gate.py
      watch_side/positioning.py  watch_side/geometry.py  watch_side/safety_engine.py
      cloud_side/notifier.py  cloud_side/history.py
    pipeline/
      raw/  out/                  # gitignored
      p1_epochs.py  p2_train_eval.py  p3_export.py
    data/
      epochs/  history.sqlite     # gitignored
      nights/<subject>.json  model.joblib  metrics.json  demo_moments.json
    tests/
      test_safety_engine.py  test_sleep_gate.py  smoke_ws.py
  frontend/
    index.html  package.json  vite.config.ts  tsconfig*.json
    src/
      main.tsx  App.tsx  index.css  types.ts
      ws/client.ts  store/useStore.ts
      components/
        TopBar.tsx  SleepTimeline.tsx  ModelCard.tsx  HomeMap.tsx  WatchMock.tsx
        CaregiverPhone.tsx  MessageFeed.tsx  SystemStrip.tsx  MorningLog.tsx  DemoButtons.tsx
```
Every Python package folder gets an empty `__init__.py`.

---

## 4. Tech stack (fixed)

| Part | Choice |
|---|---|
| Backend | Python **3.12** (use `python`, **not** `python3`, which is 3.14 on the backend machine), FastAPI, uvicorn, pydantic v2 |
| ML / data | pandas, numpy, scikit-learn (`HistGradientBoostingClassifier`), joblib, matplotlib (plots only) |
| Storage | SQLite via stdlib `sqlite3` |
| Backend tests | pytest |
| Front end | Vite + React 18+ + TypeScript (strict) + Tailwind CSS v4 (`@tailwindcss/vite`) + Zustand |
| Map | SVG with `viewBox` in **meters** |
| Charts | Hand-drawn SVG (no chart library) |
| Voice | Browser `speechSynthesis` in the watch mock-up |
| Realtime | One WebSocket at `/ws`, protocol in `contracts/protocol.md` |

Ports: backend `8000`, front end `5173`. Vite proxies `/api` and `/ws` → `http://localhost:8000`.
The Python venv lives at the repo root in `.venv/`. On Windows its Python is `.venv/Scripts/python`; elsewhere `.venv/bin/python`.

---

## 5. Commands

Run from the repo root in **bash** (Git Bash on Windows).

| What | Command | Track |
|---|---|---|
| Create venv (once) | `python -m venv .venv` | backend |
| Install backend deps | `.venv/Scripts/python -m pip install -r backend/requirements.txt` | backend |
| Get the dataset (human, once) | `bash scripts/get-data.sh` | backend |
| Pipeline steps | `cd backend && ../.venv/Scripts/python -m pipeline.p1_epochs` (then `p2_train_eval`, `p3_export`) | backend |
| Unit tests | `cd backend && ../.venv/Scripts/python -m pytest -q` | backend |
| Smoke test / record fixtures | `cd backend && ../.venv/Scripts/python tests/smoke_ws.py [--record]` | backend |
| Run backend | `cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000` | backend |
| Install front end | `npm --prefix frontend install` | frontend |
| Run front end (mock) | `npm --prefix frontend run dev`, then open `http://localhost:5173/?mock=1` | frontend |
| Type-check + build | `npm --prefix frontend run build` (`tsc -b && vite build`) | frontend |
| **Verify your track** | `bash scripts/verify.sh backend` · `bash scripts/verify.sh frontend` · `bash scripts/verify.sh all` | both |
| Demo (human, PowerShell) | `.\start.ps1` | — |

**Servers:** never leave one running. To check something live, start it in the background, check it, then kill it.
`smoke_ws.py` uses FastAPI's `TestClient` and needs no running server. **Scaffolding:** create the Vite app non-interactively;
if a scaffolder prompts, write the files by hand instead.

---

## 6. Design guidelines (front end)

**Mood:** calm, night-time, trustworthy. This is a safety tool, not a game.

- **Palette** (CSS variables in `index.css`, dark theme only):
  - background `#0B1020`, panels `#121A2E`, borders `#24304D`
  - text `#E6EAF2`, muted text `#9AA6BF`
  - **safe / green zones** `#3FB68B` · **guide / path light (amber)** `#F5A524` · **wake** `#F0803C` · **danger / breach** `#E5484D`
  - accent for data / model `#6E9BFF`
  - Levels use the same colors everywhere: safe = green, guide = amber, wake = orange, breach = red.
- **Type:** system font stack (no web fonts). Body ≥ 16 px. Key numbers (distance, level, clock) ≥ 32 px, tabular numbers.
  It must be **readable on a projector from the back row**.
- **Layout:** `PLAN.md` §8: top bar + timeline, map on the left (~60%), right column with system strip, watch, caregiver phone,
  message feed; Morning Log along the bottom. Min width 1280 px; no mobile layout needed.
- **Motion:** smooth and gentle, 200–400 ms ease. No flashing or strobing, even for alerts. The watch "shake" is a soft wobble.
  Respect `prefers-reduced-motion`.
- **Map:** zones as soft filled rectangles with labels; dashed rings at the guide and wake distances; beacons as small icons with
  1–4 signal bars; **true position = hollow grey circle**, **estimated position = solid circle**; amber glow + dashed path to the bed while guiding.
- **Copy:** short, calm, plain words. The voice line is exactly **"Stop. Turn around. Walk back to bed."** The watch prompt is exactly
  **"Are you awake?"** with one button **"I'm awake"**.
- **Message feed:** monospace, newest at the top, colored `from → to` tag, then the message's `summary`; at most 50 lines.
- **Honesty labels:** "Real Apple Watch data (Sleep-Accel, PhysioNet)" on the timeline; "Simulated" badge on the map and beacons;
  "Clock time illustrative" next to the clock; footer "Prototype — not a medical device"; "MOCK DATA" badge in mock mode.
- **Accessibility:** text contrast ≥ 4.5:1; every control is a real `<button>`/`<select>` with a visible focus ring; color is never
  the only signal (also show the level as text).
- **Test hooks:** `data-testid` on `status-decision`, `voice-caption`, `watch-prompt`, `caregiver-card`, `message-feed`, `log-list`.

---

## 7. PRD tasks, blocked tasks and requests

- Task states: `- [ ]` todo · `- [x]` done · `- [!]` blocked.
- **Order of work each run:**
  1. If your log's latest entry says `VERIFY FAILED` or `OWNERSHIP VIOLATION`, fix that first.
  2. Else, if `contracts/REQUESTS.md` has an open request **addressed to your track** that takes ≤ 30 min, do it (one per run), tick it, move it to Done.
  3. Else, do the **first `- [ ]` task in your PRD whose "Depends on" tasks are all `- [x]`**.
  4. If none qualifies, write `NOTHING TO DO: <reason>` in your log and stop.
- **Blocked:** change `- [ ]` to `- [!]`, add `Blocked: <reason + what a human must do>` under the task, log it, stop. A human resets it.
- **Requests:** to ask the other track for something, add a line to `contracts/REQUESTS.md` (format in that file) and carry on with
  anything that doesn't depend on it. Never work around a missing backend feature with fake logic in the front end.
- Don't rewrite tasks or acceptance criteria. If one is wrong, follow the contract and `PLAN.md`, do the sensible thing, and log a `DECISION:`.

---

## 8. Logging (append to **your** log only, never rewrite it)

At the end of every run, append one block to `progress-<track>.txt`:
```
## <ISO date-time> · <track> · <loop: mvp|polish> · <task id, request id, or "polish">
DONE: <what you built, 1–3 lines>
DECISION: <any default you chose and why>        (repeat as needed)
CONTRACT CHANGE: <backend only, if any>          (see contracts/protocol.md §6)
REQUEST: <id> added for <other track>            (if any)
CHECKS: <acceptance checks + verify.sh: passed/failed>
NEXT: <what the next run should do>
```
The polish loop (frontend) also appends `POLISH_SCORE: <0-100>` as the **last line** of its block (see `SCORECARD.md`).

---

## 9. Git and sync points (humans do these)

- Each track works on its own branch: `backend` or `frontend`. The loop commits after every passing run (optionally pushes with `PUSH=1`).
- **Contract changes reach the other track only through `main`.** The backend dev merges contract changes into `main` quickly; the
  frontend dev runs `git merge origin/main` to pick them up.

| Sync | When | Who does what |
|---|---|---|
| **S0** | Before either loop starts | Contract, fixtures, PRDs and scripts are on `main`; both branches start from it |
| **S1** | Backend B1 done | Backend dev merges `backend` → `main`; frontend dev merges `main` → `frontend` and tries the real backend once (no `?mock=1`) |
| **S2** | Backend B6 done (fixtures re-recorded) + frontend F4 done | Both merge into `main`, then `main` into both branches; frontend loop runs F5; both do the `PLAN.md` §11.3 click-through |
| **S3** | Before the demo | Final merge to `main`, frontend polish loop, rehearsal |
