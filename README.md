# NoctisGuard

**A sleepwalking safety prototype.** A (simulated) smartwatch streams **real recorded Apple Watch sleep data**; a model decides
whether the person is asleep; if they get up from deep sleep and head toward a hazard, the system **guides them back to bed with
calm spoken directions**, wakes them gently if they get close, and **alerts a caregiver** only if they reach the hazard.

> Prototype only. Not a medical device. Movement, Bluetooth beacons, the watch and the caregiver phone are simulated.

## Run it

### With Docker (recommended)
```sh
docker compose up --build
```
Open **http://localhost:8090** (set `NOCTIS_UI_PORT` to use another port). The backend's developer console is at http://localhost:8000/dev.
Night history and saved sensor pins are kept in the `noctis-data` volume. Stop with `Ctrl+C` (or `docker compose down`).

### Without Docker (Windows, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
npm --prefix frontend ci
.\start.ps1
```
Backend on http://localhost:8000, front end on http://localhost:5173. `?mock=1` replays recorded sessions without a backend.

## Try the demo
1. **Play** the night: real sleep data streams in, the model predicts each 30-second epoch, Sleep Mode arms itself.
2. **Deep sleep → stairs**: gets up from deep sleep → guidance → "Are you awake?" → caregiver alert at the hazard.
3. **Awake trip**: the same walk after being awake → nothing fires (no false alarm).
4. **Redirect**: the voice turns the person around → "Well done… lie down and rest now."
5. Or jump to the deep-sleep / awake moment (Settings) and walk the person yourself with the arrow keys.

## How it works
| Part | What it does |
|---|---|
| Virtual watch | Replays a held-out night of the Sleep-Accel dataset (heart rate + motion) and simulates beacon signals |
| Sleep model | Gradient-boosted classifier on trailing-window features, predicts wake / light / deep every 30 s |
| Sleep gate | Arms Sleep Mode after steady sleep; decides on getting up whether it's a suspected episode or an awake trip |
| Positioning | Estimates position from simulated BLE beacon signal strengths (~1 m error with realistic noise) |
| Safety engine | Zones in tiers (safe / caution / danger), guide → wake → caregiver alert, with specific spoken guidance |
| Front end | React dashboard: home map, watch, caregiver phone, live message feed, sleep timeline, morning log |

The backend is authoritative; the front end only displays its state. The full message contract is in
[`contracts/protocol.md`](contracts/protocol.md).

## Honest numbers
Evaluated on people the model never saw (GroupKFold by subject, 30 subjects, past-only preprocessing):
**kappa 0.476**, **sleep/wake balanced accuracy 76.9%** (an always-"asleep" guess scores 91.5% plain accuracy, so plain accuracy
is not the headline), deep-sleep recall 56.8%. These measure sleep staging, **not** sleepwalking detection: no public dataset
contains sleepwalking recorded on a wearable. Demo moments were selected from held-out nights to show the behaviour.

## Data
Walch, O., Huang, Y., Forger, D., & Goldstein, C. (2019). *Motion and heart rate from a wrist-worn wearable and labeled sleep
from polysomnography* (v1.0.0). PhysioNet. ODC-By 1.0. The raw data is not in this repository (`bash scripts/get-data.sh`
downloads it if you want to retrain); the trained model and three held-out nights are.

## Repository
`backend/` FastAPI + simulation + model · `frontend/` React app · `contracts/` shared protocol, layouts, recorded fixtures ·
`scripts/verify.sh all` runs every check (unit tests, WebSocket smoke test, front-end build).
