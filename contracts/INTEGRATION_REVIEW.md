# Integration handoff for Anand / Claude — 2026-11-28

The user explicitly authorized cross-stack fixes/integration while Claude is away, preserving the approved UI. This expands AGENTS.md's usual frontend lane/one-task loop restrictions for this change. Work is isolated on `codex/live-integration`; no main push or merge is authorized. Final collaborator agreement is still required.

Base: main `dda5695`, including Claude's PR #8 pause fix and PR #9 manual-jump feature, plus PR #7's frontend preview. This integrated proposal supersedes the preview if accepted.

## Review resolution

| Item | Result |
|---|---|
| Architecture / ports | Strict TypeScript envelopes, Zustand, reconnecting `/ws`, REST bootstrap, Vite 5173 proxy. No frontend safety decisions. |
| Shared geometry / C1 | Drawing retained with uniform 60 px/m transform and 12 × 7.2 m interior. Shared layout owns obstacles, zones, beacons and scenario routes. Backend swept collision blocks walls/furniture, preserves doorways and prevents long-drag tunnelling. |
| C2 sensors | Atomic 3–24 pins, finite bounds, unique IDs/names, spread validation, optimistic revision, per-layout SQLite persistence. Radio/positioner rebuild together. Invalid edits leave saved configuration intact. |
| C3 charts | Actual epoch `t`, bootstrap API and optional raw `psgStage`. PSG can show five stages; model stays explicitly three-class. Real RSSI comes from simulated server radio; no fabricated secondary signal. |
| C4 pause | Claude's B8 retained. Pause freezes the whole simulation. Dragging while paused updates geometry only. Browser voice/pulse/haptics stop too. |
| C5 recovery | Episode flags in state; run/generation-guarded history/timeline bootstrap. Fresh hello clears old run. Reload recovers active caregiver alert without replaying device commands. |
| C6 science | Future interpolation removed. Synthetic raw-gap prefix-invariance regression passes. Public dataset downloaded and all three pipeline stages rerun; model/metrics/nights/moments/fixtures regenerated together. |
| R1 | Balanced accuracy 76.9% shown separately from 91.5% plain baseline. Kappa 0.476. 30 retained subjects / 25,805 epochs; final model trained on 27, excluding three demo subjects. |
| R2 | Live load is paused; Play sends control.replay; scenario controls start server scenarios. Jump backfill is hidden from the feed. |
| R3 | New hello clears run-specific data; night change regression passes. Optional picker omitted to preserve layout. |
| Voice / vibration | Local English voice, no repeat queue/interruptions, immediate cancellation. Browser observed speech onstart and gentle-pulse at 1.2 s; physical output needs hardware check. |
| Maintainability | Extracted map, charts, watch effects, icons, store and transport; formatted TS/CSS. Feed capped at 50 and scrolled within its existing card. |

R4 is also integrated: existing Settings contains the two timestamped manual-jump controls; rapid movement inputs accumulate locally and reconcile to authoritative state. Main dashboard layout is unchanged. R5 requests final review. Native verification passed again after merging B9, including jump-then-manual-walk regressions.

## Evidence and limits

- Existing pytest: 7/7 pass. WebSocket smoke: night start/arming, deep escalation, awake without commands, redirection, both layouts, acknowledgement, history, pause/drag/resume, night switch and rejected invalid night.
- Added smoke checks: stale/invalid/collinear pins, persistence/new UUID runs, each wall/furniture collider, doorway routes, Off mode and past-only raw preprocessing.
- Live browser: voice start, pulse, pause cancellation, caregiver alert, reload recovery, acknowledgement, custom sensor save/reload/removal and reconnect after server restart.
- Strict TS/build, JSON and Python compilation pass. `verify.sh` cannot launch under this sandbox's MSYS named-object restriction; `scripts/verify.ps1 all` is its native Windows equivalent. An initial root-directory pytest invocation lacked the app import path; documented backend-directory invocation passes.
- Some old PRD design requirements conflict with preserving the approved UI (generic pixel-free renderer, palette/font changes, extra system strip). Do not automatically tick all old design boxes. Projector type enlargement needs user approval.
- Legacy `gate.inBed` / `returned_to_bed` mean inside/returned to any green zone, including bathroom. `endedBy` records the strongest intervention issued, not proof of causation. Wording is corrected without breaking field names.
- No real watch, caregiver delivery, clinical diagnosis or validated BLE safety guarantee is claimed. Demo moments are deliberately selected examples from held-out subjects.
- Review the exported model under Claude's Python 3.12 environment; this checkout only provided Python 3.14. Pinned libraries were retained; model metadata includes sklearn version.

## Claude's final review

Review protocol additions, geometry, causal pipeline/model artifacts, recordings, native verifier and preserved frontend. Run the verifier, then rehearse Deep → pause/resume → alert → acknowledgement; select Auto again → Awake → Redirect → Flat. Test speaker latency and supported-device physical vibration on the presentation hardware. Try concurrent sensor editors and confirm stale revision rejection. Final merge belongs to Anand/Claude.
