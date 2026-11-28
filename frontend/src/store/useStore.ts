import { create } from "zustand";
import type {
  Envelope,
  State,
  Layout,
  Metrics,
  Night,
  Profile,
  Sample,
  LogEvent,
  Alert,
} from "../types";
export const mock = new URLSearchParams(location.search).get("mock") === "1";
const dismissKey = `noctisguard:${mock ? "mock" : "live"}:dismissed-caregiver-alert`;
function savedDismissal() {
  try { return sessionStorage.getItem(dismissKey) || ""; } catch { return ""; }
}
type Store = {
  state: State | null;
  clock: string;
  runId: string;
  profile: Profile | null;
  layouts: Layout[];
  metrics: Metrics | null;
  nights: Night[];
  samples: Record<number, Sample>;
  logs: LogEvent[];
  feed: Envelope[];
  alert: Alert | null;
  alertId: string;
  dismissedAlertId: string;
  dismissAlert: () => void;
  connected: boolean;
  error: string;
  voice: string;
  voiceSeq: number;
  vibration: number[];
  vibrationSeq: number;
  beaconAck: { ok: boolean } | null;
  receive: (m: Envelope) => void;
};
export const useStore = create<Store>((set, get) => ({
  state: null,
  clock: "—",
  runId: "",
  profile: null,
  layouts: [],
  metrics: null,
  nights: [],
  samples: {},
  logs: [],
  feed: [],
  alert: null,
  alertId: "",
  dismissedAlertId: savedDismissal(),
  dismissAlert: () => {
    const id = get().alertId;
    if (!id) return;
    set({ dismissedAlertId: id });
    try { sessionStorage.setItem(dismissKey, id); } catch { /* This phone can still dismiss in memory. */ }
  },
  connected: false,
  error: "",
  voice: "",
  voiceSeq: 0,
  vibration: [],
  vibrationSeq: 0,
  beaconAck: null,
  receive: (m) => {
    if (m.type === "hello") {
      set({
        runId: m.payload.runId,
        profile: m.payload.profile,
        state: null,
        samples: {},
        logs: [],
        feed: [],
        alert: null,
        alertId: "",
        voice: "",
        vibration: [],
        beaconAck: null,
        error:
          m.payload.protocolVersion === 1 ? "" : "Unsupported server protocol",
      });
      return;
    }
    if (m.type === "state") {
      set({
        state: m.payload,
        clock: m.clock,
        ...(!m.payload.promptOpen ? { vibration: [] } : {}),
        ...(!m.payload.pathLight ? { voice: "" } : {}),
      });
      return;
    }
    if (m.type === "ack") {
      set({
        error: m.payload.ok ? "" : m.payload.error || "Command rejected",
        ...(["control.beacons", "control.beacons_reset"].includes(m.payload.for)
          ? { beaconAck: { ok: m.payload.ok } }
          : {}),
      });
      return;
    }
    if (m.type === "watch.epoch" || m.type === "server.prediction") {
      const p = m.payload;
      set({
        samples: {
          ...get().samples,
          [p.epoch]: { ...get().samples[p.epoch], ...p } as Sample,
        },
      });
    }
    if (m.type === "watch.command") {
      const p = m.payload;
      if (p.command === "SPEAK")
        set({ voice: p.text || "", voiceSeq: get().voiceSeq + 1 });
      if (p.command === "STOP_SPEECH") set({ voice: "" });
      if (p.command === "VIBRATE")
        set({
          vibration: p.pattern || [],
          vibrationSeq: get().vibrationSeq + 1,
        });
      if (p.command === "SHOW_PROMPT" && !p.open) set({ vibration: [] });
    }
    if (m.type === "caregiver.alert") {
      const episodeId = [...get().logs].reverse().find(e => e.type === "breach")?.episodeId;
      set({ alert: m.payload, alertId: `${get().runId}:${episodeId || `${m.payload.clock}:${m.payload.zoneId}`}` });
    }
    if (m.type === "log.event")
      set({
        logs: [...get().logs.filter((e) => e.id !== m.payload.id), m.payload],
      });
    if (!m.summary.startsWith("⏩"))
      set({ feed: [m, ...get().feed].slice(0, 50) });
  },
}));
