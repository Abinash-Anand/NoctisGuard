# PRD — Frontend track (owner: frontend dev + Codex)

**Goal:** a calm, projector-ready React app that shows the whole system working: home map, watch, caregiver phone,
message feed, sleep timeline, model card and Morning Log. It talks to the backend **exactly as `contracts/protocol.md` says**,
and it works **without the backend** in mock mode (`?mock=1`) by replaying `contracts/fixtures/`.

**Scope:** only `frontend/`, this file and `progress-frontend.txt` (see `AGENTS.md` §2). Never touch `backend/` or `contracts/`
(except adding requests to `contracts/REQUESTS.md`). Read `contracts/REQUESTS.md` at the start of every run.

**How to use this file:** do the **first `- [ ]` task whose dependencies are all `- [x]`**, one task per run. A task is
done only when **every** acceptance check passes **and** `bash scripts/verify.sh frontend` passes.
States: `- [ ]` todo · `- [x]` done · `- [!]` blocked (with a `Blocked:` line underneath).

**The front end holds no safety logic.** It displays backend state and sends `control.*` / `watch.ack_awake` messages. Distances,
levels and decisions always come from `state`.

---

- [ ] **F1 — Scaffold, typed contract, WebSocket client, mock mode**
  - Depends on: —
  - Refs: `AGENTS.md` §3, §6; `contracts/protocol.md` (all), especially §5
  - Build:
    - Vite + React + TypeScript (strict) + Tailwind v4 (`@tailwindcss/vite`) + Zustand in `frontend/`, created non-interactively.
    - `vite.config.ts`: proxy `/api` and `/ws` → `http://localhost:8000`; alias `@contracts` → `../contracts`; `server.fs.allow: ['..']`.
    - `src/types.ts`: TypeScript types for **every** envelope field, message type, payload, REST response and the `Layout` shape in the protocol.
    - `src/ws/client.ts`: real mode (WebSocket `/ws`, auto-reconnect 1 s → max 5 s) and **mock mode** when the URL has `?mock=1`:
      replays fixtures with their `t` timing, following protocol §5 exactly (night_start on load; scenario/ack/layout handling; REST from `fixtures/api/`).
      Load fixtures with **dynamic `import()`** so they're only bundled into the mock chunk.
    - `src/store/useStore.ts`: latest `state`, profile, layouts, last 50 feed messages, log events, metrics, connection status.
    - `App.tsx`: the dark palette from `AGENTS.md` §6 as CSS variables, a connection indicator ("Connected" / "Reconnecting…" / "Mock data"),
      a visible **MOCK DATA** badge in mock mode, and a placeholder grid for the `PLAN.md` §8 layout.
  - Acceptance:
    - [ ] `npm --prefix frontend run build` passes with strict TypeScript.
    - [ ] Every message type in protocol §2–§3 appears in `src/types.ts` (grep each one and log the result).
    - [ ] No safety logic in the front end: `grep -rnE "guideAt|wakeAt|hypot" frontend/src` only finds display code (justify each hit in the log).
    - [ ] `bash scripts/verify.sh frontend` passes.

- [ ] **F2 — Home map, top bar, status card**
  - Depends on: F1
  - Refs: `PLAN.md` §8; `AGENTS.md` §6; protocol §2 `state`, §3 controls, §4 `Layout`
  - Build:
    - `TopBar.tsx`: Sleep Mode AUTO / Manual / Off / Pause (shows `mode` + `gate.armed`), layout switch, play/pause/speed, clock + "Clock time illustrative".
    - `HomeMap.tsx`: SVG with `viewBox` in meters from the layout; rooms (outline + label), zones (soft fill + name), dashed rings at `guideAt` and
      `wakeAt` around danger zones, beacons with 1–4 signal bars from `rssi`, **hollow grey true dot + solid estimated dot**, drag → `control.move`
      (≤ 20/s), amber glow + dashed line to the bed while `pathLight`, "Simulated" badge, legend.
    - Status card (`data-testid="status-decision"`): decision, nearest zone, distance (big), level as **text + color**.
    - Voice caption banner over the map (`data-testid="voice-caption"`), driven by `SPEAK` / `STOP_SPEECH`.
  - Acceptance:
    - [ ] `npm --prefix frontend run build` passes.
    - [ ] Both `data-testid`s are present.
    - [ ] Works in mock mode with both layouts (`house`, `flat`): the map is built from the layout data, with no hard-coded coordinates (grep and log).
    - [ ] `bash scripts/verify.sh frontend` passes.

- [ ] **F3 — Watch, caregiver phone, message feed, system strip, sleep timeline, model card, Morning Log**
  - Depends on: F2
  - Refs: `PLAN.md` §1, §8; `AGENTS.md` §6; protocol §2
  - Build:
    - `WatchMock.tsx` (`data-testid="watch-prompt"`): `SPEAK` → `speechSynthesis` (rate 0.85, pitch 0.9) + caption; `STOP_SPEECH` cancels; `VIBRATE` → soft wobble +
      `navigator.vibrate` if available; `SHOW_PROMPT` → "Are you awake?" + "I'm awake" → `watch.ack_awake`. The first user click warms up speech. If speech is
      unavailable, the caption still shows.
    - `CaregiverPhone.tsx` (`data-testid="caregiver-card"`): phone-style notification "{userName} is at the {zoneName}, {clock}".
    - `MessageFeed.tsx` (`data-testid="message-feed"`): newest first, ≤ 50 lines, colored `from → to` tag + `summary`; hides `state` and `ack`.
    - `SystemStrip.tsx`: Watch ⇄ Server ⇄ Caregiver; the link for each message's `from → to` glows briefly.
    - `SleepTimeline.tsx`: predicted vs lab-scored stages filling in from `server.prediction`, "now" marker, legend, Wake / Light / Deep labels,
      "Real Apple Watch data (Sleep-Accel, PhysioNet)"; shows "Lab-scored stage (model pending)" when `source == "oracle"`.
    - `ModelCard.tsx` from `/api/metrics`, in plain words; if `source == "sample"`, label it "Sample numbers (mock)".
    - `MorningLog.tsx` (`data-testid="log-list"`): from `/api/history` + live `log.event`, grouped by episode, shows `endedBy`; survives reload.
    - Footer: "Prototype — not a medical device".
  - Acceptance:
    - [ ] `npm --prefix frontend run build` passes.
    - [ ] All six `data-testid`s from `AGENTS.md` §6 are present.
    - [ ] All honesty labels from `AGENTS.md` §6 are present (grep them and log the result).
    - [ ] `bash scripts/verify.sh frontend` passes.

- [ ] **F4 — Demo controls**
  - Depends on: F3
  - Refs: `PLAN.md` §1, §14; protocol §3
  - Build: `DemoButtons.tsx`: "▶ Deep sleep → stairs", "▶ Awake trip", "▶ Redirect works" (→ `control.scenario`; disabled while `state.scenario` is set;
    shows `scenario.step`); noise toggle (off | realistic → `control.noise`); "Start night" button (`control.replay play` + speech warm-up);
    reconnect banner when the WebSocket drops.
  - Acceptance:
    - [ ] `npm --prefix frontend run build` passes.
    - [ ] In mock mode, every control maps to a fixture per protocol §5 (log a table: control → fixture/behavior).
    - [ ] `bash scripts/verify.sh frontend` passes.

- [ ] **F5 — Run against the real backend (sync point S2)**
  - Depends on: F4
  - Precondition: `backend/tests/smoke_ws.py` exists in this checkout (the backend was merged in at S2). **If not, mark `[!]` with
    `Blocked: waiting for backend sync S2 (merge main into frontend)` and stop.**
  - Build: fix any difference between the real recorded fixtures in `contracts/fixtures/` and the front end's types or behavior. If the backend is
    wrong, add a request to `contracts/REQUESTS.md` instead of working around it.
  - Acceptance:
    - [ ] `bash scripts/verify.sh all` passes (backend tests + smoke + front-end build).
    - [ ] Mock mode still works with the **real recorded** fixtures.
    - [ ] Write the human checklist from `PLAN.md` §11.3 into `progress-frontend.txt` under `HUMAN CHECK NEEDED:`.

---

## Frontend done when
F1–F5 are `- [x]` and `bash scripts/verify.sh all` passes. Then run the polish loop (`scripts/polish-loop.sh`) against `SCORECARD.md`.
