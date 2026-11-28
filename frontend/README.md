# NoctisGuard frontend design preview

This branch shares the existing user-reviewed visual prototype for collaborator review. It is not the integrated F1–F5 frontend. All charts, stages, positions, signals, decisions and events are synthetic; no backend connection or notification delivery occurs. The app displays these limitations.

## Run the preview

From the repository root, with a recent supported Node version (validated with Node 24):

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open http://127.0.0.1:5188/. If another local preview already uses that port, stop it or run `npm --prefix frontend run dev -- --port 5189`. Backend startup is unnecessary. This preview uses port 5188, not the integrated application's planned port 5173.

```sh
bash scripts/verify.sh frontend
```

This runs strict TypeScript checking and the production build. Build output and installed dependencies are ignored by Git.

## Reviewable functionality

- Furnished SVG house/flat, sleep/HR/movement charts, current situation, virtual watch and caregiver phone, message feed and morning log.
- Local replay/scenario controls, modes, noise illustration, optional muted-by-default speech and awake acknowledgement.
- Sensor pins: add, drag, keyboard nudge, rename, edit coordinates, delete and restore defaults. Up to 24 per layout persist in browser localStorage. Moved/new pins have no RSSI value; pins do not drive localization yet.
- Walls, furniture and railings block manual and scripted avatar movement. Doorways remain open; long drags cannot tunnel through obstacles. The return path is illustrative navigation through the drawing.

NoctisGuard is the user-selected website name. The older internal package/storage identifiers are retained so saved local sensor positions are not lost.

## Integration boundary and review gate

See [coordination issue #5](https://github.com/Abinash-Anand/NoctisGuard/issues/5). Backend and contract changes remain owned by Claude's track; user approval is required before changing the frontend appearance or interactions. Do not merge this preview as a completed live application.

The preview deliberately retains the approved design and its synthetic behavior. It uses local React state, fixed drawing coordinates, illustrative thresholds and local scenarios; these do not satisfy the production contract. The backend must become authoritative during separately agreed integration. The existing `?mock=1` fixture transport, WebSocket connection, metrics card and persisted backend history are not implemented here. Adding `?mock=1` does not change this preview into the contract's fixture mode.

Outstanding decisions: shared metric map/obstacles and scenario routes; editable beacon API and persistence; raw PSG/timestamps and chart bootstrap; pause/edit semantics; recoverable episode state; accurate event/source wording. Latest backend B7 additionally supports `control.night`, `/api/nights.current`, and fresh `hello` messages on reset/night change; a future adapter must clear state for each new run. R1–R3 and F1–F5 remain open.

Only frontend source and the frontend progress log are proposed in this PR. No backend, contract, main-branch or deployment changes are included.
