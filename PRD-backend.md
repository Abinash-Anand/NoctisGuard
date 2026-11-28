# PRD — Backend track (owner: backend dev + Claude)

**Goal:** a Python backend that streams a real Sleep-Accel night through a virtual watch, predicts sleep live, decides when
a get-up is a suspected sleepwalking episode, estimates position from simulated beacon signals, runs the safety engine,
and talks to the front end **exactly as `contracts/protocol.md` says**.

**Scope:** only `backend/`, `scripts/`, `start.ps1`, `contracts/`, this file and `progress-backend.txt` (see `AGENTS.md` §2).
Never touch `frontend/`. Read `contracts/REQUESTS.md` at the start of every run.

**How to use this file:** do the **first `- [ ]` task whose dependencies are all `- [x]`**, one task per run. A task is
done only when **every** acceptance check passes **and** `bash scripts/verify.sh backend` passes.
States: `- [ ]` todo · `- [x]` done · `- [!]` blocked (with a `Blocked:` line underneath).

Raw dataset root: `backend/pipeline/raw/motion-and-heart-rate-from-a-wrist-worn-wearable-and-labeled-sleep-from-polysomnography-1.0.0/`

---

- [x] **B1 — Backend skeleton that speaks the contract**
  - Depends on: —
  - Refs: `PLAN.md` §4–§6.6, `contracts/protocol.md` §1, §4
  - Build:
    - `backend/requirements.txt`: fastapi, uvicorn[standard], pydantic, pandas, numpy, scikit-learn, joblib, matplotlib, pytest, httpx.
    - `.venv` at the repo root, created with `python` (3.12); deps installed.
    - `app/schemas.py`: pydantic `Envelope` matching protocol §1 (field `from` via alias); helpers to build server messages with an increasing `seq` and a `summary`.
    - `app/main.py`: `GET /api/health`; `GET /api/profile` (from `app/config/profile.json`, same content as `contracts/fixtures/api/profile.json`);
      `GET /api/layouts` (loads `contracts/layouts.json`, **no copy**); `WS /ws` sends `hello` on connect and replies `ack` to every message.
    - Empty `__init__.py` in every package.
    - `start.ps1` at the repo root: starts the backend on 8000 in a new window and, **if `frontend/package.json` exists**, the front end on 5173.
  - Acceptance:
    - [x] `cd backend && ../.venv/Scripts/python -c "from fastapi.testclient import TestClient; from app.main import app; import json; c=TestClient(app); assert c.get('/api/health').json()=={'status':'ok'}; assert c.get('/api/layouts').json()==json.load(open('../contracts/layouts.json')); ws=c.websocket_connect('/ws').__enter__(); m=ws.receive_json(); assert m['type']=='hello' and m['payload']['protocolVersion']==1 and {'from','to','clock','seq','summary','payload'}<=m.keys(); print('ok')"` prints `ok`.
    - [x] `bash scripts/verify.sh backend` passes.

- [x] **B2 — Core decision logic + the 7 unit tests**
  - Depends on: B1
  - Refs: `PLAN.md` §6.2, §6.4, §11.1
  - Build (pure functions/classes, no I/O, no FastAPI imports):
    - `watch_side/geometry.py`: distance from a point to a rectangle's nearest edge (0 inside); nearest danger zone.
    - `watch_side/safety_engine.py`: levels `safe/guide/wake/breach` using each zone's `guideAt`/`wakeAt`; effects only on level change;
      hysteresis 0.3 m; voice repeat ≤ every 6 s; caregiver alert once per episode; inactive → no effects; `ack_awake()` clears;
      entering any green zone ends the episode with `endedBy`. Effects map 1:1 to protocol `watch.command` / `caregiver.alert` / `log.event`.
    - `watch_side/sleep_gate.py`: auto-arm (≥ 80% asleep in the last 10 min), left-bed debounce (2 s), get-up decision from the last 5 min
      (`suspected_episode` | `awake_trip`), freeze while out of bed, auto-disarm in bed after 10 min wake, manual `auto | manual_on | off | pause (10 min)`.
    - `tests/test_safety_engine.py` (3 tests) and `tests/test_sleep_gate.py` (4 tests), exactly as `PLAN.md` §11.1 lists.
  - Acceptance:
    - [x] `cd backend && ../.venv/Scripts/python -m pytest -q` → **7 passed**.
    - [x] `grep -nE "import (fastapi|sqlite3)|open\(" backend/app/watch_side/geometry.py backend/app/watch_side/safety_engine.py backend/app/watch_side/sleep_gate.py` finds nothing.
    - [x] `bash scripts/verify.sh backend` passes.

- [x] **B3 — Dataset → per-epoch summaries**
  - Depends on: B1
  - Refs: `PLAN.md` §2.1, §6.1
  - Precondition: the raw dataset root above exists. **If not, mark `[!]` with `Blocked: run "bash scripts/get-data.sh"` and stop.** Never download it yourself.
  - File formats (checked 2026-11-28): `heart_rate/<id>_heartrate.txt` = `seconds,bpm` (comma) · `motion/<id>_acceleration.txt` = `seconds x y z`
    (space, ~1.3M lines; read with pandas, never print it) · `labels/<id>_labeled_sleep.txt` = `seconds stage` (space, 30-s steps from 0) ·
    `steps/<id>_steps.txt` = `seconds,count` (comma). Times are seconds relative to the sleep-study start; the sensor files also contain
    **negative times** (days before the study), so trim to the label range.
  - Build: `pipeline/p1_epochs.py`. Per subject: 30-s epochs aligned to label times; per epoch `hrMean, hrStd, motionStd, motionMeanAbsDiff, steps`
    (steps 0 if missing); HR gaps interpolated; **map label 4 → 3** (older-style deep stage, 356 epochs) and **drop −1** (unscored, 438 epochs).
    Write `backend/data/epochs/<subject>.csv` and one plot `backend/pipeline/out/night_<subject>.png` (HR, motion, stage).
  - Acceptance:
    - [x] One CSV per usable subject (expect 31; log the count and any skipped subject with the reason).
    - [x] Script asserts: no NaN in feature columns; stage ⊆ {0,1,2,3,5} after the mapping; ≥ 3 h of epochs per kept subject (lowered from 4 h on 2026-11-28, see progress log).
    - [x] The plot exists. Describe in `progress-backend.txt` what it shows (does deep sleep cluster early in the night?).
    - [x] `bash scripts/verify.sh backend` passes.

- [x] **B4 — Features, training, evaluation, export**
  - Depends on: B2, B3
  - Refs: `PLAN.md` §6.1, §11.2
  - Build:
    - `watch_side/sleepcore/features.py`: `build_features(epochs_df)`. **Trailing windows only** (never `center=True`): current epoch, trailing 5- and 10-min
      mean/std of motion and HR, HR z-score against the night so far (expanding), minutes since start. Used by training **and** live.
    - `pipeline/p2_train_eval.py`: classes `wake/light/deep` (0 → wake; 1, 2, 5 → light; 3 → deep); `HistGradientBoostingClassifier(class_weight="balanced")`;
      GroupKFold(5) by subject with an **assert that no subject is in both train and test**; write `backend/data/metrics.json` exactly in the
      protocol §4 shape with `source: "model"`.
    - `pipeline/p3_export.py`: pick 2–3 held-out demo subjects (prefer an early deep block + a later wake period); retrain on the rest →
      `backend/data/model.joblib`; export each demo night → `backend/data/nights/<subject>.json` (`subjectId, epochSec: 30, startClock: "23:00",
      epochs[{i, hrMean, hrStd, motionStd, motionMeanAbsDiff, steps, trueStage}]`); find a deep-sleep get-up moment and an awake get-up moment with the
      model + `sleep_gate` → `backend/data/demo_moments.json` `{subjectId, deepEpoch, awakeEpoch}`; **assert** the gate gives `suspected_episode` at
      `deepEpoch` and `awake_trip` at `awakeEpoch`, and that demo subjects weren't in training.
  - Acceptance:
    - [x] Both scripts run without errors; all asserts pass.
    - [x] `metrics.json`, `model.joblib`, ≥ 2 `nights/*.json`, `demo_moments.json` exist.
    - [x] Metrics written to `progress-backend.txt` **as measured** (no tuning on demo subjects).
    - [x] `grep -rn "center=True" backend/` finds nothing.
    - [x] `bash scripts/verify.sh backend` passes.

- [x] **B5 — Virtual watch, beacon radio, positioning**
  - Depends on: B2
  - Refs: `PLAN.md` §6.3; layouts come from `contracts/layouts.json`
  - Build:
    - `config/layouts.py`: loads and validates `contracts/layouts.json` (no hard-coded copy).
    - `device_sim/beacon_radio.py`: `rssi = -59 - 22*log10(max(d, 0.1)) + noise`; noise off (default) or realistic (3 dB fast noise + 4 dB slow per-beacon drift, changed 2026-11-28 because 3 dB alone averaged out to an unrealistic 0.25 m error); seeded RNG.
    - `watch_side/positioning.py`: ~1 s moving average per beacon; grid search at 0.1 m for the least-squares best point.
    - `device_sim/virtual_watch.py`: loads a night JSON; `next_epoch()`, `seek(epoch)`; holds the true position; `walk_to(path, speed_mps=0.5)` advances per tick.
  - Acceptance:
    - [x] Inline check (no new test file): noise off → estimate within 0.1 m of the truth at 3 points per layout. Log the command and the result.
    - [x] Noise on (realistic mode): log the average error over 50 random points (no assert).
    - [x] `bash scripts/verify.sh backend` passes.

- [x] **B6 — Live backend: sim loop, model, alerts, history, full API, scenarios, smoke test + real fixtures**
  - Depends on: B4, B5
  - Refs: `PLAN.md` §6.1 (fallback), §6.5, §6.6; `contracts/protocol.md` (all of it)
  - Build:
    - `watch_side/sleep_model.py`: loads `model.joblib`; `predict(epochs_so_far)` via `build_features`; **oracle fallback** if the model file is missing (`source: "oracle"`).
    - `sim_loop.py`: asyncio; position tick 10 Hz; sleep tick per epoch at 60× (0.5 s) **while in bed**, replay speed **1× while out of bed**; replay clock from
      `startClock`; wiring watch → radio → positioning → gate → engine → messages; full `state` on connect and at 10 Hz.
    - **Every** message, field and REST endpoint in `contracts/protocol.md`, with a useful `summary` on each message (look at the fixtures for the style).
    - `cloud_side/notifier.py` (`caregiver.alert`), `cloud_side/history.py` (SQLite `runs` + `events` in `backend/data/history.sqlite`).
    - `scenarios.py`: `deep_to_stairs`, `awake_trip`, `redirect_works` (seek via `demo_moments.json`, walk the same paths as the fixtures at 0.5 m/s;
      `redirect_works` turns back inside the guide band; with the flat layout, walk to the Balcony Door).
    - `tests/smoke_ws.py` (a plain script, not pytest): `TestClient`; runs `deep_to_stairs` and `awake_trip` (may raise the replay speed so the run
      takes < 60 s). With `--record`, it **overwrites `contracts/fixtures/*.json` and `contracts/fixtures/api/*.json` with real recordings** in the protocol §5 format.
  - Acceptance:
    - [x] `smoke_ws.py` exits 0 and checks: deep_to_stairs → `SPEAK` before `VIBRATE`/`SHOW_PROMPT` before `caregiver.alert`, log order
      `left_bed, suspected_episode, guide_voice, wake_prompt, breach, caregiver_alerted`; awake_trip → `awake_trip`, **no** `SPEAK`, **no** `caregiver.alert`;
      `/api/history` returns the run's events; every message has all envelope fields and a `type` listed in the protocol.
    - [x] With `model.joblib` renamed, the backend still runs and `latestPrediction.source == "oracle"` (rename it back).
    - [x] `smoke_ws.py --record` was run; `git diff --stat contracts/fixtures` is logged; any field that differs from `protocol.md` is fixed in the code
      (or, if the protocol was wrong, logged as `CONTRACT CHANGE:` following protocol §6).
    - [x] Still 7 passed in pytest; `bash scripts/verify.sh backend` passes.

- [x] **B7 — Switch between the recorded demo nights** (should-have from `PLAN.md` §9, added 2026-11-28)
  - Depends on: B6
  - Refs: `contracts/protocol.md` §2 `hello`, §3 `control.night`, §4 `/api/nights`
  - Build: `control.night {subjectId}` starts a new run on that night (new history run, `hello` + `state` to every client, replay paused at the
    first epoch, Sleep Mode auto, layout and noise kept); unknown id → `ack ok: false`. `/api/nights` gets `current`; `isDemo` = has moments.
    `POST /api/reset` keeps the current night and layout. Scenarios use the moments of the current night. Night picker in the `/dev` console.
  - Acceptance:
    - [x] `smoke_ws.py` switches to a second night, checks `hello.nightId`, `state.replay.nightId` and epoch, runs `deep_to_stairs` there
      with the full event chain, and checks an unknown id gets `ok: false`.
    - [x] Contract change logged as `CONTRACT CHANGE:`; fixtures re-recorded; request added for the frontend.
    - [x] `bash scripts/verify.sh backend` passes.

- [x] **B8 — Replay pause freezes the whole simulation** (issue #5 C4, added 2026-11-28)
  - Depends on: B6
  - Refs: issue #5 C4; `contracts/protocol.md` §3 `control.replay`
  - Build: while the replay is paused, nothing advances: no walking, no scenario progress, no walk-clock timers (left-bed debounce,
    voice repeats), no new epochs, no new interventions. `state` keeps flowing. `control.move` while paused moves the person and updates
    the estimated position, nearest zone and distance shown in `state`, but the level and gate only update after `play`. Starting a
    scenario starts playing. Sleep Mode pause (`control.mode pause`) is unchanged: the night runs, interventions are suppressed.
  - Acceptance:
    - [x] `smoke_ws.py`: pause in the middle of the `deep_to_stairs` walk → the true position, level, clock and log stay unchanged for
      ≥ 2 s of ticks; a drag while paused updates `truePos`/`distance` with no new log events; after `play` the scenario finishes with
      the full chain.
    - [x] `bash scripts/verify.sh backend` passes; protocol §3 updated (`CONTRACT CHANGE:` behaviour, no new fields).

- [x] **B9 — Jump to a checked moment, then walk by hand** (asked by the backend dev, 2026-11-28)
  - Depends on: B6
  - Refs: `contracts/protocol.md` §3 `control.jump`, §4 `/api/nights` `moments`
  - Build: `control.jump {moment: deep|awake}` → seek so the moment's epoch was just sent, person back in bed, replay playing at 1×;
    `/api/nights` lists each night's `moments`; scenarios restore 60×; `/dev` console gets the two buttons, arrow keys and click-to-move.
  - Acceptance:
    - [x] Synchronous smoke check: jump deep + walk by `control.move` each tick → full chain; jump awake + same walk → `awake_trip`, no SPEAK,
      no alert; speed 1× after jump, 60× after a scenario; unknown moment rejected. WebSocket: `/api/nights` moments + `control.jump` ack.
    - [x] Live in `/dev`: jump to deep sleep, walk with arrow keys → suspected episode, wake prompt, breach.
    - [x] `bash scripts/verify.sh backend` passes; protocol updated; request R4 for the frontend.

---

## Backend done when
B1–B6 are `- [x]`, `bash scripts/verify.sh backend` passes, and the recorded fixtures are pushed so the front end can switch to the real backend (sync point **S2**).
