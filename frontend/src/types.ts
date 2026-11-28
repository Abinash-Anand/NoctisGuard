export type Point = { x: number; y: number };
export type Stage = "wake" | "light" | "deep";
export type ScenarioName = "deep_to_stairs" | "awake_trip" | "redirect_works";
export type Level = "safe" | "guide" | "wake" | "breach";
export type Party = "watch" | "server" | "caregiver" | "ui";
export type Beacon = Point & {
  id: string;
  name?: string;
  zoneId?: string | null;
};
export type Zone = Point & {
  id: string;
  name: string;
  w: number;
  h: number;
  kind: "green" | "danger";
  category: string;
  /** Risk tier of a hazard zone (omitted = "danger"). Caution zones only ever ask for gentle guidance. */
  risk?: "caution" | "danger";
  /** A zone nested inside another (e.g. the stove inside the kitchen). */
  parentId?: string;
  /** Short description of the hazard, for tooltips. */
  hazard?: string;
  guideAt?: number;
  wakeAt?: number;
};
export type Layout = {
  id: string;
  name: string;
  widthM: number;
  heightM: number;
  pxPerMeter?: number;
  originPx?: Point;
  bedZoneId: string;
  start: Point;
  rooms: (Point & { name: string; w: number; h: number })[];
  zones: Zone[];
  beacons: Beacon[];
  beaconsRevision?: number;
  solids: (Point & { id: string; kind: string; w: number; h: number })[];
  routes: Record<string, number[][]>;
};
export type Profile = {
  userName: string;
  caregiver: { name: string; relation: string };
  layout: string;
};
export type Prediction = {
  epoch: number;
  t?: number;
  stage: Stage;
  pWake: number;
  pLight: number;
  pDeep: number;
  trueStage: Stage;
  psgStage?: "W" | "N1" | "N2" | "N3" | "REM";
  source: "model" | "oracle";
};
export type Epoch = {
  epoch: number;
  t?: number;
  hrMean: number;
  hrStd: number;
  motionStd: number;
  motionMeanAbsDiff: number;
  steps: number;
};
export type Sample = Partial<Epoch> & Prediction;
export type LogEvent = {
  id: string;
  type: string;
  clock: string;
  episodeId?: string;
  zoneName?: string;
  distance?: number;
  stageBefore?: Stage;
  endedBy?: string;
};
export type Alert = {
  userName: string;
  caregiverName: string;
  zoneId: string;
  zoneName: string;
  clock: string;
};
export type State = {
  layoutId: string;
  truePos: Point;
  estPos: Point;
  rssi: Record<string, number>;
  level: Level;
  nearestZone: { id: string; name: string } | null;
  distance: number | null;
  gate: {
    armed: boolean;
    decision: "none" | "suspected_episode" | "awake_trip";
    inBed: boolean;
    stageBefore?: Stage | null;
  };
  mode: { status: "auto" | "manual_on" | "off" | "paused"; resumeAt?: string };
  replay: {
    nightId: string;
    playing: boolean;
    speed: number;
    epoch: number;
    totalEpochs: number;
  };
  latestPrediction: Prediction | null;
  noise: boolean;
  scenario: { name: ScenarioName; step: string } | null;
  pathLight: boolean;
  promptOpen: boolean;
  beacons?: Beacon[];
  beaconsRevision?: number;
  episode?: {
    id: string;
    voiceIssued: boolean;
    promptIssued: boolean;
    caregiverAlerted: boolean;
  } | null;
};
export type WatchCommand = {
  command: "SPEAK" | "STOP_SPEECH" | "VIBRATE" | "SHOW_PROMPT" | "PATH_LIGHT";
  text?: string;
  pattern?: number[];
  open?: boolean;
  on?: boolean;
};
export type Payloads = {
  hello: {
    protocolVersion: number;
    runId: string;
    profile: Profile;
    layoutId: string;
    nightId: string;
  };
  state: State;
  "watch.epoch": Epoch;
  "server.prediction": Prediction;
  "watch.command": WatchCommand;
  "caregiver.alert": Alert;
  "log.event": LogEvent;
  ack: { for: string; ok: boolean; error?: string };
};
export type Envelope = {
  [K in keyof Payloads]: {
    type: K;
    from: Party;
    to: Party;
    clock: string;
    seq: number;
    summary: string;
    payload: Payloads[K];
  };
}[keyof Payloads];
export type Controls = {
  "control.jump": { moment: "deep" | "awake" };
  "control.move": Point;
  "control.scenario": { name: ScenarioName };
  "control.mode": { mode: "auto" | "manual_on" | "off" | "pause" };
  "control.replay": {
    action: "play" | "pause" | "seek" | "speed";
    epoch?: number;
    speed?: number;
  };
  "control.layout": { id: string };
  "control.noise": { realistic: boolean };
  "control.night": { subjectId: string };
  "watch.ack_awake": Record<string, never>;
  "control.beacons": {
    layoutId: string;
    baseRevision: number;
    beacons: Beacon[];
  };
  "control.beacons_reset": { layoutId: string; baseRevision: number };
};
export type Metrics = {
  preprocessing?: string;
  source: "model" | "none" | "sample";
  kappa?: number;
  sleepWakeAccuracy?: number;
  sleepWakeBalancedAccuracy?: number;
  sleepWakeBaseline?: number;
  recall?: Record<Stage, number>;
  labels?: string[];
  confusion?: number[][];
  nSubjects?: number;
  evalMethod?: string;
};
export type Night = {
  moments?: {
    deep: { epoch: number; clock: string };
    awake: { epoch: number; clock: string };
  };
  subjectId: string;
  epochs: number;
  startClock: string;
  isDemo: boolean;
  current?: boolean;
};
