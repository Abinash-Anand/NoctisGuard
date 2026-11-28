# PRD — Sleepwalking Safety & Guidance System (MVP)

**Goal:** the `PLAN.md` §1 walkthrough works end to end on real data: a virtual watch streams a real Sleep-Accel night,
the backend predicts sleep live, arms itself, detects a get-up from deep sleep, guides/wakes/alerts based on beacon-estimated
position, and the front end shows all of it. Awake trips stay silent.

**How to use this file:** agents do the **first `- [ ]` task whose dependencies are all `- [x]`**, one task per run
(see `AGENTS.md` §6). A task is done only when **every** acceptance check passes **and** `bash scripts/verify.sh` passes.

States: `- [ ]` todo · `- [x]` done · `- [!]` blocked (with a `Blocked:` line underneath).

---

- [ ] **T1 — Project skeleton (backend + front end talking)**
  - Depends on: —
  - Plan refs: §4, §5, §7 (envelope only)
  - Build:
    - `backend/requirements.txt`: fastapi, uvicorn[standard], pydantic, pandas, numpy, scikit-learn, joblib, matplotlib, pytest, httpx.
    - `.venv` created with `python` (3.12); deps installed.
    - `app/main.py`: `GET /api/health` → `{"status":"ok"}`; `WS /ws` sends a `hello` envelope on connect and answers any `control.*` message with an `ack` envelope.
    - `app/schemas.py`: pydantic `Envelope {type, from, to, clock, seq, payload}` (alias `from` → `from_`).
    - Front end scaffolded in `frontend/` per `AGENTS.md` §2; Vite proxy for `/api` and `/ws`; `ws/client.ts` with auto-reconnect (1 s → max 5 s backoff); `App.tsx` shows a dark page with a "Connected / Reconnecting" indicator and the design palette as CSS variables.
    - `start.ps1`: starts backend (port 8000) and front end (port 5173) in two windows.
  - Acceptance:
    - [ ] `cd backend && ../.venv/Scripts/python -c "from fastapi.testclient import TestClient; from app.main import app; c=TestClient(app); assert c.get('/api/health').json()=={'status':'ok'}; ws=c.websocket_connect('/ws').__enter__(); assert ws.receive_json()['type']=='hello'; print('ok')"` prints `ok`.
    - [ ] `npm --prefix frontend run build` succeeds with strict TypeScript.
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T2 — Core decision logic + the 7 unit tests**
  - Depends on: T1
  - Plan refs: §6.2, §6.4, §11.1
  - Build (pure functions/classes, no I/O, no FastAPI imports):
    - `watch_side/geometry.py`: distance from a point to the nearest edge of a rectangle (0 inside); nearest Danger Zone.
    - `watch_side/safety_engine.py`: levels `safe/guide/wake/breach`; per-type thresholds (stairs 3.0/2.0 m, others 2.0/1.0 m); effects only on level change; hysteresis 0.3 m; voice repeat ≤ every 6 s; caregiver alert once per episode; inactive → no effects; `ack_awake()` clears; entering a Green Zone ends the episode with `endedBy` (`voice` | `prompt` | `caregiver`).
    - `watch_side/sleep_gate.py`: auto-arm (≥ 80% asleep in last 10 min), left-bed debounce (2 s), get-up decision from the last 5 min (`suspected_episode` | `awake_trip`), freeze while out of bed, auto-disarm in bed after 10 min wake, manual `auto | manual_on | off | pause(10 min)` override.
    - `tests/test_safety_engine.py` (3 tests) and `tests/test_sleep_gate.py` (4 tests), exactly as listed in `PLAN.md` §11.1.
  - Acceptance:
    - [ ] `cd backend && ../.venv/Scripts/python -m pytest -q` → **7 passed**.
    - [ ] `grep -rE "import (fastapi|sqlite3)|open\(" backend/app/watch_side/geometry.py backend/app/watch_side/safety_engine.py backend/app/watch_side/sleep_gate.py` finds nothing.
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T3 — Dataset → per-epoch summaries**
  - Depends on: T1
  - Plan refs: §2.1, §6.1
  - Precondition: `backend/pipeline/raw/` contains the unzipped Sleep-Accel files. **If not, mark this task `[!]` with
    `Blocked: run "bash scripts/get-data.sh"` and stop.** Don't download it yourself.
  - Build: `pipeline/p1_epochs.py`. Find the motion / heart-rate / labels files (inspect with `head` first; log the real layout as a `DECISION:`).
    Per subject: trim to the labeled window; 30-s epochs aligned to label timestamps; per epoch `hrMean, hrStd, motionStd,
    motionMeanAbsDiff, steps` (steps 0 if missing); HR gaps interpolated; **map label 4 → 3** (older-style deep-sleep stage, 356 epochs) and **drop -1** (unscored, 438 epochs).
    Real file formats (checked 2026-11-28; root `backend/pipeline/raw/motion-and-heart-rate-from-a-wrist-worn-wearable-and-labeled-sleep-from-polysomnography-1.0.0/`):
    `heart_rate/<id>_heartrate.txt` = `seconds,bpm` (comma) · `motion/<id>_acceleration.txt` = `seconds x y z` (space, ~1.3M lines; read with pandas, never whole into the console) ·
    `labels/<id>_labeled_sleep.txt` = `seconds stage` (space, 30-s steps from 0) · `steps/<id>_steps.txt` = `seconds,count` (comma).
    Times are seconds relative to PSG start; HR/motion/steps include **negative times** (days before the study), so trim to the label range.
    Write `backend/data/epochs/<subject>.csv` and one plot `backend/pipeline/out/night_<subject>.png` (HR, motion, stage).
  - Acceptance:
    - [ ] One CSV per usable subject (expect ≈ 31; log the count and any skipped subjects with a reason).
    - [ ] Script asserts: no NaN in the feature columns; stage ⊆ {0,1,2,3,5} after the 4 → 3 mapping; each subject has ≥ 4 h of epochs (or is skipped and logged).
    - [ ] The plot file exists. Describe in `progress.txt` what it shows (does deep sleep cluster early in the night?).
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T4 — Features, training, evaluation, export**
  - Depends on: T2, T3
  - Plan refs: §6.1, §11.2
  - Build:
    - `watch_side/sleepcore/features.py`: `build_features(epochs_df) -> DataFrame`. **Trailing windows only** (never `center=True`):
      current-epoch values, trailing 5- and 10-min mean/std of motion and HR, HR z-score against the night so far (expanding), minutes since start.
      The same function is used by training **and** live.
    - `pipeline/p2_train_eval.py`: 3 classes `wake/light/deep` (0 → wake; 1, 2, 5 → light; 3 → deep); `HistGradientBoostingClassifier`
      with `class_weight="balanced"`; GroupKFold(5) by subject with an **assert that no subject is in both train and test**;
      write `backend/data/metrics.json` with `kappa, sleepWakeAccuracy, recall{wake,light,deep}, confusion, nSubjects, evalMethod`.
    - `pipeline/p3_export.py`: pick 2–3 held-out demo subjects (prefer an early deep block + a later wake period);
      retrain on all other subjects → `backend/data/model.joblib`; export each demo night → `backend/data/nights/<subject>.json`
      (`subjectId, epochSec, startClock "23:00", epochs[{i, hrMean, hrStd, motionStd, motionMeanAbsDiff, steps, trueStage}]`);
      find a **deep-sleep get-up moment** and an **awake get-up moment** using the model's predictions + `sleep_gate` and
      write `backend/data/demo_moments.json` `{subjectId, deepEpoch, awakeEpoch}`; **assert** that the gate gives
      `suspected_episode` at `deepEpoch` and `awake_trip` at `awakeEpoch`, and that demo subjects aren't in the training set.
  - Acceptance:
    - [ ] Both scripts run without errors; asserts pass.
    - [ ] `metrics.json`, `model.joblib`, ≥ 2 `nights/*.json`, and `demo_moments.json` exist.
    - [ ] The metrics are written to `progress.txt` **as measured**. Don't tune on the demo subjects.
    - [ ] `grep -rn "center=True" backend/` finds nothing.
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T5 — Home layouts, virtual watch, beacon radio, positioning**
  - Depends on: T2
  - Plan refs: §6.3, §8 (presets)
  - Build:
    - `config/layouts.py`: `house` (12 × 8 m: Bed, Bathroom green; Stairs, Front Door, Kitchen danger; + 2 hallway beacons) and
      `flat` (10 × 7 m: Bed, Bathroom green; Front Door, Balcony Door, Kitchen danger; + 1 hallway beacon). One beacon per zone. Rooms for drawing.
    - `config/profile.json`: `{ "userName": "Alex", "caregiver": {"name": "Sam", "relation": "partner"}, "layout": "house" }`.
    - `device_sim/beacon_radio.py`: `rssi = -59 - 10*2.2*log10(max(d, 0.1)) + noise`; noise σ = 0 (default) or 3 dB; seeded RNG.
    - `watch_side/positioning.py`: ~1 s moving average per beacon; grid search at 0.1 m for the least-squares best point.
    - `device_sim/virtual_watch.py`: loads a night JSON; `next_epoch()`; `seek(epoch)`; holds the true position; `walk_to(path, speed_mps=0.8)` advances per tick.
  - Acceptance:
    - [ ] Inline check (no new test file): with noise off, the estimate is within 0.1 m of the truth at 3 points in each layout. Log the command and the result.
    - [ ] With noise on (σ = 3 dB), log the average error over 50 random points (no assert).
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T6 — Live backend: sim loop, model, alerts, history, API, scenarios, smoke test**
  - Depends on: T4, T5
  - Plan refs: §6.1 (fallback), §6.5, §6.6, §7
  - Build:
    - `watch_side/sleep_model.py`: loads `model.joblib`; `predict(epochs_so_far)` via `build_features`; **oracle fallback** if the model
      file is missing (returns the lab stage with `source: "oracle"`).
    - `sim_loop.py`: asyncio loop; position tick 10 Hz; sleep tick per replay epoch (default 60× → 0.5 s); replay clock from `startClock`;
      wires watch → radio → positioning → gate → engine → effects → messages; full `state` on connect and at 10 Hz.
    - Every message type and control in `PLAN.md` §7 is implemented.
    - `cloud_side/notifier.py` (emits `caregiver.alert`), `cloud_side/history.py` (SQLite `runs` + `events`; `backend/data/history.sqlite`).
    - REST: `/api/health`, `/api/profile`, `/api/layouts`, `/api/nights`, `/api/metrics`, `/api/history?run=`, `POST /api/reset`.
    - `scenarios.py`: `deep_to_stairs`, `awake_trip`, `redirect_works` (seek via `demo_moments.json`, let the gate arm, walk a fixed path; `redirect_works` turns back at the guide distance).
    - `tests/smoke_ws.py` (a plain script, not pytest): uses `TestClient`; runs `deep_to_stairs` and `awake_trip` (it may raise the replay speed so the whole run takes < 60 s).
  - Acceptance:
    - [ ] `smoke_ws.py` exits 0 and checks: **deep_to_stairs** → `watch.command SPEAK` before `VIBRATE`/`SHOW_PROMPT` before `caregiver.alert`, and log events in the order `left_bed, suspected_episode, guide_voice, wake_prompt, breach, caregiver_alerted`; **awake_trip** → `awake_trip` logged and **no** `SPEAK` and **no** `caregiver.alert`; `/api/history` returns the run's events.
    - [ ] With `model.joblib` temporarily renamed, the backend still starts and `state.latestPrediction.source == "oracle"` (rename it back).
    - [ ] Still 7 passed in pytest.
    - [ ] `bash scripts/verify.sh` passes (it runs the smoke script once this file exists).

- [ ] **T7 — Front end: home map, status and controls**
  - Depends on: T6
  - Plan refs: §7, §8; `AGENTS.md` §5
  - Build: `types.ts` mirroring the §7 messages; `store/useStore.ts`; `TopBar.tsx` (Sleep Mode AUTO/Manual/Off/Pause with the armed state,
    layout switch, play/pause/speed, clock + "Clock time illustrative"); `HomeMap.tsx` (rooms, zones, dashed guide/wake rings, beacons with signal bars,
    hollow true dot + solid estimated dot, drag → `control.move` throttled to ~20/s, amber path light + dashed line to the bed while guiding,
    voice caption banner `data-testid="voice-caption"`, status card with decision / nearest zone / distance / level `data-testid="status-decision"`,
    "Simulated" badge).
  - Acceptance:
    - [ ] `npm --prefix frontend run build` passes.
    - [ ] The front end sends only `control.*` / `watch.ack_awake` messages and has **no** distance/level logic of its own (`grep -rn "Math.hypot\|guideAt" frontend/src` finds only display code, which you justify in the log).
    - [ ] Both `data-testid`s are present.
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T8 — Front end: watch, caregiver, message feed, timeline, model card, Morning Log**
  - Depends on: T7
  - Plan refs: §1, §7, §8; `AGENTS.md` §5
  - Build: `WatchMock.tsx` (on `SPEAK`: `speechSynthesis` with rate 0.85, pitch 0.9 + caption; `STOP_SPEECH` cancels; `VIBRATE` → soft wobble + `navigator.vibrate` if available;
    `SHOW_PROMPT` → "Are you awake?" + "I'm awake" button → `watch.ack_awake`; `data-testid="watch-prompt"`; the first user click warms up speech);
    `CaregiverPhone.tsx` (`data-testid="caregiver-card"`: "{userName} is at the {zone} — {clock}"); `MessageFeed.tsx` (`data-testid="message-feed"`, ≤ 50 lines);
    `SystemStrip.tsx` (Watch ⇄ Server ⇄ Caregiver, the active link glows briefly per message); `SleepTimeline.tsx` (predicted vs lab stages filling in live,
    "now" marker, "Real Apple Watch data (Sleep-Accel, PhysioNet)"; shows "Lab-scored stage (model pending)" when `source == "oracle"`);
    `ModelCard.tsx` (from `/api/metrics`); `MorningLog.tsx` (`data-testid="log-list"`, from `/api/history`, refreshes on `log.event`, survives reload);
    footer "Prototype — not a medical device".
  - Acceptance:
    - [ ] `npm --prefix frontend run build` passes.
    - [ ] All six `data-testid`s from `AGENTS.md` §5 are present.
    - [ ] Honesty labels from `AGENTS.md` §5 are present (`grep` them and log the result).
    - [ ] `bash scripts/verify.sh` passes.

- [ ] **T9 — Demo wiring + MVP walkthrough**
  - Depends on: T8
  - Plan refs: §1, §9, §11.3, §14
  - Build: `DemoButtons.tsx` ("▶ Deep sleep → stairs", "▶ Awake trip", "▶ Redirect works" → `control.scenario`); noise toggle (off | realistic);
    "Start night" button (plays the replay + warms up speech); reconnect shows full state again; `start.ps1` final (installs nothing, just starts both).
  - Acceptance:
    - [ ] `bash scripts/verify.sh` passes (pytest, smoke, front-end build).
    - [ ] In `progress.txt`, write a table mapping each step of `PLAN.md` §1 to the component/module that implements it, and mark anything missing.
    - [ ] Write the human checklist from `PLAN.md` §11.3 into `progress.txt` under `HUMAN CHECK NEEDED:` (you can't hear or see the UI).

---

## MVP done when
All T1–T9 are `- [x]`, `bash scripts/verify.sh` passes, and a human has done the `PLAN.md` §11.3 click-through.
Then run `scripts/polish-loop.sh` against `SCORECARD.md`.
