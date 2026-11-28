# SCORECARD — Phase 2: UI/UX and demo polish (100 points)

**Frontend track only.** Used by `scripts/polish-loop.sh` (run by the frontend dev with Codex) after `PRD-frontend.md` F1–F5 are done.
**Target: ≥ 90.**

## How to score (every polish run)
1. Score **every** item below. Each item is worth its points in full, half (round down), or zero:
   - **Full:** fully met, and you can point to the evidence (a `file:line`, a command output, or a computed value such as a contrast ratio).
   - **Half:** partly met, or met in some places but not all.
   - **Zero:** not met, or you can't find evidence. **Don't give credit for things you can't verify.**
2. Write the score table into your `progress-frontend.txt` block (`ID | points | evidence`).
3. Pick the **1–3 items with the biggest missing points that you can fix this run** and fix them.
4. Re-score only the items you touched, then append `POLISH_SCORE: <total>` as the **last line** of your block.

## Polish rules
- **UI/UX and demo polish only.** Don't change safety thresholds, gate rules, the model, the message protocol, or test files.
  **Never edit `backend/` or `contracts/`.** If an item needs a backend change (e.g. better message `summary` text), add a request to
  `contracts/REQUESTS.md` and score the item on what the front end can do.
- Don't add libraries (no UI kits, no animation libraries, no chart libraries). Follow `AGENTS.md` §6.
- `bash scripts/verify.sh` must still pass. If it fails, the loop throws away the run's changes.
- You can't see or hear the app. Judge from the code, the build output, and computed values. Be conservative.

---

## A. Demo story (25)
| ID | Pts | Criterion |
|---|---|---|
| A1 | 6 | The three steps look clearly different: level shown as **text + color** (green/amber/orange/red), active ring highlighted on the map, voice caption banner large and centered over the map while guiding |
| A2 | 4 | **Awake trip** is unmistakable: the status card says "Awake trip — no guidance" prominently, in a calm color, and nothing else lights up |
| A3 | 6 | The watch ⇄ server ⇄ caregiver flow is readable from the back of the room: the System strip link glows per message; feed lines are **human-readable summaries** (e.g. `server → watch  SPEAK "Stop. Turn around…"`), not raw JSON; colored `from → to` tags |
| A4 | 4 | Demo buttons: clear labels, disabled while a scenario runs, show which step is happening (e.g. "Walking to stairs…") |
| A5 | 5 | No blank panels on first load: every panel has a short empty state saying what will appear and what to click ("Press Start night") |

## B. Visual design (20)
| ID | Pts | Criterion |
|---|---|---|
| B1 | 5 | Palette exactly as `AGENTS.md` §6 via CSS variables; level colors identical in map, status, timeline, feed and log; no stray hard-coded colors |
| B2 | 5 | Consistent spacing (4/8 px scale), aligned panel edges, equal panel padding; no overflow or overlap at 1280 × 720 **and** 1920 × 1080 (check the CSS layout logic) |
| B3 | 6 | Map craft: room outlines + labels, soft zone fills with names, beacon icons with 1–4 bars, true (hollow grey) vs estimated (solid) dots easy to tell apart, amber glow + dashed path to the bed, legend for dots and rings |
| B4 | 4 | Watch mock looks like a watch (round or rounded face, strap hint, big prompt text); caregiver mock looks like a phone notification (frame, app name, time, message) |

## C. Readability on a projector (10)
| ID | Pts | Criterion |
|---|---|---|
| C1 | 4 | Body text ≥ 16 px; distance, level and clock ≥ 32 px; `font-variant-numeric: tabular-nums` on changing numbers |
| C2 | 3 | Every text/background pair in the palette has contrast ≥ 4.5:1 (compute and list the ratios) |
| C3 | 3 | No truncated or clipped text: long zone names ("Balcony Door") and long feed lines wrap or ellipsize deliberately |

## D. Motion and feel (10)
| ID | Pts | Criterion |
|---|---|---|
| D1 | 4 | The person dots move smoothly between the 10 Hz updates (interpolation / CSS transition), with no jumping |
| D2 | 3 | Alert animations are gentle (no flashing, ≤ 1 pulse per second); `prefers-reduced-motion` turns them off |
| D3 | 3 | Every control has hover, active and focus states; Sleep Mode buttons clearly show the selected mode |

## E. Data credibility (15)
| ID | Pts | Criterion |
|---|---|---|
| E1 | 5 | Sleep timeline: legend ("Predicted" vs "Lab-scored"), stage names on the axis (Wake / Light / Deep), "now" marker, the deep-sleep band easy to spot |
| E2 | 5 | Model card in plain words: kappa, sleep-vs-wake accuracy, deep-sleep recall, and "tested on N people the model never saw" |
| E3 | 5 | All honesty labels present: "Real Apple Watch data (Sleep-Accel, PhysioNet)", "Simulated" on map/beacons, "Clock time illustrative", "Prototype — not a medical device", and the oracle label "Lab-scored stage (model pending)" when it applies |

## F. Robustness (10)
| ID | Pts | Criterion |
|---|---|---|
| F1 | 3 | A connection banner appears when the WebSocket drops, and the full state comes back after reconnecting |
| F2 | 3 | Build has no TypeScript errors or warnings; no unused dependencies in `package.json`; no `console.log` left in `src/` |
| F3 | 2 | If speech is unavailable or blocked, the caption still shows and nothing throws |
| F4 | 2 | Morning Log is grouped by episode, with times, a short icon/label per event, and how each episode ended (voice / prompt / caregiver / awake trip) |

## G. Accessibility (10)
| ID | Pts | Criterion |
|---|---|---|
| G1 | 4 | All controls are real `<button>`/`<select>` elements reachable by keyboard with a visible focus ring; arrow keys move the person when the map is focused |
| G2 | 3 | Color is never the only signal (level text, icons); `aria-live="polite"` on the status card and voice caption |
| G3 | 3 | The SVG map has `role="img"` with `<title>`/`<desc>`, or an equivalent text summary of zones and the person's position |

---

**Total: A 25 + B 20 + C 10 + D 10 + E 15 + F 10 + G 10 = 100**
