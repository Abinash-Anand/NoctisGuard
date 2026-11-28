# AGENTS.md — rules for every coding agent working in this repo

This repo is built by an **autonomous loop** (`scripts/mvp-loop.sh`, then `scripts/polish-loop.sh`).
Each run of the loop calls you once. Read this file, `PRD.md` and `progress.txt` **every time** before you change anything.
`PLAN.md` is the full design reference. Read the sections a task points to. **Do not edit `PLAN.md`.**

---

## 1. Hard rules

1. **Never ask questions.** No human is watching. When something is unclear, pick the simplest reasonable default
   that fits `PLAN.md`, keep going, and log it in `progress.txt` as a `DECISION:` line (§7).
2. **One task per run.** In the MVP loop, do only the first unchecked task in `PRD.md` whose dependencies are done.
   Don't start the next one.
3. **Don't commit, branch, tag, push or reset.** The loop script makes all Git checkpoints. Read-only git
   (`git status`, `git diff`, `git log`) is fine.
4. **Keep it simple.** No auth, no accounts, no Docker, no extra services, no state-management or UI libraries beyond §2.
   Adding any other dependency → log a `DECISION:` with the reason.
5. **Tests: only the ones listed** (`PLAN.md` §11): 7 pytest tests in 2 files, plain `assert`s in the pipeline scripts, and
   the one WebSocket smoke script (`backend/tests/smoke_ws.py`). Don't add more tests, Playwright, or coverage tooling.
6. **Never commit or print the raw dataset.** `backend/pipeline/raw/` is gitignored. Don't open huge files whole; use `head`.
7. **No network at app runtime.** The app must work offline: no CDNs, no web fonts, no external APIs.
8. **Honesty in the UI.** Never show the lab-scored stage as a model prediction. If the model isn't ready, the UI says
   **"Lab-scored stage (model pending)"**. Never claim medical accuracy anywhere.
9. **Finish cleanly:** run the task's acceptance checks **and** `bash scripts/verify.sh`. Tick the box only if both pass.
   If a task is impossible right now (e.g. dataset missing), mark it blocked (§6) and stop.

---

## 2. Tech stack (fixed)

| Part | Choice |
|---|---|
| Backend | Python **3.12** (use `python`, **not** `python3`, which is 3.14 here), FastAPI, uvicorn, pydantic v2 |
| ML / data | pandas, numpy, scikit-learn (`HistGradientBoostingClassifier`), joblib |
| Storage | SQLite via stdlib `sqlite3` |
| Backend tests | pytest |
| Front end | Vite + React 18+ + TypeScript (strict) + Tailwind CSS v4 (`@tailwindcss/vite` plugin) + Zustand |
| Map | SVG with `viewBox` in **meters** |
| Charts | Hand-drawn SVG (no chart library) |
| Voice | Browser `speechSynthesis` in the watch mock-up |
| Realtime | One WebSocket at `/ws` (protocol: `PLAN.md` §7) |

Ports: backend `8000`, front end `5173`. Vite proxies `/api` and `/ws` → `http://localhost:8000`.
Python venv lives at the repo root in `.venv/`. On Windows its Python is `.venv/Scripts/python`; elsewhere `.venv/bin/python`.

---

## 3. Folder structure (create files only where shown)

```
sleepwalk-safety/
  AGENTS.md  CLAUDE.md  PLAN.md  PRD.md  SCORECARD.md  progress.txt
  start.ps1                       # starts backend + front end for the demo (Windows)
  scripts/
    mvp-loop.sh  polish-loop.sh  verify.sh  get-data.sh
  backend/
    requirements.txt
    app/
      main.py  schemas.py  sim_loop.py  scenarios.py
      config/profile.json  config/layouts.py
      device_sim/virtual_watch.py  device_sim/beacon_radio.py
      watch_side/sleepcore/features.py
      watch_side/sleep_model.py  watch_side/sleep_gate.py
      watch_side/positioning.py  watch_side/geometry.py  watch_side/safety_engine.py
      cloud_side/notifier.py  cloud_side/history.py
    pipeline/
      raw/                        # dataset (gitignored)
      out/                        # plots (gitignored)
      p1_epochs.py  p2_train_eval.py  p3_export.py
    data/
      epochs/<subject>.csv        # per-epoch summaries (gitignored, regenerable)
      nights/<subject>.json  model.joblib  metrics.json  demo_moments.json
      history.sqlite              # gitignored
    tests/
      test_safety_engine.py  test_sleep_gate.py  smoke_ws.py
  frontend/
    index.html  package.json  vite.config.ts  tsconfig*.json
    src/
      main.tsx  App.tsx  index.css
      ws/client.ts  store/useStore.ts  types.ts
      components/
        TopBar.tsx  SleepTimeline.tsx  ModelCard.tsx  HomeMap.tsx  WatchMock.tsx
        CaregiverPhone.tsx  MessageFeed.tsx  SystemStrip.tsx  MorningLog.tsx  DemoButtons.tsx
```
Every Python package folder gets an empty `__init__.py`.

---

## 4. Commands

Run everything from the repo root in **bash** (Git Bash on Windows).

| What | Command |
|---|---|
| Create venv (once) | `python -m venv .venv` |
| Install backend deps | `.venv/Scripts/python -m pip install -r backend/requirements.txt` |
| Get the dataset (human, once) | `bash scripts/get-data.sh` |
| Build per-epoch data | `cd backend && ../.venv/Scripts/python -m pipeline.p1_epochs` |
| Train + evaluate | `cd backend && ../.venv/Scripts/python -m pipeline.p2_train_eval` |
| Export model + nights | `cd backend && ../.venv/Scripts/python -m pipeline.p3_export` |
| Unit tests | `cd backend && ../.venv/Scripts/python -m pytest -q` |
| Smoke test (full flow over WebSocket) | `cd backend && ../.venv/Scripts/python tests/smoke_ws.py` |
| Run backend | `cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000` |
| Install front end | `npm --prefix frontend install` |
| Run front end | `npm --prefix frontend run dev` |
| Type-check + build front end | `npm --prefix frontend run build` (must run `tsc -b` before `vite build`) |
| **Verify everything** | `bash scripts/verify.sh` |
| Demo (human, PowerShell) | `.\start.ps1` |

**Long-running servers:** never leave a server running when you finish. To check something against a live server,
start it in the background, check it, then kill it. `smoke_ws.py` uses FastAPI's `TestClient`, so it needs no running server.

**Scaffolding:** create the Vite app non-interactively. If a scaffolder prompts, write the files by hand instead.

---

## 5. Design guidelines (front end)

**Mood:** calm, night-time, trustworthy. This is a safety tool, not a game.

- **Palette** (CSS variables in `index.css`, dark theme only):
  - background `#0B1020`, panels `#121A2E`, borders `#24304D`
  - text `#E6EAF2`, muted text `#9AA6BF`
  - **safe / green zones** `#3FB68B` · **guide / path light (amber)** `#F5A524` · **wake** `#F0803C` · **danger / breach** `#E5484D`
  - accent for data / model `#6E9BFF`
  - Levels always use the same colors everywhere: safe = green, guide = amber, wake = orange, breach = red.
- **Type:** system font stack (no web fonts). Body ≥ 16 px. Key numbers (distance, level, clock) ≥ 32 px, tabular numbers.
  It must be **readable on a projector from the back row**.
- **Layout:** follow `PLAN.md` §8: top bar + timeline, map on the left (~60%), right column with system strip, watch,
  caregiver phone, message feed; Morning Log along the bottom. Min width 1280 px; no mobile layout needed.
- **Motion:** smooth and gentle, 200–400 ms ease. No flashing or strobing, even for alerts. The watch "shake" is a soft wobble.
  Respect `prefers-reduced-motion`.
- **Map:** zones as soft filled rectangles with labels; dashed rings at the guide and wake distances; beacons as small icons
  with 1–4 signal bars; **true position = hollow grey circle**, **estimated position = solid circle**; amber glow + dashed path
  to the bed while guiding.
- **Copy:** short, calm, plain words. The voice line is exactly: **"Stop. Turn around. Walk back to bed."**
  The watch prompt is exactly: **"Are you awake?"** with one button **"I'm awake"**.
- **Message feed:** monospace, newest at the top, colored `from → to` tag, at most ~50 lines kept.
- **Honesty labels:** "Real Apple Watch data (Sleep-Accel, PhysioNet)" on the timeline; "Simulated" badge on the map and beacons;
  "Clock time illustrative" next to the clock; small footer "Prototype — not a medical device".
- **Accessibility:** contrast ≥ 4.5:1 for text; every control is a real `<button>` with a visible focus ring; colors are never
  the only signal (also show the level as text).
- **Test hooks:** add `data-testid` on `status-decision`, `voice-caption`, `watch-prompt`, `caregiver-card`, `message-feed`, `log-list`.

---

## 6. Working with `PRD.md`

- Task states: `- [ ]` todo · `- [x]` done · `- [!]` blocked.
- Pick the **first `- [ ]` task whose "Depends on" tasks are all `- [x]`**. If none qualifies, write
  `NOTHING TO DO: <reason>` in `progress.txt` and stop.
- Blocked: change `- [ ]` to `- [!]`, add one line under the task, `Blocked: <reason + what a human must do>`, log it, stop.
  A human turns `[!]` back into `[ ]` once it's fixed.
- Don't rewrite tasks or acceptance criteria. If one is wrong, follow `PLAN.md`, do the sensible thing, and log a `DECISION:`.

---

## 7. Logging to `progress.txt` (append only, never rewrite)

At the end of every run, append one block:
```
## <ISO date-time> · <loop: mvp|polish> · <task id or "polish">
DONE: <what you built, 1–3 lines>
DECISION: <any default you chose and why>   (repeat as needed)
CHECKS: <which acceptance checks + verify.sh passed/failed>
NEXT: <what the next run should do>
```
The polish loop also appends `POLISH_SCORE: <0-100>` as the **last line** of its block (see `SCORECARD.md`).
