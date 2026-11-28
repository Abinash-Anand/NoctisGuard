# Protocol contract — backend ⇄ front end (v1)

**This file is the single source of truth** for everything the backend and the front end exchange.
Both tracks build against it. Only the **backend track** edits files in `contracts/` (see "Changing the contract").
The front end asks for changes in `contracts/REQUESTS.md`.

Units: distances and positions in **meters**, origin top-left of the floor plan, x to the right, y down.
Signal strength in **dBm**. Clock strings are `"HH:MM:SS"` replay time (illustrative; the night starts at `23:00:00`).

---

## 1. Envelope (every WebSocket message, both directions)

```json
{ "type": "watch.command", "from": "server", "to": "watch", "clock": "00:10:10", "seq": 89,
  "summary": "SPEAK \"Stop. Turn around. Walk back to bed.\"", "payload": { "command": "SPEAK", "text": "Stop. Turn around. Walk back to bed." } }
```

| Field | Type | Notes |
|---|---|---|
| `type` | string | One of the types in §2 / §3 |
| `from`, `to` | `"watch" \| "server" \| "caregiver" \| "ui"` | Who sends it and who it's for, as shown in the System strip |
| `clock` | string | Replay clock when the message was made |
| `seq` | int | Increases by 1 per message from the backend, per connection. Front-end messages may send `0` |
| `summary` | string | **Human-readable one-liner for the message feed.** The front end shows it as-is |
| `payload` | object | Per type (below) |

The message feed shows every message **except** `state` and `ack`.

---

## 2. Backend → front end

### `hello` (server → ui), sent on connect and whenever a new run starts
`{ protocolVersion: 1, runId: string, profile: Profile, layoutId: "house" | "flat", nightId: string }`
A new run starts on `POST /api/reset` and on `control.night`. When a `hello` arrives on an open connection, **clear the timeline,
message feed, caregiver card and live Morning Log**: it's a fresh night (`seq` keeps counting on the same connection).

### `state` (server → ui), full snapshot: on connect, then 10 Hz (2 Hz is fine while nothing moves)
| Field | Type |
|---|---|
| `layoutId` | `"house" \| "flat"` |
| `truePos` | `{x, y}`: where the person really is (simulation only) |
| `estPos` | `{x, y}`: position estimated from beacon signals (what the safety engine uses) |
| `rssi` | `{ [beaconId]: number }` dBm, e.g. `-63.4` |
| `level` | `"safe" \| "guide" \| "wake" \| "breach"` |
| `nearestZone` | `{id, name} \| null`: nearest **danger** zone |
| `distance` | `number \| null`: meters from `estPos` to the nearest danger zone's edge (0 = inside) |
| `gate` | `{ armed: bool, decision: "none" \| "suspected_episode" \| "awake_trip", inBed: bool }` |
| `mode` | `{ status: "auto" \| "manual_on" \| "off" \| "paused", resumeAt?: clock }` |
| `replay` | `{ nightId, playing: bool, speed: number, epoch: int, totalEpochs: int }`. `speed` is 60 in bed, **1 while the person is out of bed** so walking and the clock match |
| `latestPrediction` | `Prediction \| null` (see `server.prediction`) |
| `noise` | bool: realistic beacon noise on |
| `scenario` | `{ name: ScenarioName, step: string } \| null`: `step` is display text, e.g. "Getting up and walking to the stairs" |
| `pathLight` | bool |
| `promptOpen` | bool: the "Are you awake?" prompt is showing on the watch |

### `watch.epoch` (watch → server), one per 30-s epoch of the replayed night
`{ epoch: int, hrMean: number, hrStd: number, motionStd: number, motionMeanAbsDiff: number, steps: number }`

### `server.prediction` (server → watch), right after each `watch.epoch`
`Prediction = { epoch: int, stage: Stage, pWake: number, pLight: number, pDeep: number, trueStage: Stage, source: "model" | "oracle" }`
`Stage = "wake" | "light" | "deep"`. `trueStage` is the lab-scored stage (for the timeline only).
**If `source == "oracle"`, the UI must say "Lab-scored stage (model pending)"** and must not call it a prediction.

### `watch.command` (server → watch)
| `command` | Extra fields | Watch mock does |
|---|---|---|
| `SPEAK` | `text` | Speak with `speechSynthesis` (rate 0.85, pitch 0.9) and show the caption |
| `STOP_SPEECH` | — | Cancel speech, hide the caption |
| `VIBRATE` | `pattern: number[]` (ms) | Soft wobble + `navigator.vibrate(pattern)` if available |
| `SHOW_PROMPT` | `open: bool`, `text?` | Show/hide "Are you awake?" with an "I'm awake" button |
| `PATH_LIGHT` | `on: bool` | Map shows/hides the amber path light |

### `caregiver.alert` (server → caregiver)
`{ userName, caregiverName, zoneId, zoneName, clock }`. The caregiver phone shows "{userName} is at the {zoneName}, {clock}".

### `log.event` (server → ui)
`LogEvent = { id: string, type: LogEventType, clock, episodeId?, zoneName?, distance?, stageBefore?: Stage, endedBy?: "voice" | "prompt" | "caregiver" | "awake_trip" }`

`LogEventType = auto_armed | auto_disarmed | manual_on | sleep_off | paused | resumed | left_bed | suspected_episode | awake_trip | guide_voice | wake_prompt | awake_confirmed | breach | caregiver_alerted | returned_to_bed`

### `ack` (server → ui), reply to every front-end message
`{ for: string, ok: bool, error?: string }`

---

## 3. Front end → backend

`from` is `"ui"` (or `"watch"` for `watch.ack_awake`), `to` is `"server"`, `seq` may be `0`, `clock` may be `""`, `summary` may be `""`.

| `type` | `payload` |
|---|---|
| `control.move` | `{ x, y }`: drag or arrow keys move the person (send at most ~20 per second). For fast key presses, add the steps up locally instead of adding each to the last `state.truePos` (state can lag a few ticks) and resync from `state` after a short pause |
| `control.scenario` | `{ name: "deep_to_stairs" \| "awake_trip" \| "redirect_works" }` |
| `control.mode` | `{ mode: "auto" \| "manual_on" \| "off" \| "pause" }` |
| `control.replay` | `{ action: "play" \| "pause" \| "seek" \| "speed", epoch?: int, speed?: number }`. **`pause` freezes the whole simulation** (added 2026-11-28, backend B8): no walking, no scenario progress, no timers (left-bed debounce, voice repeats), no epochs, no interventions; `state` keeps coming. A `control.move` while paused moves the person and updates `truePos`/`estPos`/`nearestZone`/`distance` at once, but `level` and `gate` only update after `play`. Starting a scenario starts playing. This is separate from Sleep Mode pause (`control.mode pause`), where the night runs but interventions are suppressed |
| `control.layout` | `{ id: "house" \| "flat" }` |
| `control.noise` | `{ realistic: bool }` |
| `control.night` | `{ subjectId: string }`: switch to another recorded night from `GET /api/nights` (added 2026-11-28, backend B7). Starts a new run: the backend replies `ack`, then `hello` + `state` with the new `nightId`, replay paused at the night's first epoch, Sleep Mode back to auto. Layout and noise setting stay. Unknown id → `ack` with `ok: false` |
| `control.jump` | `{ moment: "deep" \| "awake" }` (added 2026-11-28, backend B9): jump to the current night's checked moment (listed in `GET /api/nights` → `moments`), with the person back in bed, Sleep Mode history rebuilt and **the replay playing at 1×** so the moment stays current while the person is walked out of bed by hand (`control.move`). Getting up then gives `suspected_episode` (deep) or `awake_trip` (awake). Sends ⏩ predictions like any jump. Starting a scenario restores the 60× replay. Unknown moment → `ack ok: false` |
| `watch.ack_awake` | `{}`: "I'm awake" pressed on the watch mock |

---

## 4. REST (all JSON; samples in `fixtures/api/`)

| Endpoint | Response |
|---|---|
| `GET /api/health` | `{ status: "ok" }` |
| `GET /api/profile` | `Profile = { userName, caregiver: { name, relation }, layout }` |
| `GET /api/layouts` | `Layout[]` from `contracts/layouts.json`, with saved per-layout beacons and `beaconsRevision` overlaid from SQLite |
| `GET /api/nights` | `{ subjectId, epochs, startClock, isDemo, current?, moments? }[]`. `isDemo`: the night has checked scenario moments (all exported nights do); `current`: the night the backend is playing now; `moments`: `{ deep: {epoch, clock}, awake: {epoch, clock} }`, the checked moments `control.jump` goes to (the person gets up right after that epoch) |
| `GET /api/metrics` | `{ source: "model" \| "none" \| "sample", kappa, sleepWakeAccuracy, sleepWakeBalancedAccuracy?, sleepWakeBaseline?, recall: {wake, light, deep}, labels, confusion: number[3][3], nSubjects, evalMethod }` — **show `sleepWakeBalancedAccuracy`, not `sleepWakeAccuracy`, as the headline**: about 91% of epochs are sleep, so always guessing "asleep" already scores `sleepWakeBaseline` (≈ 0.91) |
| `GET /api/history?run=<id>` | `{ runId, events: LogEvent[] }` (latest run if `run` is omitted) |
| `POST /api/reset` | `{ runId }`: starts a new run |

### `Layout` (`contracts/layouts.json`)
`{ id, name, widthM, heightM, bedZoneId, start: {x, y}, rooms: {name, x, y, w, h}[], zones: Zone[], beacons: {id, x, y, zoneId: string | null}[] }`
`Zone = { id, name, kind: "green" | "danger", category: "bed" | "bathroom" | "stairs" | "exit" | "kitchen" | "balcony" | "custom", x, y, w, h, guideAt?, wakeAt? }`
Rectangles: `x, y` = top-left corner. Danger zones always carry `guideAt` / `wakeAt` (stairs 3.0 / 2.0, others 2.0 / 1.0).

---

## 5. Fixtures and mock mode

`fixtures/*.json` are **recorded message sequences**: a JSON array of frames `{ "t": <ms from start>, "msg": <envelope> }`.

| File | What happens |
|---|---|
| `night_start.json` | `hello`, then about 45 epochs at 60× (≈ 23 s): stages fill in, Sleep Mode auto-arms (`auto_armed`) |
| `deep_to_stairs.json` | Jump to deep sleep → get up → `suspected_episode` → voice (guide) → vibrate + prompt (wake) → caregiver alert (breach) |
| `awake_trip.json` | Jump to an awake moment → same walk → `awake_trip`; no commands, no alert |
| `redirect_works.json` | Deep sleep → get up → voice → turns back → `returned_to_bed` (`endedBy: "voice"`) |
| `flat_balcony.json` | Switch to the flat → deep sleep → walk to the Balcony Door → full escalation |
| `ack_awake.json` | Reply to `watch.ack_awake`: `awake_confirmed`, prompt closed, speech stopped, light off, Sleep Mode paused |
| `api/*.json` | REST responses recorded from the real backend (`metrics.json` has the real model's numbers, `"source": "model"`) |

**Mock mode (front end, `?mock=1`):** don't open a WebSocket; play `night_start.json` on load. On `control.scenario`, play the matching fixture
(`deep_to_stairs` → `deep_to_stairs.json`, or `flat_balcony.json` if the flat layout is selected). On `watch.ack_awake`, play
`ack_awake.json`. On `control.layout`, switch the layout locally. Use the `t` offsets for timing. Serve REST calls from `fixtures/api/`.
Show a visible **"MOCK DATA"** badge. Mock mode has only one night: disable the night picker (or ignore `control.night`).

**Status:** since 2026-11-28 (backend B6) these are **real recordings** from the backend, made by `backend/tests/smoke_ws.py --record`
(same file names and format as the earlier hand-made samples; every message type has exactly the same fields).
Scenario fixtures start at the server's `ack` for the request. A scenario that jumps in the replay first sends `server.prediction`
for every jumped-over epoch (summary starts with ⏩), so the timeline stays complete.

---

## 6. Changing the contract

1. Only the backend track edits `contracts/` (except `REQUESTS.md`, which both edit).
2. Backward-compatible changes (adding an optional field or a new message type) are fine any time: update this file + the fixtures,
   bump nothing, and log `CONTRACT CHANGE: <what>` in `progress-backend.txt`.
3. Breaking changes (rename/remove/change a field) need a new `protocolVersion`, a line in `REQUESTS.md` addressed to the frontend,
   and a separate commit merged to `main` before relying on it.
4. The front end must ignore unknown fields and unknown message types (log them in dev only).

## 7. Integration additions (2026-11-28; additive protocol v1)

Implemented together on `codex/live-integration`, subject to Anand/Claude's final review. User authorization explicitly covers both tracks for this integration.

- `state.beacons?: {id,name?,x,y,zoneId?}[]`, `state.beaconsRevision?: int`: authoritative applied configuration.
- `state.episode?: {id,voiceIssued,promptIssued,caregiverAlerted} | null`: recovery snapshot, not a request to re-deliver device effects. Recover alert details from this run's history, matched to the current episode.
- `state.gate.stageBefore?: Stage | null`: frozen pre-exit stage. A null value means no current excursion; do not substitute an older excursion's stage.
- `watch.epoch.t?` and `server.prediction.t?`: seconds from study start. Use timestamps for chart positions; do not assume consecutive 30-second slots after missing/unscored data are removed.
- `server.prediction.psgStage?: "W" | "N1" | "N2" | "N3" | "REM"`: raw PSG label when the exported night contains it. Never infer five labels from the three-class `trueStage`. Model `light` means non-deep (N1/N2/REM combined).
- `GET /api/timeline?run=<id>` → `{runId,samples}`; each sample merges watch epoch and prediction fields for epochs already sent in the current run. An obsolete run returns HTTP 409. Clients ignore bootstrap results after a newer run/seek and merge with subsequent live samples.
- `control.beacons {layoutId,baseRevision,beacons:[{id,name?,x,y}]}` and `control.beacons_reset {layoutId,baseRevision}` use the existing ack envelope. Wrong layout/stale revision/invalid configuration → `ok:false,error`, no mutation. Success applies one transaction and broadcasts the new state/revision. There must be 3–24 sensors with unique nonempty IDs, finite coordinates within the home, nonempty names, and at least one triangle of area ≥0.5 m². Revisions and pins persist per layout across reset/night change/restart.
- Layout optional fields: `pxPerMeter`, `originPx:{x,y}`, `avatarRadiusM`, `solids:[{id,kind,x,y,w,h}]`, `routes:{to_danger:number[][],redirect:number[][]}`. All physical values are meters. This approved drawing uses 60 px/m uniformly in x/y and origin (35,30) inside its decorative SVG; the home is 12 × 7.2 m. Backend swept collision applies avatar radius to solids; layout/seek reset explicitly teleports to the spawn point.
- Metrics/model metadata optional `preprocessing:"past-only-ffill-v1"`. Current regenerated model uses past-only gap filling and subject-separated evaluation. Metrics describe sleep staging, not sleepwalking detection or intervention effectiveness.
- Compatibility semantics: `gate.inBed` means any green zone, and `returned_to_bed` means returned to a green zone (not necessarily a bed). `endedBy` is the strongest intervention issued; it does not establish cause of return.
- Additional recorded fixtures: `flat_start`, `flat_awake`, `flat_redirect`, `flat_ack`. Mock controls without a corresponding recording (mode/speed/seek/noise/manual move/sensor edit) are disabled; real mode always sends the typed command.

## 8. Zone tiers and spoken guidance (2026-11-28; additive, protocol v1)

**Zones** (`contracts/layouts.json`, served by `GET /api/layouts`) gain optional fields:
- `risk?: "caution" | "danger"` for `kind: "danger"` zones (omitted = `"danger"`). `kind: "green"` zones are safe and have no risk.
  - **caution**: approaching within `guideAt` or stepping inside → level `guide` only (specific, gentle guidance). Never a wake prompt
    or caregiver alert by itself.
  - **danger**: `guide` within `guideAt`, `wake` within `wakeAt` (vibration + "Are you awake?"), inside → `breach` (caregiver alert,
    once per episode). Unchanged from before.
- `parentId?: string`: a zone nested inside another, e.g. the **Stove** (danger) inside the **Kitchen** (caution), or the **Bathtub**
  (danger) inside the **Bathroom** (caution). The backend always follows the most severe zone; when two zones ask for the same level,
  the one the person is closest to (or inside) wins.
- `hazard?: string`: a short description for tooltips.
- New categories: `bathtub`, `stove`, `electronics` (besides `bed`, `bathroom`, `stairs`, `exit`, `kitchen`, `balcony`, `custom`).

Both homes now have: Bedroom (safe) · Bathroom (caution) ⊃ Bathtub (danger) · TV & sockets (caution) · Kitchen (caution) ⊃ Stove (danger)
· Stairs (house) or Balcony Door (flat) (danger) · Front door (danger). Only the **Bedroom** is green, so an episode ends only back there;
the bathroom is no longer a safe zone (wet floor). `state.nearestZone` / `distance` name the zone in charge while guidance is active,
otherwise the nearest danger-tier zone (straight-line distance; walls are not considered).

**Spoken guidance** (`watch.command SPEAK`, `payload.text`) is no longer one fixed sentence. The backend picks a calm, specific line:
- first guidance near a zone names the hazard and gives directions from the current room, e.g. *"Alex, stop here, the stairs are just
  ahead. Turn around slowly. Walk slowly back through the living room to your bedroom."*
- repeats (every ≥ 6 s) alternate directions and a reminder; a different zone taking over is announced after a ≥ 4 s gap
- wake level: *"Alex, stand still and hold the railing … You're safe. Are you awake?"*; breach: *"… Sam is coming to help you."*
- stepping back toward safety: *"That's it, Alex. Keep walking slowly back to bed."*; back in the bedroom: *"Well done, Alex. Lie down
  and rest now."* (this last line is not followed by STOP_SPEECH)
Clients must speak/show `payload.text` as given and never assume a particular sentence. `SHOW_PROMPT.text` stays "Are you awake?".

