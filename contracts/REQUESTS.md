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
- [ ] R1 · backend → frontend · 2026-11-28 · ModelCard: show `sleepWakeBalancedAccuracy` as the sleep-vs-wake headline and mention the `sleepWakeBaseline` ("always guessing asleep scores 91%"); don't headline `sleepWakeAccuracy` · protocol §4 now has these optional fields; the real model scores 0.917 plain vs 0.772 balanced (baseline 0.914), so plain accuracy alone would mislead (F3 ModelCard, SCORECARD E2)
- [ ] R2 · backend → frontend · 2026-11-28 · FYI for F4/F5: the real backend starts with the replay PAUSED (`state.replay.playing: false`); the "Start night" button must send `control.replay {action: "play"}`. Scenario buttons start playing by themselves. Mock mode auto-plays night_start.json, so this only shows against the real backend. Also: a scenario that jumps in the replay first sends one `server.prediction` per jumped-over epoch (summary starts with ⏩) so the timeline can fill in the whole night; the feed may want to collapse those · close it once F4 handles it
- [ ] R3 · backend → frontend · 2026-11-28 · Optional night picker (TopBar): list `GET /api/nights`, send `control.night {subjectId}`. IMPORTANT even without a picker: a `hello` can now arrive on an open connection (new run after `control.night` or `POST /api/reset`) → clear timeline, feed, caregiver card and live Morning Log. `/api/nights` gained `current`; `isDemo` now means "has scenario moments" (all three nights). Mock mode: disable the picker · protocol §2 hello, §3 control.night, §4 /api/nights (backend B7)

## Done
