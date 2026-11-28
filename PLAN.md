# Sleepwalking Safety & Guidance System — Build Plan (4-hour prototype)

> A full-stack prototype. A **virtual smartwatch** streams a **real recorded night** (Apple Watch heart rate + motion
> from a public lab-scored dataset) and **simulated Bluetooth beacon signals** to a **Python backend**. The backend
> decides live whether the person is asleep, works out where they are in the home, and, if a sleeping person gets up
> and heads for danger, guides them back to bed, wakes them safely, or alerts a caregiver.
> A **React front end** shows the home, the watch, the caregiver's phone, and every message passing between them.
> **Prototype only. Not a medical device.**

---

## 0. The idea in one paragraph

A wrist sensor **cannot** tell a sleepwalker from an awake person once they are walking, because motion looks like
"awake" either way. It *can* tell whether the person was **asleep, especially in deep (N3) sleep, right before they
got up**, and sleepwalking starts from deep sleep. So:

1. Every 30 s the watch sends heart rate + motion; the backend's model predicts **wake / light / deep** live.
2. After steady sleep, **Sleep Mode arms itself**. No button.
3. When the person leaves the bed, the backend checks the minutes before:
   **asleep → suspected sleepwalking → 3-step guidance**; **already awake → normal trip → stay quiet.**
4. During an episode, position comes from **beacon signal strengths**, and distance to danger drives
   **Guide → Wake → Caregiver**.

The dataset answers one question: **is this person asleep?** Everything else is software engineering.

---

## 1. What "done" looks like at hour 4

A judge watches us:

1. Start the night. The **virtual watch** begins streaming a real held-out night (60× speed). The **message feed** shows
   `watch → server: HR 58, motion 0.01` and `server: stage = light (p=0.72)`. A **timeline** fills in live with
   *predicted* vs *lab-scored* stages. A **model card** shows held-out accuracy.
2. The model detects sleep: **"Sleep Mode auto-armed at 23:18"**.
3. Click **"Deep sleep → stairs"**. The replay jumps to a deep-sleep moment and the person walks toward the stairs.
   The map shows the **true position** and the **position estimated from beacon signals**, plus each beacon's signal strength.
   - **Guide distance:** `server → watch: SPEAK "Stop. Turn around. Walk back to bed."` The watch mock speaks, and amber path light appears.
   - **Wake distance:** `server → watch: VIBRATE + SHOW "Are you awake?"`
   - **Inside the zone:** `server → caregiver: ALERT "Alex is at the Stairs, 00:41"`. The caregiver phone mock rings.
4. Click **"Awake trip"**: same walk at a moment the model says the person was awake → **nothing fires**.
   *"Same walk, different brain state, decided by data rather than a button."*
5. Drag the person by hand once to show it's live. Switch to **Flat without Stairs**: same behavior.
6. Open the **Morning Log**, served from the backend's database.

Everything above is **must-have**.

---

## 2. Data (only for "is the person asleep?")

### 2.1 Primary: Sleep-Accel (Walch et al., 2019), PhysioNet
- https://physionet.org/content/sleep-accel/1.0.0/ · **Open Access**, ODC-By 1.0 (credit it on the slide + README)
- **31 subjects**, Apple Watch: acceleration (g), heart rate (bpm, PPG), steps
- Labels: PSG-scored stage per epoch: `0 wake, 1 N1, 2 N2, 3 N3, 5 REM`
- **550 MB zip** (2.2 GB unzipped). **Start the download at minute 0.**
- File layout (from memory, **check after download**): `motion/<id>_acceleration.txt`, `heart_rate/<id>_heartrate.txt`,
  `labels/<id>_labeled_sleep.txt`. Trim to the labeled window (sensor files also contain negative times from before the study); map label `4` → `3` (older-style deep stage) and drop `-1` (unscored).

### 2.2 Roadmap: DREAMT, PhysioNet
100 sleep-lab patients, Empatica E4 wristband + PSG stages every 30 s. **Restricted** (account + signed data use
agreement). **Apply today**, but don't count on it for the hackathon.

### 2.3 Not used, and why
CAP Sleep (EEG lab recordings, which a watch can't measure; no sleepwalking group; 40 GB) · Sleep-EDF (EEG) · MESA/NSRR (access takes weeks).

### 2.4 Honest limitations
- No public dataset has sleepwalking recorded on a wearable. We detect the **precondition** (asleep / deep sleep before getting up).
- Wrist data separates sleep from wake reasonably well; **deep-sleep detection is the weak spot**. We report our real held-out numbers.

---

## 3. Architecture

```
┌──────────────────────────┐  sensor epoch (every 30 s)   ┌───────────────────────────────────────────┐
│ VIRTUAL WATCH             │  {hrMean, hrStd, motion…}    │ BACKEND (Python · FastAPI)                  │
│ (backend/app/device_sim)  │ ───────────────────────────▶ │                                             │
│ • replays a real night    │  beacon scan (10 Hz)         │  WATCH-SIDE (would run on the watch)        │
│ • knows the TRUE position │  {beaconId: rssi, …}         │   sleep_model → sleep_gate                  │
│ • simulates beacon RSSI   │ ───────────────────────────▶ │   positioning (RSSI → estimated x,y)        │
│   (path loss + noise)     │                              │   safety_engine (distance → level→effects)  │
│                           │ ◀─────────────────────────── │                                             │
│ executes: SPEAK, VIBRATE, │  watch commands              │  CLOUD-SIDE (would run on a server)         │
│ SHOW_PROMPT, PATH_LIGHT   │                              │   notifier (caregiver alert)                │
└──────────────────────────┘                               │   history (SQLite) · profile · REST API     │
                                                           └───────────────┬─────────────────────────────┘
                                                                           │ WebSocket /ws  (state + every message)
                                                                           ▼  ▲ controls (drag, demo buttons, mode)
                                                           ┌───────────────────────────────────────────┐
                                                           │ FRONT END (React) — the "window" into it    │
                                                           │ 2D home map · watch mock · caregiver phone  │
                                                           │ live message feed · sleep timeline · log    │
                                                           └───────────────────────────────────────────┘
```

### Why it's split into "watch-side" and "cloud-side"
In a real product, **the safety decisions must run on the watch itself**. If the Wi-Fi drops at 2 AM, the voice still
has to play. The server only handles caregiver alerts, history and settings. In the prototype everything runs in one
backend so we can *show* it, but the code is split the way production would be. Pitch line:
*"Watch-side modules run on the watch in production; cloud-side modules run on a server."*

### No accounts
One built-in profile (`backend/app/config/profile.json`): user name, caregiver name + contact, chosen layout.
Login is standard work we skip on purpose.

---

## 4. Tech stack

| Part | Choice | Why |
|---|---|---|
| Backend | **Python 3.11 + FastAPI + uvicorn** | Same language as the model; WebSockets built in |
| Models/validation | **pydantic** | Shared message schemas; clear errors |
| ML | **pandas, numpy, scikit-learn** (`HistGradientBoostingClassifier`), **joblib** | Small, trains in seconds, no GPU |
| Storage | **SQLite** (stdlib `sqlite3`) | Real database, zero setup |
| Backend tests | **pytest** | Only for the decision logic (§11) |
| Front end | **Vite + React + TypeScript + Tailwind + Zustand** | Fast setup |
| Map | **SVG, `viewBox` in meters** (e.g. `0 0 12 8`) | Screen coordinates are meters |
| Timeline | Hand-drawn SVG step chart | No chart library |
| Voice on the watch mock | Browser Web Speech API | Built in |
| Optional 3D | **react-three-fiber** (Three.js) | Only after the MVP (§13) |

Ports: backend `:8000`, front end `:5173` (Vite proxies `/api` and `/ws` to `:8000`).

---

## 5. Folder layout

```
sleepwalk-safety/
  PLAN.md
  backend/
    requirements.txt
    app/
      main.py                  # FastAPI: REST + /ws, starts the sim loop
      schemas.py               # pydantic models + message envelope (§7)
      sim_loop.py              # the tick loop that wires everything together (§6.5)
      scenarios.py             # scripted demo walks + seek times
      config/
        profile.json           # single built-in user + caregiver
        layouts.py             # House with Stairs, Flat without Stairs (+ beacons)
      device_sim/
        virtual_watch.py       # replays a night; true position; executes watch commands
        beacon_radio.py        # RSSI from distance: path loss + noise
      watch_side/
        sleepcore/features.py  # SHARED feature code (training AND live), trailing windows only
        sleep_model.py         # loads model.joblib; live prediction; "oracle" fallback
        sleep_gate.py          # arm / disarm / get-up decision
        positioning.py         # RSSI → estimated (x, y)
        geometry.py            # distance to zone edge
        safety_engine.py       # levels, hysteresis, effects
      cloud_side/
        notifier.py            # caregiver alert (→ front end; optional real push)
        history.py             # SQLite event log
    pipeline/                  # offline training (imports app.watch_side.sleepcore.features)
      raw/                     # Sleep-Accel unzipped (gitignored)
      p1_epochs.py             # raw files → per-epoch sensor summaries per subject
      p2_train_eval.py         # features, GroupKFold by subject, metrics.json
      p3_export.py             # final model + held-out demo nights
    data/
      nights/<id>.json         # held-out nights: per-epoch summaries + lab stage
      model.joblib
      metrics.json
      history.sqlite
    tests/                     # pytest: 2 files (§11.1)
  frontend/
    src/
      ws/client.ts             # WebSocket connection + typed messages
      store/useStore.ts        # latest state from the backend
      components/
        TopBar.tsx             # mode, layout, replay controls, clock
        SleepTimeline.tsx      # predicted vs lab stages, filling in live
        ModelCard.tsx
        HomeMap.tsx            # zones, beacons + signal bars, true vs estimated dot, rings, path light
        WatchMock.tsx          # speaks, shakes, shows prompt, "I'm awake"
        CaregiverPhone.tsx
        MessageFeed.tsx        # every watch ⇄ server ⇄ caregiver message
        SystemStrip.tsx        # Watch ⇄ Server ⇄ Caregiver diagram that lights up per message
        MorningLog.tsx
        DemoButtons.tsx
```

---

## 6. Backend design

### 6.1 Sleep model (watch-side)
**Per-epoch summaries** (made once in `p1_epochs.py`, streamed by the virtual watch): `hrMean, hrStd, motionStd,
motionMeanAbsDiff, steps`. This is realistic, since real watches summarize on the device.

**Features** (`sleepcore/features.py`, **the same function in training and live**):
- Motion and HR summaries of the current epoch
- **Trailing** rolling mean/std over the last 5 and 10 min. **Trailing only**: live, the watch can't see the future. Centered windows would make the accuracy look better than it can be live.
- HR as a z-score against this person's own night so far
- Minutes since the recording started

**Classes:** `wake` (0) / `light` (N1, N2, REM) / `deep` (N3).
**Evaluation:** GroupKFold (5) **by subject**. Report Cohen's kappa, per-class recall, confusion matrix, and sleep-vs-wake accuracy → `metrics.json`.
**Export:** retrain on all subjects except 2–3 held-out demo subjects → `model.joblib`; export their nights.
**Demo night:** pick one with an early clear N3 block **and** a later wake period; record both seek times in `scenarios.py`.
**Fallback (decide at 2:00):** if the model isn't ready, `sleep_model.py` runs in `oracle` mode (returns the lab stage)
and the UI says **"Lab-scored stage (model pending)"**. Never present it as a prediction.

### 6.2 Sleep gate (watch-side)
| Rule | Default |
|---|---|
| **Auto-arm** when ≥ 80% of the last 10 min is predicted asleep (light + deep) | 10 min, 80% |
| **Left bed** = estimated position outside the bed zone for ≥ 2 s (stops beacon noise from faking it) | 2 s |
| On leaving the bed, look at the **last 5 min**: mostly asleep **or** any epoch with `pDeep ≥ 0.5`, and no 2+ consecutive wake epochs just before → **`suspected_episode`** | |
| ≥ 2 min predicted wake just before getting up → **`awake_trip`** (log only) | 2 min |
| **Freeze while out of bed:** ignore sleep predictions until the person is back in a Green Zone (walking always looks awake) | |
| **Auto-disarm** only **in bed** after ≥ 10 min predicted wake | 10 min |
| Manual ON / OFF / PAUSE (10 min) always override AUTO | |

### 6.3 Positioning from beacon signals (watch-side), with the radio simulated in `device_sim`
- One beacon per zone (stuck on the wall at the zone), plus 1–2 extra in hallways so there are ≥ 3 in range.
- **Simulated radio** (`beacon_radio.py`): `rssi = txPower − 10·n·log10(d) + noise`, with `txPower = −59 dBm` (at 1 m), `n = 2.2`, `noise ~ N(0, σ)`.
  σ = **0 with noise off (the default)**, **3 dB in "realistic" mode** (toggle in the UI).
- **Estimate** (`positioning.py`): smooth each beacon's RSSI (moving average over ~1 s), then **grid search** over the floor plan
  at 0.1 m steps for the point whose expected RSSIs best match the measured ones (least squares). It's simple, robust and fast (~10k points).
- Map shows **true dot** (grey) and **estimated dot** (solid). Their gap demonstrates the real 1–3 m accuracy limit.
- **The safety engine uses the estimated position**, as a real system would.

### 6.4 Safety engine (watch-side)
Distance = point to the **nearest edge** of each Danger Zone (0 = inside); use the nearest zone.

| Level | Condition | Effects on entering |
|---|---|---|
| `safe` | farther than `guideAt` | PATH_LIGHT off, STOP_SPEECH |
| `guide` | ≤ `guideAt` | PATH_LIGHT on, SPEAK redirect line (repeat ≤ every 6 s) |
| `wake` | ≤ `wakeAt` | + VIBRATE (gentle, rising) + SHOW_PROMPT "Are you awake?" |
| `breach` | inside | + caregiver ALERT (**once per episode**) |

| Zone type | guideAt | wakeAt |
|---|---|---|
| stairs | 3.0 m | 2.0 m (needs flat ground to wake up on) |
| exit / balcony / kitchen | 2.0 m | 1.0 m |

Rules: effects only on level changes · **hysteresis 0.3 m** going back down · runs only when armed **and** `suspected_episode` ·
disarm/pause clears everything · back in any Green Zone ends the episode (records how: voice / prompt / caregiver) ·
"I'm awake" → PAUSED 10 min.

### 6.5 Sim loop (`sim_loop.py`)
- **Position tick, 10 Hz:** virtual watch moves the true position (drag or scenario) → beacon RSSI → positioning → gate (left-bed check) → safety engine → effects.
- **Sleep tick, every replay epoch** (30 s of replay time = 0.5 s real time at 60×): virtual watch sends the next epoch → features → model → gate.
- **Effects** become messages: watch commands go to the virtual watch (shown in the front end's watch mock); caregiver alerts go to the notifier; everything goes to history + the WebSocket.
- **Replay speed:** 60× while the person is in bed; **1× while they're out of bed**, so walking and the clock match.
- **Replay clock = system clock** for logs and alerts. Display time starts at 23:00 (illustrative; the dataset uses relative time).
- **Same result every run:** noise off by default + a fixed random seed, so the demo buttons always play out identically.

### 6.6 API
| Endpoint | Purpose |
|---|---|
| `GET /api/health` | liveness |
| `GET /api/profile` · `GET /api/layouts` · `GET /api/nights` · `GET /api/metrics` | static info for the UI |
| `GET /api/history?run=<id>` | Morning Log from SQLite |
| `POST /api/reset` | new run (clears live state, keeps history) |
| `WS /ws` | live state + messages out; controls in (§7) |

---

## 7. Message protocol (WebSocket)

> **The canonical, more detailed version is `contracts/protocol.md`.** If they differ, `contracts/protocol.md` wins.

Envelope for **every** message (the front end's message feed prints these):
```json
{ "type": "watch.epoch", "from": "watch", "to": "server", "clock": "00:41:30", "seq": 1842, "payload": { } }
```

**Server → front end**
| type | payload |
|---|---|
| `state` (10 Hz) | `truePos, estPos, rssi{beaconId: dBm}, level, nearestZone, distance, gate{armed, decision}, mode, clock, latestPrediction` |
| `watch.epoch` | the sensor summary the watch sent (shown in the feed) |
| `server.prediction` | `{stage, pWake, pLight, pDeep, trueStage}` |
| `watch.command` | `SPEAK{text}` · `STOP_SPEECH` · `VIBRATE{pattern}` · `SHOW_PROMPT{open}` · `PATH_LIGHT{on}` |
| `caregiver.alert` | `{userName, zoneName, clock}` |
| `log.event` | `{type, clock, zoneName?, stageBefore?, endedBy?}` |

**Front end → server**
| type | payload |
|---|---|
| `control.move` | `{x, y}` (drag the person, in meters) |
| `control.scenario` | `{name: "deep_to_stairs" \| "awake_trip" \| "redirect_works"}` |
| `control.mode` | `{mode: "auto" \| "manual_on" \| "off" \| "pause"}` |
| `control.replay` | `{action: "play" \| "pause" \| "seek", at?, speed?}` |
| `control.layout` | `{id: "house" \| "flat"}` |
| `control.noise` | `{realistic: boolean}` |
| `watch.ack_awake` | `{}` ("I'm awake" pressed on the watch mock) |

Log event types: `auto_armed, auto_disarmed, manual_on, sleep_off, paused, resumed, left_bed, suspected_episode,
awake_trip, guide_voice, wake_prompt, awake_confirmed, breach, caregiver_alerted, returned_to_bed`.

---

## 8. Front end

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│ Sleep Mode [AUTO ● armed] [Manual] [Off] [Pause]   Layout [House ▾]   ▶ ❚❚ 60×   00:41:30  │
│ SLEEP TIMELINE  predicted ▁▃▅▅▃▁…  lab ▁▃▅▃▃▁…   ▲now         MODEL  κ 0.xx · sleep/wake xx%│
├───────────────────────────────────────────────────┬───────────────────────────────────────┤
│                                                   │  Watch ⇄ Server ⇄ Caregiver (lights up)│
│            HOME MAP (2D SVG, meters)              │───────────────────────────────────────│
│  zones · threshold rings · beacons + signal bars  │  ⌚ WATCH MOCK      📱 CAREGIVER PHONE  │
│  grey = true position · solid = estimated         │  "Are you awake?"  "Alex at Stairs"    │
│  amber path light · voice caption banner          │───────────────────────────────────────│
│                                                   │  MESSAGE FEED (scrolling)              │
│ Demo: [▶ Deep sleep → stairs] [▶ Awake trip]      │  watch→server  epoch HR 58 …          │
│       [▶ Redirect works]   Noise: [off|realistic] │  server→watch  SPEAK "Stop…"           │
├───────────────────────────────────────────────────┴───────────────────────────────────────┤
│ MORNING LOG (from backend DB)  23:18 auto-armed · 00:39 left bed (deep) · 00:40 voice · …  │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```
- The front end holds **no safety logic**. It displays backend state and sends controls.
- Voice: when `watch.command SPEAK` arrives, `WatchMock` calls `speechSynthesis` and shows the caption.
- Big type for distance, level, captions (projector).

### Floor-plan presets (with beacons)
**House with Stairs** (12 × 8 m): Bed + Bathroom (Green); Stairs, Front Door, Kitchen stove (Danger); + 2 hallway beacons.
**Flat without Stairs** (10 × 7 m): Bed + Bathroom (Green); Front Door, Balcony Door, Kitchen (Danger); + 1 hallway beacon.

---

## 9. Scope

### Must-have (MVP)
Data pipeline + live model (or honest oracle fallback) · sleep gate · beacon simulation + positioning · safety engine ·
sim loop + WebSocket · SQLite history · front end: map, watch mock, caregiver phone, message feed, timeline, model card,
mode controls, Morning Log · 3 demo scenarios · 2 layouts.

### Should-have
Noise toggle (off / realistic) · System strip that lights up per message · second demo night · real caregiver push
notification to a phone (e.g. via a push service; ~30 min; uses the built-in caregiver contact).

### Could-have
3D view (§13) · zone editor · Gentle Bedtime Nudge (suggest a time 15 min before the person's first predicted deep-sleep block) ·
familiar recorded voice · isometric tilt on the map (~10 min).

### Out of scope (pitch only)
Real watch app, real beacons, accounts/login, hosted deployment, clinical validation.

### If running late, cut in this order
1. Could-haves → 2. second night, System strip, real push → 3. positioning: use the true position directly and label it
"ideal positioning" → 4. history in memory instead of SQLite.
**Never cut:** live model (or the labeled fallback), sleep gate, safety engine, watch mock, caregiver alert, message feed, the two main scenarios, the 7 unit tests.

---

## 10. Four-hour schedule

Three tracks. **2 people:** one takes C, then helps B; the other takes A + B with the coding agent.
**Solo:** too much for 4 h as written. Apply cuts 1–3 from §9 up front.

| Time | Track A: backend | Track B: front end | Track C: data & tests | Checkpoint |
|---|---|---|---|---|
| 0:00–0:20 | FastAPI scaffold, `/api/health`, `/ws` echo, `schemas.py` envelope | Vite/React/TS/Tailwind scaffold, WS client, proxy | **Start download**; venv; requirements | Front end ⇄ backend message round trip |
| 0:20–1:15 | `geometry.py`, `safety_engine.py`, `sleep_gate.py` + the 7 tests (§11.1) | `HomeMap` (zones, rings, beacons, drag → `control.move`); panel skeleton | `p1_epochs.py`; plot one night to check alignment | Dot drags; engine tests pass |
| 1:15–2:00 | `virtual_watch.py`, `beacon_radio.py`, `positioning.py`, `sim_loop.py` broadcasting `state` | `WatchMock` (voice, shake, prompt), `CaregiverPhone`, `MessageFeed` | `features.py` (trailing), `p2_train_eval.py`, `p3_export.py` | First metrics; live state on screen |
| 2:00–2:45 | Plug in model (or oracle), `notifier.py`, `history.py`, REST endpoints | `SleepTimeline`, `ModelCard`, `TopBar` controls, `MorningLog` | Pick demo night + seek times; help integrate | **Full flow on real data ✅ MVP** |
| 2:45–3:20 | `scenarios.py` | `DemoButtons`, true vs estimated dot, noise toggle | Pipeline asserts (§11.2); help Track B | |
| 3:20–3:40 | Bug fixes | Polish, big type | `pytest` + manual check (§11.3); record backup video | **Freeze 3:40, all green** |
| 3:40–4:00 | Rehearse twice on the demo laptop | | | |

---

## 11. Testing: minimal, only where it's needed

**Rule:** only test where a bug would be **invisible on screen** but would break the demo or make our claims false.
That's two places: **the decision logic** and **the data handling**. Everything visual gets checked by clicking through it.

### 11.1 Unit tests (pytest, 7 tests, 2 files)
`test_safety_engine.py`
- [ ] Right level at each threshold (one stairs zone, one other zone)
- [ ] Caregiver alert fires **once** per episode, not on every tick
- [ ] Inactive (not armed, or awake trip) → no effects at all

`test_sleep_gate.py`
- [ ] Steady sleep → auto-armed
- [ ] Gets up from deep sleep → `suspected_episode`
- [ ] Gets up after ≥ 2 min awake → `awake_trip`
- [ ] Wake predictions while out of bed don't disarm it

### 11.2 Data checks: plain `assert`s inside the pipeline scripts (no test files)
- `p2_train_eval.py`: no subject in both train and test in any fold.
- `p3_export.py`: demo subjects weren't in the final training set; the demo seek times still give
  `suspected_episode` and `awake_trip` (otherwise it prints which one failed and you pick new times).
- Features: rolling windows are trailing only. In pandas that's the default; **never pass `center=True`**.

### 11.3 Manual check before the freeze (~5 min, replaces automated end-to-end tests)
With noise off and a fixed random seed, the demo buttons give the same result every time, so clicking them *is* the end-to-end test:
- [ ] **Deep sleep → stairs:** voice, watch prompt, caregiver alert; log in the right order
- [ ] **Awake trip:** nothing fires
- [ ] **Redirect works:** back to bed, no caregiver alert
- [ ] Drag by hand once; switch to the flat layout
- [ ] Reload the page: the Morning Log is still there
- [ ] On the demo laptop: voice volume, readable on the projector, works with Wi-Fi off

Claude can run this checklist in the built-in browser and screenshot each step.

### 11.4 Not tested, on purpose
Geometry, positioning, front-end components, the WebSocket protocol, and no Playwright. Problems in any of these show
up on screen as soon as you click through.

### 11.5 Commands
```powershell
python -m venv .venv
```
```powershell
.venv\Scripts\Activate.ps1
```
```powershell
pip install -r backend/requirements.txt
```
```powershell
cd backend; python -m pipeline.p2_train_eval; python -m pipeline.p3_export
```
```powershell
cd backend; pytest
```
```powershell
.\start.ps1
```
(`start.ps1` starts the backend on `:8000` and the front end on `:5173`.)

### 11.6 What we can't test today (say it openly)
Real watch hardware · real beacons (the radio is simulated) · a real sleepwalking episode (no dataset has one) ·
real vibration/notifications (on-screen mock-ups).

---

## 12. Prototype vs. real product (pitch slide)

| In the prototype | In the real product |
|---|---|
| Virtual watch replays a dataset night | Watch app (watchOS / Wear OS) reading live heart rate + motion |
| Watch-side modules run in the backend | Same logic runs **on the watch / phone**, working offline |
| Simulated beacon radio | $5 stick-on BLE beacons, scanned by the watch or phone |
| Watch mock speaks / vibrates | Watch speaker + haptics. Bands without a speaker use the phone or a smart speaker |
| Caregiver phone mock | Push notification / SMS / call (Apple Watch already calls for help after detecting a fall) |
| Built-in profile, no login | Accounts, multiple caregivers, consent settings |
| Model trained on 31 healthy-ish adults | Larger data (DREAMT), then a clinical study with real sleepwalkers |

Device note: someone sleepwalking won't read a screen. **Voice and vibration guide them**; the watch screen
("Are you awake?", arrow back to bed) is for the moment they've woken up.

---

## 13. Optional 3D view (only after the MVP is green)
`react-three-fiber` view built from the **same layout data**: floor plane, walls as boxes, zones as colored floor
tiles, the person as a capsule, amber light along the path. The 2D map stays the control surface (dragging happens there);
the 3D view only displays. Budget: ≥ 1 hour. Skip if it's not 3:00 with everything green.

---

## 14. Demo script (≈2.5 min)
1. **Problem (15 s):** sleepwalkers fall down stairs or leave the house; loud alarms at the top of the stairs are dangerous.
2. **Approach (15 s):** guide first, wake gently second, alert a person last.
3. **System (20 s):** point at the System strip: watch ⇄ server ⇄ caregiver; "watch-side logic runs on the watch in production".
4. **Real data (30 s):** "A real Apple Watch night with lab-scored sleep stages. Our model reads it live every 30 seconds. On people it never trained on: κ = __, sleep-vs-wake __%. Sleep Mode armed itself at 23:18."
5. **Live demo (60 s):** deep sleep → stairs (voice → watch → caregiver) · awake trip (silence) · drag by hand · show true vs estimated position with noise on.
6. **Roadmap (20 s):** watch app, real beacons, DREAMT, clinical study, Gentle Bedtime Nudge.

---

## 15. Risks
| Risk | Mitigation |
|---|---|
| Slow download / unfamiliar file format | Start at minute 0; first 15 min of Track C only inspect and plot one night |
| Model weak at deep sleep | Expected; show honest numbers; the gate also uses "mostly asleep" |
| Data leakage making accuracy look too good | GroupKFold by subject + trailing-only features + asserts in the scripts (§11.2) |
| Model not ready | Oracle fallback, clearly labeled |
| Beacon noise causing false triggers | Smoothing + left-bed debounce + hysteresis; noise off by default |
| WebSocket drops | Auto-reconnect in `ws/client.ts`; backend sends a full `state` on connect |
| Two servers to start during the demo | One `start.ps1` that launches both; rehearse with it |
| Speech blocked before interaction | First click (Start night) warms up `speechSynthesis` |
| Flaky manual dragging | Scripted demo buttons |

---

## 16. Judge questions
- **"Is this real data?"** Real Apple Watch heart rate + motion with lab (PSG) sleep stages (Sleep-Accel, PhysioNet). Position and beacons are simulated.
- **"How accurate?"** Quote `metrics.json`. Deep-sleep detection from the wrist is the weak spot.
- **"No sleepwalkers in the data?"** Right, none exist publicly. We detect the precondition; real episodes need a clinical study.
- **"Why a server if production runs on the watch?"** So you can see it. The code is split watch-side / cloud-side exactly as production would be.
- **"Can beacons measure 1 m?"** Not precisely, and we show it: true vs estimated dot with realistic noise. Hence bigger buffers at stairs.
- **"Walking looks awake on a watch?"** The decision is made from the minutes *before* getting up, then frozen.
- **"No watch on?"** Then the system can't see them; the app would warn at bedtime.
- **"Medical device?"** No. It follows published sleep-safety guidance; it doesn't replace stair gates or door locks.
- Say sleepwalkers **often** follow calm directions (not "usually").

---

## 17. Build order checklist
**Track C**
1. [ ] Download + unzip Sleep-Accel → `backend/pipeline/raw/`
2. [ ] `p1_epochs.py` + one plotted night
3. [ ] `features.py` (trailing) + `p2_train_eval.py` → `metrics.json`
4. [ ] `p3_export.py` → `model.joblib`, `data/nights/*.json`; demo seek times
5. [ ] Asserts in the pipeline scripts (§11.2)

**Track A**
6. [ ] FastAPI + `/ws` + schemas
7. [ ] geometry, safety engine, sleep gate + 7 tests
8. [ ] virtual watch, beacon radio, positioning
9. [ ] sim loop; model plug-in (or oracle); notifier; SQLite history; REST
10. [ ] scenarios; `start.ps1`

**Track B**
11. [ ] Scaffold + WS client + store
12. [ ] HomeMap (drag, beacons, true vs estimated)
13. [ ] WatchMock, CaregiverPhone, MessageFeed
14. [ ] SleepTimeline, ModelCard, TopBar, MorningLog, DemoButtons

**All**
15. [ ] ✅ MVP: run the §1 walkthrough
16. [ ] `pytest` green + manual check (§11.3); backup video
17. [ ] Rehearse twice

**Credit line:** Walch, O., Huang, Y., Forger, D., & Goldstein, C. (2019). *Motion and heart rate from a wrist-worn wearable and labeled sleep from polysomnography* (v1.0.0). PhysioNet. ODC-By 1.0.

---

## 18. Two-developer workflow

Two developers build in parallel on different machines: **backend** (Claude) and **frontend** (Codex). Each track has its own
branch, task list (`PRD-backend.md`, `PRD-frontend.md`) and log (`progress-backend.txt`, `progress-frontend.txt`). They meet in
`contracts/`: the message protocol, the home layouts and recorded message sequences (fixtures), so the front end can be built
in mock mode (`?mock=1`) before the backend exists. Requests between tracks go through `contracts/REQUESTS.md`.
Ownership, sync points (S0–S3) and loop rules are in `AGENTS.md`, which wins over this plan where they differ.

