import React, { useEffect, useRef, useState } from "react";
import "./style.css";
import { Icon } from "./components/Icon";
import { FloorPlan } from "./components/HomeMap";
import { MiniChart, SleepChart, ModelCard } from "./components/SleepTimeline";
import { useWatchFeedback } from "./components/WatchMock";
import { useStore, mock } from "./store/useStore";
import { connect, send, reset } from "./ws/client";
import type { Point, Level } from "./types";
import type { SensorPin } from "./sensors";
const levelLabel: Record<Level, string> = {
  safe: "Monitoring",
  guide: "Voice guidance",
  wake: "Wake prompt",
  breach: "Caregiver alert",
};
export default function App() {
  const data = useStore(),
    st = data.state,
    { connected, error, voice } = data;
  useEffect(connect, []);
  const [sound, setSound] = useState(true), // voice on by default for the demo; the mute button still turns it off
    [settings, setSettings] = useState(false),
    [expanded, setExpanded] = useState(false),
    [logsOpen, setLogsOpen] = useState(false),
    [reduced, setReduced] = useState(false);
  const [sensorEditing, setSensorEditing] = useState(false),
    [draft, setDraft] = useState<SensorPin[]>([]),
    [selectedSensor, setSelectedSensor] = useState<string | null>(null);
  const editRevision = useRef(0);
  const layout = st?.layoutId || "house",
    layoutKey = layout === "flat" ? "flat" : "house";
  const currentLayout = data.layouts.find((l) => l.id === layout);
  const toPx = (p: Point) => ({ x: 35 + p.x * 60, y: 30 + p.y * 60 });
  const pos = toPx(st?.truePos || currentLayout?.start || { x: 2.23, y: 3.5 }),
    estimated = toPx(st?.estPos || st?.truePos || { x: 2.23, y: 3.5 });
  const applied = (st?.beacons || currentLayout?.beacons || []).map((b) => ({
    ...b,
    ...toPx(b),
    name: b.name || b.id,
    rssi: st?.rssi[b.id] ?? null,
  }));
  const sensors = sensorEditing ? draft : applied,
    selectedPin = sensors.find((p) => p.id === selectedSensor);
  const level = st?.level || "safe",
    active = !!st?.pathLight,
    eligible = !!st?.gate.armed,
    playing = !!st?.replay.playing,
    mode =
      st?.mode.status === "manual_on" ? "manual" : st?.mode.status || "auto";
  const ack =
      mode === "paused" &&
      data.logs.slice(-3).some((e) => e.type === "awake_confirmed"),
    scenario =
      st?.gate.decision === "awake_trip"
        ? "awake"
        : st?.scenario?.name === "redirect_works"
          ? "redirect"
          : "deep";
  const progress = st
      ? st.replay.epoch / Math.max(1, st.replay.totalEpochs - 1)
      : 0,
    clock = data.clock,
    speed = st?.replay.speed || 60,
    noise = !!st?.noise,
    distance = st?.distance ?? null;
  const hazard = layout === "house" ? "stairs" : "balcony",
    zone = currentLayout?.zones.find((z) => z.id === st?.nearestZone?.id),
    guideAt = zone?.guideAt ?? 3,
    wakeAt = zone?.wakeAt ?? 2,
    // Zone tiers from the shared layout: caution zones only ever give gentle guidance (no prompt, no alert).
    zoneTier: "safe" | "caution" | "danger" =
      !zone ? "danger" : zone.kind === "green" ? "safe" : zone.risk === "caution" ? "caution" : "danger",
    personName = data.profile?.userName || "Alex";
  const alert = data.alert,
    alertClock = alert?.clock,
    alertZone = alert?.zoneName;
  const phoneDismissed = !!alert && !!data.alertId && data.dismissedAlertId === data.alertId;
  const phoneAlert = !!alert && !phoneDismissed;
  const samples = Object.values(data.samples).sort((a, b) => a.epoch - b.epoch),
    latest = samples.filter((s) => s.hrMean !== undefined).at(-1),
    hr = latest?.hrMean?.toFixed(0) || "—",
    motion = latest?.motionStd?.toFixed(3) || "—";
  const stageBefore = st?.gate.stageBefore || "—";
  const feed = data.feed.map((e, i) => ({
    id: i,
    clock: e.clock,
    kind:
      e.to === "caregiver"
        ? "caregiver"
        : e.to === "watch"
          ? "watch"
          : "system",
    text: `${e.from} → ${e.to} · ${e.summary}`,
  }));
  const historyRows = data.logs.map((e) => ({
    id: e.id,
    clock: e.clock,
    kind: e.episodeId || "system",
    text: `${e.type === "returned_to_bed" ? "Returned to safe zone" : e.type}${e.zoneName ? " · " + e.zoneName : ""}${e.endedBy ? " · strongest intervention issued: " + e.endedBy : ""}`,
  }));
  const feedbackPaused = !playing || !connected || sensorEditing;
  const { voiceStatus, vibrating, cancelSpeech } = useWatchFeedback(
    sound,
    feedbackPaused,
  );
  useEffect(() => {
    if (data.beaconAck?.ok) setSensorEditing(false);
  }, [data.beaconAck]);
  useEffect(() => {
    setSensorEditing(false);
  }, [layout, data.runId]);
  function editSensors() {
    if (!sensorEditing) {
      useStore.setState({ beaconAck: null, error: "" });
      editRevision.current = st?.beaconsRevision || 0;
      setDraft(applied);
      setSelectedSensor(null);
      setSensorEditing(true);
      send("control.replay", { action: "pause" });
    } else {
      send("control.beacons", {
        layoutId: layout,
        baseRevision: editRevision.current,
        beacons: draft.map((p) => ({
          id: p.id,
          name: p.name,
          x: (p.x - 35) / 60,
          y: (p.y - 30) / 60,
        })),
      });
    }
  }
  function updatePin(id: string, change: Partial<SensorPin>) {
    setDraft((all) => all.map((p) => (p.id === id ? { ...p, ...change } : p)));
  }
  function movePin(id: string, p: Point) {
    updatePin(id, {
      x: Math.max(45, Math.min(745, p.x)),
      y: Math.max(45, Math.min(445, p.y)),
      rssi: null,
    });
  }
  function addPin(p: Point) {
    if (draft.length >= 24) return null;
    const id = crypto.randomUUID();
    setDraft((all) => [
      ...all,
      { id, name: `B${all.length + 1}`, x: p.x, y: p.y, rssi: null },
    ]);
    setSelectedSensor(id);
    return id;
  }
  function removePin() {
    setDraft((all) => all.filter((p) => p.id !== selectedSensor));
    setSelectedSensor(null);
  }
  const lastMove = useRef(0);
  const requestedPos = useRef(pos),
    latestPos = useRef(pos),
    lastInput = useRef(0);
  const moveTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  latestPos.current = pos;
  useEffect(() => {
    if (performance.now() - lastInput.current > 250) requestedPos.current = pos;
  }, [pos.x, pos.y]);
  useEffect(() => () => clearTimeout(moveTimer.current), []);
  useEffect(() => {
    requestedPos.current = pos;
    lastInput.current = 0;
    clearTimeout(moveTimer.current);
  }, [layout, data.runId]);
  function move(p: Point) {
    if (mock || !connected) return;
    const now = performance.now();
    requestedPos.current = p;
    lastInput.current = now;
    clearTimeout(moveTimer.current);
    const flush = () => {
      lastMove.current = performance.now();
      const target = requestedPos.current;
      send("control.move", {
        x: (target.x - 35) / 60,
        y: (target.y - 30) / 60,
      });
    };
    if (now - lastMove.current >= 50) flush();
    else moveTimer.current = setTimeout(flush, 50 - (now - lastMove.current));
  }
  function step(dx: number, dy: number) {
    const start =
      performance.now() - lastInput.current > 250
        ? latestPos.current
        : requestedPos.current;
    move({ x: start.x + dx, y: start.y + dy });
  }
  function start(s: "deep" | "awake" | "redirect") {
    send("control.scenario", {
      name:
        s === "deep"
          ? "deep_to_stairs"
          : s === "awake"
            ? "awake_trip"
            : "redirect_works",
    });
  }
  function acknowledge() {
    cancelSpeech();
    send("watch.ack_awake", {});
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setSettings(false);
        setExpanded(false);
        setSensorEditing(false);
      }
      // Buttons don't use arrow keys, so walking keeps working after clicking Play, a scenario or any other button.
      // Text fields, selects and the replay slider keep their own arrow-key behaviour.
      if (
        settings ||
        sensorEditing ||
        /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)
      )
        return;
      const d: Record<string, Point> = {
        ArrowUp: { x: 0, y: -12 },
        w: { x: 0, y: -12 },
        ArrowDown: { x: 0, y: 12 },
        s: { x: 0, y: 12 },
        ArrowLeft: { x: -12, y: 0 },
        a: { x: -12, y: 0 },
        ArrowRight: { x: 12, y: 0 },
        d: { x: 12, y: 0 },
      };
      if (d[e.key]) {
        e.preventDefault();
        step(d[e.key].x, d[e.key].y);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [settings, sensorEditing, pos.x, pos.y]);
  useEffect(() => {
    if (settings)
      document.querySelector<HTMLButtonElement>(".modal-close")?.focus();
  }, [settings]);
  return (
    <div className={`app ${reduced ? "reduce-motion" : ""}`}>
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            <Icon name="bed" size={26} />
          </div>
          <div>
            <h1>
              NoctisGuard<span className="brand-dot">.</span>
            </h1>
            <span className="brand-sub">A little guidance. A safer night.</span>
          </div>
        </div>
        <nav className="navigation" aria-label="Main">
          <span className="nav-active">Night overview</span>
          <button
            onClick={() => {
              setLogsOpen(true);
              document
                .getElementById("morning-log")
                ?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            Morning log
          </button>
        </nav>
        <div className="topbar-end">
          <span className="preview-badge">
            <span />{" "}
            {mock ? "MOCK DATA" : connected ? "LIVE REPLAY" : "RECONNECTING"}
          </span>
          <button
            className="icon-button"
            onClick={() => setSettings(true)}
            aria-label="Preview settings"
          >
            <Icon name="settings" />
          </button>
          <div className="profile-avatar" title="Alex · demo profile">
            A
          </div>
        </div>
      </header>
      <main>
        <div className="overview-heading">
          <div>
            <div className="eyebrow">YOUR NIGHT, AT A GLANCE</div>
            <h2>
              A calmer night starts here<span>.</span>
            </h2>
            <p>Follow Alex’s journey through a thoughtfully connected home.</p>
          </div>
          <div className="night-meta">
            <Icon name="moon" size={19} />
            <div>
              <strong>Recorded night</strong>
              <span>Clock time illustrative</span>
            </div>
          </div>
        </div>
        <div className="control-bar">
          <div className="mode-status">
            <span className={`status-orb ${eligible ? "" : "muted"}`} />
            <span>
              Sleep Mode{" "}
              <strong>
                {mode === "off"
                  ? "Off"
                  : mode === "paused"
                    ? "Paused"
                    : mode === "manual"
                      ? "Manual"
                      : st?.gate.armed
                        ? "Auto armed"
                        : "Auto monitoring"}
              </strong>
            </span>
            <span className="bar-divider" />
            <label className="select-wrap">
              <select
                aria-label="Sleep mode"
                disabled={mock || !connected}
                value={mode}
                onChange={(e) => {
                  send("control.mode", {
                    mode:
                      e.target.value === "manual"
                        ? "manual_on"
                        : e.target.value === "paused"
                          ? "pause"
                          : (e.target.value as "auto" | "off"),
                  });
                }}
              >
                <option value="auto">Auto</option>
                <option value="manual">Manual on</option>
                <option value="paused">Pause guidance</option>
                <option value="off">Off</option>
              </select>
              <Icon name="chevron" size={14} />
            </label>
          </div>
          <div className="replay-controls">
            <span className="replay-label">REPLAY</span>
            <span className="clock">{clock}</span>
            <button
              className="icon-button"
              title="Reset preview"
              aria-label="Reset preview"
              onClick={reset}
            >
              <Icon name="reset" size={17} />
            </button>
            <button
              className="play-control"
              aria-label={playing ? "Pause replay" : "Play replay"}
              onClick={() => {
                send("control.replay", { action: playing ? "pause" : "play" });
              }}
            >
              <Icon name={playing ? "pause" : "play"} size={16} />
            </button>
            <label className="select-wrap speed">
              <select
                aria-label="Replay speed"
                disabled={mock || !connected}
                value={speed}
                onChange={(e) =>
                  send("control.replay", {
                    action: "speed",
                    speed: Number(e.target.value),
                  })
                }
              >
                <option value="1">1×</option>
                <option value="2">2×</option>
                <option value="4">4×</option>
                <option value="60">60×</option>
                <option value="600">600×</option>
              </select>
              <Icon name="chevron" size={12} />
            </label>
            <input
              className="replay-seek"
              type="range"
              min="0"
              max="100"
              value={Math.round(progress * 100)}
              aria-label="Replay position"
              disabled={mock || !connected}
              onChange={(e) => {
                send("control.replay", {
                  action: "seek",
                  epoch: Math.floor(
                    (Number(e.target.value) / 100) *
                      Math.max(0, (st?.replay.totalEpochs || 1) - 1),
                  ),
                });
              }}
            />
          </div>
          <span className="local-label">
            <span /> {error || (!connected ? "Reconnecting…" : "Connected")}
          </span>
        </div>
        <section
          className="monitoring panel"
          aria-label="Recorded sleep monitoring"
        >
          <div className="stage-monitor">
            <div className="monitor-heading">
              <div className="section-title">
                <Icon name="moon" size={16} />
                <h3>Sleep stages</h3>
                <span className="small-label">
                  {st?.latestPrediction?.source === "oracle"
                    ? "LAB-SCORED"
                    : "RECORDED"}
                </span>
              </div>
              <div className="chart-key">
                <span>
                  <i className="purple" />
                  Reference
                </span>
                <span>
                  <i className="teal" />
                  {st?.latestPrediction?.source === "oracle"
                    ? "Lab-scored (model pending)"
                    : "Prediction · 3 classes"}
                </span>
              </div>
            </div>
            <SleepChart progress={progress} />
          </div>
          <div className="vital-monitor">
            <div className="monitor-heading">
              <div className="section-title">
                <Icon name="heart" size={16} />
                <h3>Heart rate</h3>
              </div>
              <div className="vital-value">
                {hr}
                <span>bpm</span>
              </div>
            </div>
            <MiniChart kind="heart" progress={progress} />
            <div className="chart-bottom">
              <span>Recorded samples</span>
              <span>Sleep-Accel · recorded</span>
              <span>{clock}</span>
            </div>
          </div>
          <div className="vital-monitor">
            <div className="monitor-heading">
              <div className="section-title">
                <Icon name="activity" size={17} />
                <h3>Movement</h3>
              </div>
              <div className="vital-value mint">
                {motion}
                <span>g</span>
              </div>
            </div>
            <MiniChart kind="motion" progress={progress} />
            <div className="chart-bottom">
              <span>Recorded samples</span>
              <span>Sleep-Accel · recorded</span>
              <span>{clock}</span>
            </div>
          </div>
        </section>
        <div className="workspace">
          <section className="home-panel panel">
            <div className="panel-heading">
              <div className="section-title">
                <span className="title-icon">
                  <Icon name="home" />
                </span>
                <div>
                  <h3>Home simulator</h3>
                  <span className="muted-text">
                    A familiar space. An extra layer of care.
                  </span>
                </div>
              </div>
              <div className="map-tools">
                <button
                  className={`sensor-edit-button ${sensorEditing ? "selected" : ""}`}
                  aria-pressed={sensorEditing}
                  onClick={editSensors}
                  disabled={mock || !connected}
                >
                  <Icon name="signal" size={14} />
                  {sensorEditing ? "Done editing" : "Sensor pins"}
                </button>
                <label className="select-wrap layout-select">
                  <select
                    aria-label="Home layout"
                    disabled={sensorEditing || !connected}
                    value={layout}
                    onChange={(e) => {
                      setSensorEditing(false);
                      send("control.layout", { id: e.target.value });
                    }}
                  >
                    <option value="house">House with stairs</option>
                    <option value="flat">Flat with balcony</option>
                  </select>
                  <Icon name="chevron" size={14} />
                </label>
                <span className="view-badge">2D</span>
              </div>
            </div>
            {sensorEditing && (
              <section className="sensor-editor" aria-label="Sensor editor">
                <div className="sensor-editor-heading">
                  <div>
                    <strong>Place your sensors</strong>
                    <p>
                      Click the map to add a pin. Drag a pin to reposition it,
                      or use its arrow keys.
                    </p>
                  </div>
                  <span>{sensors.length}/24 pins</span>
                </div>
                <div className="sensor-editor-controls">
                  <label>
                    Selected sensor
                    <select
                      aria-label="Selected sensor"
                      value={selectedPin?.id || ""}
                      onChange={(e) =>
                        setSelectedSensor(e.target.value || null)
                      }
                    >
                      <option value="">Select a pin</option>
                      {sensors.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name || "Unnamed sensor"}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Name
                    <input
                      aria-label="Sensor name"
                      maxLength={16}
                      disabled={!selectedPin || draft.length <= 3}
                      value={selectedPin?.name || ""}
                      placeholder="Select a pin"
                      onChange={(e) =>
                        selectedPin &&
                        updatePin(selectedPin.id, { name: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    X · m
                    <input
                      aria-label="Sensor X position in meters"
                      type="number"
                      step="0.1"
                      min="0.17"
                      max="11.83"
                      disabled={!selectedPin || draft.length <= 3}
                      value={
                        selectedPin
                          ? Number(((selectedPin.x - 35) / 60).toFixed(2))
                          : ""
                      }
                      onChange={(e) => {
                        if (
                          selectedPin &&
                          e.target.value !== "" &&
                          Number.isFinite(e.target.valueAsNumber)
                        )
                          movePin(selectedPin.id, {
                            x: 35 + e.target.valueAsNumber * 60,
                            y: selectedPin.y,
                          });
                      }}
                    />
                  </label>
                  <label>
                    Y · m
                    <input
                      aria-label="Sensor Y position in meters"
                      type="number"
                      step="0.1"
                      min="0.28"
                      max="6.92"
                      disabled={!selectedPin || draft.length <= 3}
                      value={
                        selectedPin
                          ? Number(((selectedPin.y - 30) / 60).toFixed(2))
                          : ""
                      }
                      onChange={(e) => {
                        if (
                          selectedPin &&
                          e.target.value !== "" &&
                          Number.isFinite(e.target.valueAsNumber)
                        )
                          movePin(selectedPin.id, {
                            x: selectedPin.x,
                            y: 30 + e.target.valueAsNumber * 60,
                          });
                      }}
                    />
                  </label>
                  <button
                    className="pin-add"
                    disabled={sensors.length >= 24}
                    onClick={() => addPin({ x: 390, y: 285 })}
                  >
                    + Add pin
                  </button>
                  <button
                    className="pin-remove"
                    disabled={!selectedPin || draft.length <= 3}
                    onClick={removePin}
                  >
                    Remove pin
                  </button>
                </div>
                <div className="sensor-editor-footer">
                  <span role="status">
                    {error ||
                      `Done editing applies sensors to server · ${layout === "house" ? "House" : "Flat"}`}
                    {sensors.length >= 24 ? " · Pin limit reached" : ""}
                  </span>
                  <button
                    onClick={() => {
                      send("control.beacons_reset", {
                        layoutId: layout,
                        baseRevision: st?.beaconsRevision || 0,
                      });
                      setSelectedSensor(null);
                    }}
                  >
                    Restore default pins
                  </button>
                </div>
                <p className="sensor-disclaimer">
                  Sensor drafts apply together on Done editing. Use 3–24
                  spread-out sensors. New and moved pins show “—” until applied.
                </p>
              </section>
            )}
            <div className="map-and-status">
              <div className="map-main">
                <FloorPlan
                  sensors={sensors}
                  editing={sensorEditing}
                  selected={selectedSensor}
                  onSelect={setSelectedSensor}
                  onAdd={addPin}
                  onSensorMove={movePin}
                  pos={pos}
                  level={level}
                  layout={layout}
                  noise={noise}
                  guidance={!!st?.pathLight}
                  onMove={move}
                  estimated={estimated}
                  expanded={expanded}
                  onExpand={() => setExpanded(!expanded)}
                />
                <div className="map-legend">
                  <span>
                    <i className="legend-box safe" />
                    Safe zone
                  </span>
                  <span>
                    <i className="legend-box caution" />
                    Caution zone
                  </span>
                  <span>
                    <i className="legend-box danger" />
                    Danger zone
                  </span>
                  <span>
                    <i className="legend-beacon" />
                    BLE beacon
                  </span>
                  <span>
                    <i className="legend-position" />
                    Estimated
                  </span>
                  <span>
                    <i className="legend-position true" />
                    True position
                  </span>
                </div>
              </div>
              <aside
                data-testid="status-decision"
                className={`risk-card level-${level}`}
                aria-label="Current situation"
              >
                <div className="risk-heading">
                  <span className="small-dot" />
                  <h4>Current situation</h4>
                </div>
                <span className="risk-caption">
                  Distance to {st?.nearestZone?.name || hazard}
                </span>
                <div className="distance-value">
                  {distance === null ? "—" : distance.toFixed(1)}
                  <span>m</span>
                </div>
                <div className={`level-pill ${level}`}>
                  <Icon
                    name={
                      level === "safe"
                        ? "shield"
                        : level === "breach"
                          ? "bell"
                          : "activity"
                    }
                    size={14}
                  />
                  {levelLabel[level]}
                </div>
                <div className="context-row">
                  <span>Pre-exit stage</span>
                  <strong className={scenario === "awake" ? "" : "lavender"}>
                    <Icon
                      name={scenario === "awake" ? "sun" : "moon"}
                      size={13}
                    />
                    {stageBefore}
                  </strong>
                </div>
                <div className="context-row">
                  <span>Current state</span>
                  <strong>
                    {ack
                      ? "Acknowledged"
                      : st?.gate.decision === "awake_trip"
                        ? "Awake trip"
                        : st?.gate.decision === "suspected_episode"
                          ? "Suspected episode"
                          : "Monitoring"}
                  </strong>
                </div>
                {zone && zoneTier !== "safe" && (
                  <div className="context-row" title={zone.hazard || undefined}>
                    <span>Zone</span>
                    <strong className={`zone-tier-text ${zoneTier}`}>
                      {zone.name} · {zoneTier === "caution" ? "Caution" : "Danger"}
                    </strong>
                  </div>
                )}
                {zone?.hazard && zoneTier !== "safe" && (
                  <p className="zone-hazard-note">{zone.hazard}</p>
                )}
                <div className="escalation">
                  <div className={active ? "completed" : ""}>
                    <span className="step-icon">
                      <Icon name={active ? "check" : "volume"} size={12} />
                    </span>
                    <div>
                      <strong>Guide gently</strong>
                      <small>
                        Specific voice guidance + path lighting · {guideAt} m
                      </small>
                    </div>
                  </div>
                  <div
                    className={
                      zoneTier === "caution"
                        ? "not-applicable"
                        : st?.promptOpen
                          ? "current"
                          : ""
                    }
                  >
                    <span className="step-icon">
                      <Icon name="watch" size={12} />
                    </span>
                    <div>
                      <strong>Check in</strong>
                      <small>
                        {zoneTier === "caution"
                          ? "Not used in caution zones"
                          : `Vibration + prompt · ${wakeAt} m`}
                      </small>
                    </div>
                  </div>
                  <div
                    className={
                      zoneTier === "caution" && !alert
                        ? "not-applicable"
                        : alert
                          ? "alerted"
                          : ""
                    }
                  >
                    <span className="step-icon">
                      <Icon name="bell" size={12} />
                    </span>
                    <div>
                      <strong>Notify caregiver</strong>
                      <small>
                        {alert
                          ? "Demo alert triggered"
                          : zoneTier === "caution"
                            ? "Only for danger zones"
                            : "On entering the danger zone"}
                      </small>
                    </div>
                  </div>
                </div>
                <div className="risk-note">
                  <Icon name="info" size={13} />
                  <span>
                    Simulation thresholds, not validated safety distances.
                  </span>
                </div>
              </aside>
            </div>
            <div className="map-interaction">
              <div className="move-controls">
                <div className="dpad">
                  <button
                    disabled={mock || sensorEditing || !connected}
                    aria-label="Move up"
                    onClick={() => step(0, -15)}
                  >
                    ↑
                  </button>
                  <div>
                    <button
                      disabled={mock || sensorEditing || !connected}
                      aria-label="Move left"
                      onClick={() => step(-15, 0)}
                    >
                      ←
                    </button>
                    <button
                      disabled={mock || sensorEditing || !connected}
                      aria-label="Move down"
                      onClick={() => step(0, 15)}
                    >
                      ↓
                    </button>
                    <button
                      disabled={mock || sensorEditing || !connected}
                      aria-label="Move right"
                      onClick={() => step(15, 0)}
                    >
                      →
                    </button>
                  </div>
                </div>
                <span>
                  <strong>Move Alex</strong>
                  <small>Arrow keys, WASD or drag</small>
                </span>
              </div>
              <div className="interaction-note">
                <Icon name="info" size={14} />
                <span>Walls & furniture block movement</span>
              </div>
              <label className="toggle-label">
                <input
                  type="checkbox"
                  checked={noise}
                  disabled={mock || !connected}
                  onChange={(e) =>
                    send("control.noise", { realistic: e.target.checked })
                  }
                />
                <span className="toggle" />
                <span>Signal noise</span>
              </label>
            </div>
          </section>
          <aside className="device-column">
            <section className="devices-panel panel">
              <div className="panel-heading">
                <div className="section-title">
                  <Icon name="signal" size={17} />
                  <h3>Connected care</h3>
                </div>
                <span className="small-label">VIRTUAL DEVICES</span>
              </div>
              <div className="devices">
                <div className="watch-column">
                  <span className="device-caption">
                    <Icon name="watch" size={13} />
                    Alex’s band
                  </span>
                  <div
                    className={`watch-device ${vibrating ? "vibrating" : ""}`}
                  >
                    <div className="watch-strap top" />
                    <div className="watch-strap bottom" />
                    <div className="watch-crown" />
                    <div className="watch-body">
                      <div data-testid="watch-prompt" className="watch-screen">
                        <div className="watch-status">
                          <span>{clock.slice(0, 5)}</span>
                          <span className="battery" />
                        </div>
                        <div
                          className={`watch-symbol ${active ? "amber" : ""}`}
                        >
                          <Icon
                            name={ack ? "check" : active ? "steps" : "moon"}
                            size={27}
                          />
                        </div>
                        <strong>
                          {ack ? (
                            <>
                              You’re awake.
                              <br />
                              Take your time.
                            </>
                          ) : !!st?.promptOpen ? (
                            <>
                              Are you
                              <br />
                              awake?
                            </>
                          ) : level === "guide" ? (
                            <>
                              Turn around.
                              <br />
                              Back to bed.
                            </>
                          ) : (
                            <>
                              Rest easy,
                              <br />
                              {personName}.
                            </>
                          )}
                        </strong>
                        <span className="watch-detail">
                          {ack
                            ? "Guidance paused"
                            : !!st?.promptOpen
                              ? feedbackPaused
                                ? "Feedback paused"
                                : "Vibration simulated"
                              : level === "guide"
                                ? `Voice guidance · ${zone?.name || "nearby"}`
                                : `${hr} bpm · Monitoring`}
                        </span>
                        {!ack && !!st?.promptOpen ? (
                          <button
                            className="awake-button"
                            onClick={acknowledge}
                          >
                            I’m awake
                          </button>
                        ) : (
                          <div className="watch-dots">
                            <i />
                            <i />
                            <i />
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                  <span className="device-bottom">
                    <span className="small-dot" />
                    Simulated band
                  </span>
                </div>
                <div className="phone-column">
                  <span className="device-caption">
                    <Icon name="phone" size={13} />
                    Sam’s phone
                  </span>
                  <div data-testid="caregiver-card" className="phone-device">
                    <div className="phone-island" />
                    <div className="phone-status">
                      <span>{clock.slice(0, 5)}</span>
                      <Icon name="signal" size={11} />
                    </div>
                    <div className="phone-app">
                      <div className="phone-app-logo">
                        <Icon name="bed" size={14} />
                        NoctisGuard
                      </div>
                      <span className="phone-greeting">ALEX’S NIGHT</span>
                      <div className={`phone-shield ${phoneAlert ? "alerted" : ""}`}>
                        <Icon name={phoneAlert ? "bell" : "shield"} size={26} />
                      </div>
                      <strong>
                        {phoneAlert ? "Check on Alex" : "Keeping watch"}
                      </strong>
                      <p>
                        {phoneDismissed ? "Alert dismissed on this phone. Monitoring continues." : alert
                          ? `Alex reached ${alertZone}. Simulated alert at ${alertClock}.`
                          : "You’ll see an alert here if Alex enters a danger zone."}
                      </p>
                      {phoneAlert ? <button className="phone-notice alerted" onClick={data.dismissAlert} aria-label="Dismiss caregiver alert">
                        <Icon name="check" size={12} /> Dismiss alert
                      </button> : <div className="phone-notice" role="status">
                        <Icon name="check" size={12} />
                        {phoneDismissed ? "Alert dismissed" : "No alert triggered"}
                      </div>}
                      <div className="phone-footer">
                        {alertClock || "Notifications simulated"}
                      </div>
                    </div>
                    <div className="phone-home" />
                  </div>
                  <span className="device-bottom">
                    <span className="small-dot" />
                    Simulated phone
                  </span>
                </div>
              </div>
              <div data-testid="voice-caption" className="voice-caption">
                <Icon name="volume" size={16} />
                <div>
                  <span role="status">
                    WATCH GUIDANCE ·{" "}
                    {!sound
                      ? "Voice off"
                      : feedbackPaused
                        ? "Paused"
                        : !active
                          ? "Voice ready"
                          : voiceStatus}
                  </span>
                  <p>{voice || "Ready when a little guidance is needed."}</p>
                </div>
                <button
                  className={`icon-button ${sound ? "sound-on" : ""}`}
                  aria-label={
                    sound ? "Mute spoken guidance" : "Enable spoken guidance"
                  }
                  aria-pressed={sound}
                  onClick={() => {
                    if (sound) cancelSpeech();
                    setSound(!sound);
                  }}
                >
                  <Icon name={sound ? "volume" : "close"} size={13} />
                </button>
              </div>
            </section>
            <section className="feed-panel panel">
              <div className="panel-heading">
                <div className="section-title">
                  <Icon name="activity" size={16} />
                  <h3>Live event feed</h3>
                </div>
                <span className="live-dot">DEMO</span>
              </div>
              <div className="flow-strip">
                <Icon name="watch" size={14} />
                <span>Watch</span>
                <span className="flow-line" />
                <span className="server-icon">▤</span>
                <span>Simulator</span>
                <span className="flow-line" />
                <Icon name="phone" size={14} />
              </div>
              <div
                data-testid="message-feed"
                className="feed-list"
                role="log"
                aria-label="Demo event feed"
              >
                {feed.map((e) => (
                  <div className="feed-item" key={e.id}>
                    <time>{e.clock}</time>
                    <span className={`event-icon ${e.kind}`}>
                      <Icon
                        name={
                          e.kind === "watch"
                            ? "watch"
                            : e.kind === "caregiver"
                              ? "bell"
                              : "shield"
                        }
                        size={13}
                      />
                    </span>
                    <span>{e.text}</span>
                  </div>
                ))}
                {!feed.length && (
                  <div className="empty-feed">
                    Timeline moved. New demo events will appear here.
                  </div>
                )}
              </div>
            </section>
          </aside>
        </div>
        <section className="scenarios panel">
          <div className="scenario-intro">
            <span className="title-icon">
              <Icon name="play" size={17} />
            </span>
            <div>
              <h3>Explore a scenario</h3>
              <p>See how a little guidance can help.</p>
            </div>
          </div>
          <div className="scenario-buttons">
            <button
              disabled={!connected || sensorEditing || !!st?.scenario}
              className={`scenario-button ${scenario === "deep" ? "selected" : ""}`}
              onClick={() => start("deep")}
            >
              <Icon name="moon" />
              <span>
                <strong>Deep sleep → {hazard}</strong>
                <small>Watch the escalation</small>
              </span>
              <Icon name="arrow" size={16} />
            </button>
            <button
              disabled={!connected || sensorEditing || !!st?.scenario}
              className={`scenario-button ${scenario === "awake" ? "selected" : ""}`}
              onClick={() => start("awake")}
            >
              <Icon name="steps" />
              <span>
                <strong>Awake trip</strong>
                <small>A routine nighttime walk</small>
              </span>
              <Icon name="arrow" size={16} />
            </button>
            <button
              disabled={!connected || sensorEditing || !!st?.scenario}
              className={`scenario-button ${scenario === "redirect" ? "selected" : ""}`}
              onClick={() => start("redirect")}
            >
              <Icon name="reset" />
              <span>
                <strong>Gentle redirection</strong>
                <small>A return toward the bed</small>
              </span>
              <Icon name="arrow" size={16} />
            </button>
          </div>
        </section>
        <section
          className="morning-panel panel"
          data-testid="log-list"
          id="morning-log"
        >
          <div className="panel-heading">
            <div className="section-title">
              <Icon name="sun" size={18} />
              <div>
                <h3>Morning log</h3>
                <span className="muted-text">
                  Small moments, a clearer picture.
                </span>
              </div>
            </div>
            <button
              className="text-button"
              onClick={() => setLogsOpen(!logsOpen)}
            >
              {logsOpen ? "Show less" : "View full log"}
              <Icon name={logsOpen ? "chevron" : "arrow"} size={14} />
            </button>
          </div>
          <div className="morning-content">
            <div className="summary-stat">
              <span>DEMO EVENTS</span>
              <strong>{data.logs.length.toString().padStart(2, "0")}</strong>
            </div>
            <div className="summary-stat">
              <span>LAST INTERVENTION</span>
              <strong className="stat-text">{levelLabel[level]}</strong>
            </div>
            <div className="summary-stat">
              <span>CAREGIVER ALERT</span>
              <strong className={`stat-text ${alert ? "amber-text" : "mint"}`}>
                {alert ? "Triggered · demo" : "Not triggered"}
              </strong>
            </div>
            <div className="provenance">
              <Icon name="info" size={17} />
              <p>
                <strong>Recorded data, simulated safety.</strong> Sleep-Accel
                Apple Watch replay. Movement, BLE and interventions are
                simulated. <ModelCard />
              </p>
            </div>
          </div>
          {logsOpen && (
            <div className="history-table">
              <div className="history-row history-header">
                <span>REPLAY TIME</span>
                <span>SOURCE</span>
                <span>EVENT</span>
              </div>
              {historyRows.map((e) => (
                <div className="history-row" key={e.id}>
                  <time>{e.clock}</time>
                  <span>{e.kind}</span>
                  <span>{e.text}</span>
                </div>
              ))}
              {!feed.length && <p>No events in this preview segment.</p>}
            </div>
          )}
        </section>
        <footer>
          <span>
            <Icon name="shield" size={13} />
            Prototype only · Not a medical device
          </span>
          <span>
            Made for calmer nights<span className="footer-spark">✧</span>
          </span>
          <span>Selected demo moments · Not clinical sleepwalking events</span>
        </footer>
      </main>
      {settings && (
        <div className="modal-backdrop" onClick={() => setSettings(false)}>
          <section
            className="settings-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="settings-title"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => {
              if (e.key === "Tab") {
                const nodes =
                  e.currentTarget.querySelectorAll<HTMLElement>("button,input,select");
                const first = nodes[0],
                  last = nodes[nodes.length - 1];
                if (e.shiftKey && document.activeElement === first) {
                  e.preventDefault();
                  last.focus();
                } else if (!e.shiftKey && document.activeElement === last) {
                  e.preventDefault();
                  first.focus();
                }
              }
            }}
          >
            <button
              className="modal-close icon-button"
              onClick={() => setSettings(false)}
              aria-label="Close settings"
            >
              <Icon name="close" />
            </button>
            <span className="eyebrow">YOUR LOCAL SANDBOX</span>
            <h2 id="settings-title">Preview settings</h2>
            <p>
              Recorded sleep data with simulated location and interventions.
              Sound is optional.
            </p>
            <label className="settings-row">
              <span>
                <strong>Spoken guidance</strong>
                <small>Use your browser’s voice, when available.</small>
              </span>
              <input
                type="checkbox"
                checked={sound}
                onChange={(e) => {
                  setSound(e.target.checked);
                  if (!e.target.checked) cancelSpeech();
                }}
              />
            </label>
            <label className="settings-row">
              <span>
                <strong>Reduce motion</strong>
                <small>Limit decorative animations.</small>
              </span>
              <input
                type="checkbox"
                checked={reduced}
                onChange={(e) => setReduced(e.target.checked)}
              />
            </label>
            <label className="settings-row">
              <span>
                <strong>Recorded night</strong>
                <small>Another held-out night starts a new run.</small>
              </span>
              <select
                aria-label="Recorded night"
                disabled={mock || !connected || data.nights.length < 2}
                value={st?.replay.nightId || ""}
                onChange={(e) => {
                  send("control.night", { subjectId: e.target.value });
                  setSettings(false);
                }}
              >
                {data.nights.map((n) => (
                  <option key={n.subjectId} value={n.subjectId}>
                    {n.subjectId} · {((n.epochs * 30) / 3600).toFixed(1)} h
                  </option>
                ))}
              </select>
            </label>
            <div className="settings-row">
              <span>
                <strong>Walk a recorded moment</strong>
                <small>Jump, then use the map or arrow keys.</small>
              </span>
              <div>
                {(["deep", "awake"] as const).map((moment) => (
                  <button
                    key={moment}
                    className="text-button"
                    disabled={mock || !connected}
                    onClick={() => {
                      clearTimeout(moveTimer.current);
                      lastInput.current = 0;
                      send("control.jump", { moment });
                      setSettings(false);
                    }}
                  >
                    {moment === "deep" ? "Jump to deep sleep" : "Jump to awake"}{" "}
                    ·{" "}
                    {data.nights
                      .find((n) => n.subjectId === st?.replay.nightId)
                      ?.moments?.[moment].clock.slice(0, 5) || "—"}
                  </button>
                ))}
              </div>
            </div>
            <div className="settings-note">
              <Icon name="shield" />
              <span>
                Sensor configuration and night history are saved by the local
                server. Caregiver notifications are simulated.
              </span>
            </div>
            <button className="modal-done" onClick={() => setSettings(false)}>
              Back to the night
            </button>
          </section>
        </div>
      )}
    </div>
  );
}
