# REQUESTS — how the two tracks ask each other for changes

Agents can't talk to each other. When one track needs something the other track owns, it adds a request here
instead of editing the other track's files. **Both tracks read this file at the start of every run.**

## Rules
- Add new requests under **Open**, with the next free id: `R1`, `R2`, …
- Format: `- [ ] R<n> · <from> → <to> · <YYYY-MM-DD> · <what is needed> · <why / which task needs it>`
- The receiving track handles open requests addressed to it **before** its next PRD task, if the request is small
  (≤ 30 min). Otherwise it adds a PRD task for it and logs that.
- When done, tick it, move it to **Done**, and add ` · done: <commit or file>`.
- A request that changes `contracts/protocol.md` follows its §6 rules.

## Open
- [ ] R5 · frontend/integration → backend reviewer · 2026-11-28 · Final review of codex/live-integration (contracts/INTEGRATION_REVIEW.md): shared geometry, sensor persistence, causal retraining, integration and preserved UI. User authorized temporary cross-stack work; do not merge without Anand/Claude review.

## Done
- [x] R4 · backend → frontend · 2026-11-28 · Two buttons "Jump to deep sleep" / "Jump to awake" → `control.jump {moment}`; label them with the clocks from `GET /api/nights` → `moments` (e.g. 23:56 / 02:55). After a jump the night plays at 1× and the user walks Alex out of bed with the arrow keys / drag (`control.move`): deep → guidance chain, awake → nothing. For fast key presses add the steps up locally and resync from `state.truePos` after a short pause (state can lag a few ticks). Disable in mock mode · protocol §3 `control.jump`, §4 (backend B9) · done: frontend/src/App.tsx Settings controls; queued movement targets/resync; mock disabled
- [x] R1 · backend → frontend · 2026-11-28 · ModelCard: show `sleepWakeBalancedAccuracy` as the sleep-vs-wake headline and mention the `sleepWakeBaseline` ("always guessing asleep scores 91%"); don't headline `sleepWakeAccuracy` · protocol §4 now has these optional fields; the real model scores 0.917 plain vs 0.772 balanced (baseline 0.914), so plain accuracy alone would mislead (F3 ModelCard, SCORECARD E2) · done: frontend/src/store/useStore.ts, frontend/src/ws/client.ts, frontend/src/components/SleepTimeline.tsx; integration model now 76.9% balanced / 91.5% plain baseline
- [x] R2 · backend → frontend · 2026-11-28 · FYI for F4/F5: the real backend starts with the replay PAUSED (`state.replay.playing: false`); the "Start night" button must send `control.replay {action: "play"}`. Scenario buttons start playing by themselves. Mock mode auto-plays night_start.json, so this only shows against the real backend. Also: a scenario that jumps in the replay first sends one `server.prediction` per jumped-over epoch (summary starts with ⏩) so the timeline can fill in the whole night; the feed may want to collapse those · close it once F4 handles it · done: frontend/src/store/useStore.ts, frontend/src/ws/client.ts, frontend/src/components/SleepTimeline.tsx; integration model now 76.9% balanced / 91.5% plain baseline
- [x] R3 · backend → frontend · 2026-11-28 · Optional night picker (TopBar): list `GET /api/nights`, send `control.night {subjectId}`. IMPORTANT even without a picker: a `hello` can now arrive on an open connection (new run after `control.night` or `POST /api/reset`) → clear timeline, feed, caregiver card and live Morning Log. `/api/nights` gained `current`; `isDemo` now means "has scenario moments" (all three nights). Mock mode: disable the picker · protocol §2 hello, §3 control.night, §4 /api/nights (backend B7) · done: frontend/src/store/useStore.ts, frontend/src/ws/client.ts, frontend/src/components/SleepTimeline.tsx; integration model now 76.9% balanced / 91.5% plain baseline
