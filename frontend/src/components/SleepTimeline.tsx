import { useStore } from "../store/useStore";
import type { Sample, Stage } from "../types";
const rows: Record<Stage, number> = { wake: 14, light: 36, deep: 62 };
function samples() {
  return Object.values(useStore.getState().samples).sort(
    (a, b) => (a.t ?? a.epoch) - (b.t ?? b.epoch),
  );
}
export function MiniChart({
  kind,
}: {
  kind: "heart" | "motion";
  progress: number;
}) {
  useStore((s) => s.samples);
  const data = samples()
    .filter((s) => Number.isFinite(kind === "heart" ? s.hrMean : s.motionStd))
    .slice(-110);
  const values = data.map((s) => (kind === "heart" ? s.hrMean : s.motionStd)!);
  const max = Math.max(...values, kind === "heart" ? 100 : 0.01),
    min = kind === "heart" ? Math.min(...values, 40) : 0;
  const color = kind === "heart" ? "#df8bb6" : "#73cfb9";
  const x = (s: Sample, i: number) =>
    data.length < 2
      ? 0
      : (((s.t ?? i) - (data[0].t ?? 0)) /
          Math.max(1, (data.at(-1)?.t ?? data.length - 1) - (data[0].t ?? 0))) *
        338;
  return (
    <svg
      viewBox="0 0 340 72"
      className="mini-chart"
      role="img"
      aria-label={`Recorded ${kind} history`}
    >
      {[14, 34, 54].map((y) => (
        <path key={y} d={`M0 ${y}h340`} stroke="#263344" strokeWidth=".6" />
      ))}
      {data.length ? (
        <polyline
          points={data
            .map(
              (s, i) =>
                `${x(s, i)},${60 - ((values[i] - min) / Math.max(0.001, max - min)) * 48}`,
            )
            .join(" ")}
          fill="none"
          stroke={color}
          strokeWidth="1.7"
        />
      ) : (
        <text x="90" y="38" fill="#8190a8" fontSize="11">
          Waiting for recorded samples
        </text>
      )}
    </svg>
  );
}
export function SleepChart(_props: { progress: number }) {
  useStore((s) => s.samples);
  const data = samples()
      .filter((s) => s.stage)
      .slice(-120),
    oracle = data.some((s) => s.source === "oracle");
  const fullPSG = data.length > 0 && data.every((s) => s.psgStage);
  const psgRows = { W: 14, REM: 26, N1: 38, N2: 50, N3: 62 };
  const x = (s: Sample) =>
    135 +
    (((s.t ?? s.epoch * 30) - (data[0].t ?? data[0].epoch * 30)) /
      Math.max(
        30,
        (data.at(-1)!.t ?? data.at(-1)!.epoch * 30) -
          (data[0].t ?? data[0].epoch * 30),
      )) *
      340;
  const line = (lab: boolean) =>
    data
      .map((s, i) => {
        const y =
          lab && fullPSG
            ? psgRows[s.psgStage!]
            : rows[lab ? s.trueStage : s.stage];
        const gap =
          i &&
          (s.t ?? s.epoch * 30) - (data[i - 1].t ?? data[i - 1].epoch * 30) >
            30;
        return !i || gap ? `M${x(s)},${y}` : `H${x(s)}V${y}`;
      })
      .join(" ");
  return (
    <svg
      viewBox="0 0 490 91"
      className="sleep-chart"
      role="img"
      aria-label={
        oracle
          ? "Lab-scored stage (model pending)"
          : "Recorded reference versus model sleep stages"
      }
    >
      {(fullPSG
        ? [
            ["Wake", 14],
            ["REM", 26],
            ["N1", 38],
            ["N2", 50],
            ["N3 (Deep)", 62],
          ]
        : [
            ["Wake", 14],
            ["Non-deep (N1/N2/REM)", 36],
            ["Deep (N3)", 62],
          ]
      ).map(([n, y]) => (
        <g key={n}>
          <text x="0" y={Number(y) + 3} fill="#8693a9" fontSize="8.5">
            {n}
          </text>
          <path d={`M130 ${y}h350`} stroke="#283247" strokeWidth=".6" />
        </g>
      ))}
      <path d={line(true)} stroke="#a596ee" fill="none" strokeWidth="2" />
      {fullPSG &&
        !oracle &&
        data.map((s, i) =>
          s.stage === "light" ? (
            <rect
              key={s.epoch}
              x={x(s)}
              y="20"
              width={Math.max(
                1,
                Math.min(12, x(data[Math.min(i + 1, data.length - 1)]) - x(s)),
              )}
              height="36"
              fill="#6ecdc2"
              opacity=".22"
            >
              <title>Model: Non-deep (N1/N2/REM combined)</title>
            </rect>
          ) : null,
        )}
      {!oracle && (
        <path d={line(false)} stroke="#6ecdc2" fill="none" strokeWidth="1.4" />
      )}
      <text x="135" y="85" fill="#8190a8" fontSize="9">
        {oracle
          ? "Lab-scored stage (model pending)"
          : data.length
            ? "Real Apple Watch data · Sleep-Accel / PhysioNet"
            : "Waiting for recorded epochs"}
      </text>
    </svg>
  );
}
export function ModelCard() {
  const m = useStore((s) => s.metrics);
  return (
    <span title={m?.evalMethod}>
      {m?.source === "sample" ? "Sample numbers · " : ""}Sleep/wake balanced
      accuracy:{" "}
      {m?.sleepWakeBalancedAccuracy !== undefined
        ? `${(m.sleepWakeBalancedAccuracy * 100).toFixed(1)}%`
        : "pending"}
      . Always-asleep baseline (plain accuracy):{" "}
      {m?.sleepWakeBaseline !== undefined
        ? `${(m.sleepWakeBaseline * 100).toFixed(1)}%`
        : "—"}
      .{" "}
      {m?.preprocessing === "past-only-ffill-v1"
        ? "Past-only preprocessing · subject-separated evaluation."
        : "Existing model uses retrospective gap filling; causal retraining pending."}
    </span>
  );
}
