import type { Level, Zone } from "../types";
import { useStore } from "../store/useStore";

/** Safety zones drawn from the shared layout (contracts/layouts.json), so the map always matches what the backend
 *  uses. Three tiers: safe (green), caution (amber, gentle guidance only) and danger (red, full escalation).
 *  Zones can be nested (a danger core inside a caution room). The zone currently nearest or in charge also shows
 *  its approach rings: where guidance starts (amber) and where the wake prompt starts (orange). Display only:
 *  every decision comes from the backend's `state`. */

type Tier = "safe" | "caution" | "danger";
const tierOf = (z: Zone): Tier => (z.kind === "green" ? "safe" : z.risk === "caution" ? "caution" : "danger");
const STYLE: Record<Tier, { fill: string; fillOpacity: number; stroke: string; dash: string; label: string; text: string }> = {
  safe: { fill: "#5a9c81", fillOpacity: 0.16, stroke: "#77d6c4", dash: "7 6", label: "#13302a", text: "#bff0e0" },
  caution: { fill: "#e3b04b", fillOpacity: 0.13, stroke: "#edb65f", dash: "6 4", label: "#3d3015", text: "#ffe7b8" },
  danger: { fill: "#e5484d", fillOpacity: 0.2, stroke: "#ee8674", dash: "", label: "#643b36", text: "#ffe5da" },
};
const TIER_NAME: Record<Tier, string> = { safe: "Safe", caution: "Caution", danger: "Danger" };

export function ZoneLayer({ layout, level }: { layout: string; level: Level }) {
  const layouts = useStore((s) => s.layouts);
  const nearestId = useStore((s) => s.state?.nearestZone?.id);
  const current = layouts.find((l) => l.id === layout);
  if (!current) return null;
  const ppm = current.pxPerMeter ?? 60;
  const ox = current.originPx?.x ?? 35;
  const oy = current.originPx?.y ?? 30;
  const px = (z: { x: number; y: number; w: number; h: number }, grow = 0) => ({
    x: ox + (z.x - grow) * ppm,
    y: oy + (z.y - grow) * ppm,
    w: (z.w + 2 * grow) * ppm,
    h: (z.h + 2 * grow) * ppm,
  });
  // Big rooms first, nested cores on top.
  const zones = [...current.zones].sort((a, b) => (a.parentId ? 1 : 0) - (b.parentId ? 1 : 0) || b.w * b.h - a.w * a.h);
  const focus = zones.find((z) => z.id === nearestId && tierOf(z) !== "safe");
  const active = level !== "safe";
  const clip = { x: ox, y: oy, w: current.widthM * ppm, h: current.heightM * ppm };

  return (
    <g className="zone-layer" pointerEvents="none" aria-hidden="true">
      <defs>
        <clipPath id="zone-clip">
          <rect x={clip.x} y={clip.y} width={clip.w} height={clip.h} />
        </clipPath>
      </defs>
      {focus && (
        <g clipPath="url(#zone-clip)" opacity={active ? 0.95 : 0.45}>
          {focus.guideAt ? (
            <rect {...rectProps(px(focus, focus.guideAt))} rx={focus.guideAt * ppm} fill="#f5a52412" stroke="#f5a524" strokeWidth="1.2" strokeDasharray="5 5" />
          ) : null}
          {tierOf(focus) === "danger" && focus.wakeAt ? (
            <rect {...rectProps(px(focus, focus.wakeAt))} rx={focus.wakeAt * ppm} fill="#f0803c14" stroke="#f0803c" strokeWidth="1.2" strokeDasharray="4 4" />
          ) : null}
        </g>
      )}
      {zones.map((z) => {
        const t = tierOf(z);
        const st = STYLE[t];
        const r = px(z);
        const isFocus = active && z.id === nearestId;
        const big = z.w > 1.5 && z.h > 1.5;
        const label = `${z.name} · ${TIER_NAME[t]}`;
        const lw = Math.max(54, label.length * 5.6 + 12);
        // Room-sized zones: label inside at the bottom. Small strips: label just outside (below if nested).
        const ly = big ? r.y + r.h - 26 : z.parentId ? r.y + r.h + 4 : r.y - 22;
        const lx = Math.min(Math.max(r.x + r.w / 2 - lw / 2, clip.x + 2), clip.x + clip.w - lw - 2);
        return (
          <g key={z.id} className={`zone zone-${t} ${isFocus ? "zone-focus" : ""}`} data-zone={z.id}>
            <title>{`${label}${z.hazard ? `: ${z.hazard}` : ""}`}</title>
            <rect
              {...rectProps(r)}
              rx={big ? 10 : 4}
              fill={st.fill}
              fillOpacity={isFocus ? st.fillOpacity + 0.14 : st.fillOpacity}
              stroke={st.stroke}
              strokeWidth={isFocus ? 2.4 : t === "danger" ? 1.4 : 1.1}
              strokeDasharray={st.dash || undefined}
              strokeOpacity={t === "safe" ? 0.55 : 0.9}
            />
            {t !== "safe" && (
              <g>
                <rect x={lx} y={ly} width={lw} height="18" rx="5" fill={st.label} stroke={st.stroke} strokeWidth=".7" opacity=".95" />
                <text x={lx + lw / 2} y={ly + 12.5} textAnchor="middle" fill={st.text} fontSize="10" fontWeight="650">
                  {label}
                </text>
              </g>
            )}
          </g>
        );
      })}
    </g>
  );
}

function rectProps(r: { x: number; y: number; w: number; h: number }) {
  return { x: r.x, y: r.y, width: r.w, height: r.h };
}
