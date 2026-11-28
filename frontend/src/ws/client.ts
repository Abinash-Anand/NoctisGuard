import { useStore, mock } from "../store/useStore";
import layoutsData from "../../../contracts/layouts.json";
import type {
  Controls,
  Envelope,
  Layout,
  Metrics,
  Night,
  Sample,
  LogEvent,
  Profile,
} from "../types";
const fixtures = import.meta.glob("../../../contracts/fixtures/**/*.json");
let socket: WebSocket | null = null,
  timer: ReturnType<typeof setTimeout> | undefined,
  closed = false,
  attempt = 0,
  generation = 0;
let bootstrapOnState = false,
  pendingSeek = false;
let frames: { t: number; msg: Envelope }[] = [],
  index = 0,
  elapsed = 0,
  paused = false,
  last = 0,
  mockLoad = 0;
async function fixture<T>(name: string): Promise<T> {
  const f = fixtures[`../../../contracts/fixtures/${name}.json`];
  if (!f) throw Error("Fixture unavailable");
  return ((await f()) as { default: T }).default;
}
export async function api<T>(path: string, post = false): Promise<T> {
  if (mock) {
    if (path.startsWith("layouts")) return layoutsData as T;
    if (path.startsWith("timeline"))
      return { runId: useStore.getState().runId, samples: [] } as T;
    return fixture<T>("api/" + path.split("?")[0]);
  }
  const r = await fetch("/api/" + path, { method: post ? "POST" : "GET" });
  if (!r.ok) throw Error(`Server request failed (${r.status})`);
  return r.json();
}
async function bootstrap(run: string, token: number) {
  try {
    const [history, timeline] = await Promise.all([
      api<{ runId: string; events: LogEvent[] }>(
        `history?run=${encodeURIComponent(run)}`,
      ),
      api<{ runId: string; samples: Sample[] }>(
        `timeline?run=${encodeURIComponent(run)}`,
      ),
    ]);
    if (closed || generation !== token || useStore.getState().runId !== run)
      return;
    useStore.setState((s) => ({
      logs: [
        ...new Map(
          [...history.events, ...s.logs].map((e) => [e.id, e]),
        ).values(),
      ],
      samples: {
        ...Object.fromEntries(timeline.samples.map((e) => [e.epoch, e])),
        ...s.samples,
      },
    }));
  } catch (e) {
    if (!closed && generation === token && useStore.getState().runId === run)
      useStore.setState({ error: String(e) });
  }
}
async function metadata() {
  try {
    const [layouts, metrics, nights, profile] = await Promise.all([
      api<Layout[]>("layouts"),
      api<Metrics>("metrics"),
      api<Night[]>("nights"),
      api<Profile>("profile"),
    ]);
    if (!closed) useStore.setState({ layouts, metrics, nights, profile });
  } catch (e) {
    if (!closed) useStore.setState({ error: String(e) });
  }
}
function receive(m: Envelope) {
  if (
    ![
      "hello",
      "state",
      "watch.epoch",
      "server.prediction",
      "watch.command",
      "caregiver.alert",
      "log.event",
      "ack",
    ].includes(m.type)
  )
    return;
  if (m.type === "ack" && m.payload.ok && !mock) {
    if (m.payload.for === "control.scenario") bootstrapOnState = true;
    if (m.payload.for === "control.replay" && pendingSeek) {
      pendingSeek = false;
      void bootstrap(useStore.getState().runId, ++generation);
    }
    if (m.payload.for === "control.jump")
      void bootstrap(useStore.getState().runId, ++generation);
  }
  useStore.getState().receive(m);
  if (m.type === "state" && bootstrapOnState) {
    bootstrapOnState = false;
    void bootstrap(useStore.getState().runId, ++generation);
  }
  if (m.type === "hello" && !mock) {
    bootstrapOnState = pendingSeek = false;
    generation++;
    void bootstrap(m.payload.runId, generation);
  }
  if (
    m.type === "state" &&
    m.payload.episode?.caregiverAlerted &&
    !useStore.getState().alert
  ) {
    const st = m.payload,
      log = [...useStore.getState().logs]
        .reverse()
        .find(
          (e) =>
            e.type === "caregiver_alerted" && e.episodeId === st.episode?.id,
        );
    if (log)
      useStore.setState({
        alertId: `${useStore.getState().runId}:${log.episodeId || `${log.clock}:${st.nearestZone?.id || ""}`}`,
        alert: {
          userName: useStore.getState().profile?.userName || "Alex",
          caregiverName: useStore.getState().profile?.caregiver.name || "Sam",
          zoneId: st.nearestZone?.id || "",
          zoneName: log.zoneName || st.nearestZone?.name || "danger zone",
          clock: log.clock,
        },
      });
  }
}
async function playFixture(name: string) {
  const token = ++mockLoad;
  clearTimeout(timer);
  useStore.setState({ connected: false });
  let data: { t: number; msg: Envelope }[];
  try {
    data = await fixture<{ t: number; msg: Envelope }[]>(name);
  } catch (e) {
    if (!closed && token === mockLoad) useStore.setState({ error: String(e) });
    return;
  }
  if (token !== mockLoad || closed) return;
  useStore.setState({ connected: true, error: "" });
  frames = data;
  useStore.setState({ samples: {}, alert: null, voice: "", vibration: [] });
  index = 0;
  elapsed = 0;
  paused = false;
  last = performance.now();
  clearTimeout(timer);
  const tick = () => {
    if (closed) return;
    const now = performance.now();
    if (!paused) elapsed += now - last;
    last = now;
    while (index < frames.length && frames[index].t <= elapsed)
      receive(frames[index++].msg);
    if (index < frames.length) timer = setTimeout(tick, 25);
  };
  tick();
}
export function connect() {
  closed = false;
  void metadata();
  if (mock) {
    useStore.setState({ connected: true });
    void playFixture("night_start");
    return disconnect;
  }
  const open = () => {
    if (closed) return;
    socket = new WebSocket(
      `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`,
    );
    const current = socket;
    socket.onopen = () => {
      if (current !== socket) return;
      attempt = 0;
      void metadata();
      useStore.setState({ connected: true, error: "" });
    };
    socket.onmessage = (e) => {
      if (current !== socket) return;
      try {
        const m = JSON.parse(e.data);
        if (m && typeof m.type === "string" && m.payload) receive(m);
      } catch {
        useStore.setState({ error: "Invalid server message" });
      }
    };
    socket.onclose = () => {
      if (current !== socket) return;
      useStore.setState({ connected: false, voice: "", vibration: [] });
      if (!closed)
        timer = setTimeout(open, Math.min(5000, 1000 * 2 ** attempt++));
    };
    socket.onerror = () => current.close();
  };
  open();
  return disconnect;
}
function disconnect() {
  closed = true;
  generation++;
  mockLoad++;
  clearTimeout(timer);
  if (socket) {
    socket.onclose = null;
    socket.onopen = null;
    socket.onmessage = null;
    socket.onerror = null;
    socket.close();
    socket = null;
  }
  useStore.setState({ connected: false, voice: "", vibration: [] });
}
export function send<K extends keyof Controls>(type: K, payload: Controls[K]) {
  if (mock) {
    const p = payload as Record<string, unknown>;
    if (type === "control.scenario") {
      const flat = useStore.getState().state?.layoutId === "flat";
      const name = flat
        ? (
            {
              deep_to_stairs: "flat_balcony",
              awake_trip: "flat_awake",
              redirect_works: "flat_redirect",
            } as Record<string, string>
          )[String(p.name)] || String(p.name)
        : String(p.name);
      void playFixture(name);
    } else if (type === "watch.ack_awake")
      void playFixture(
        useStore.getState().state?.layoutId === "flat"
          ? "flat_ack"
          : "ack_awake",
      );
    else if (
      type === "control.replay" &&
      (p.action === "pause" || p.action === "play")
    ) {
      paused = p.action === "pause";
      const st = useStore.getState().state;
      if (st)
        useStore.setState({
          state: { ...st, replay: { ...st.replay, playing: !paused } },
        });
    } else if (type === "control.layout") {
      void playFixture(p.id === "flat" ? "flat_start" : "night_start");
    } else
      useStore.setState({
        error: "Recorded mock: this control requires the live backend",
      });
    return;
  }
  if (socket?.readyState !== WebSocket.OPEN) {
    useStore.setState({ error: "Reconnecting — command not sent" });
    return;
  }
  if (
    type === "control.scenario" ||
    type === "control.jump" ||
    (type === "control.replay" &&
      (payload as Controls["control.replay"]).action === "seek")
  ) {
    generation++;
    useStore.setState({ samples: {}, voice: "", vibration: [], alert: null });
  }
  if (
    type === "control.replay" &&
    (payload as Controls["control.replay"]).action === "seek"
  )
    pendingSeek = true;
  socket.send(
    JSON.stringify({
      type,
      payload,
      from: type === "watch.ack_awake" ? "watch" : "ui",
      to: "server",
      clock: "",
      seq: 0,
      summary: "",
    }),
  );
}
export async function reset() {
  if (mock) {
    void playFixture("night_start");
    return;
  }
  try {
    await api("reset", true);
  } catch (e) {
    useStore.setState({ error: String(e) });
  }
}
