import React, { useRef, useMemo } from "react";
import { Icon } from "./Icon";
import type { Point, Level } from "../types";
import type { SensorPin } from "../sensors";
import { returnPath, WALLS } from "../movement";
function Plant({ x, y, scale = 1 }: { x: number; y: number; scale?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <circle r="13" fill="#383d35" />
      <circle r="10" fill="#b5a68a" />
      {[0, 60, 120, 180, 240, 300].map((a) => (
        <ellipse
          key={a}
          cx="0"
          cy="-9"
          rx="5"
          ry="12"
          transform={`rotate(${a})`}
          fill={a % 120 === 0 ? "#486a51" : "#6a8960"}
          stroke="#354d3b"
          strokeWidth=".7"
        />
      ))}
      <circle r="4" fill="#859b65" />
    </g>
  );
}
type FloorProps = {
  pos: Point;
  estimated: Point;
  level: Level;
  layout: string;
  noise: boolean;
  guidance: boolean;
  onMove: (p: Point) => void;
  expanded: boolean;
  onExpand: () => void;
  sensors: SensorPin[];
  editing: boolean;
  selected: string | null;
  onSelect: (id: string) => void;
  onAdd: (p: Point) => string | null;
  onSensorMove: (id: string, p: Point) => void;
};
export function FloorPlan({
  pos,
  estimated,
  level,
  layout,
  noise,
  guidance,
  onMove,
  expanded,
  onExpand,
  sensors,
  editing,
  selected,
  onSelect,
  onAdd,
  onSensorMove,
}: FloorProps) {
  const svg = useRef<SVGSVGElement>(null);
  const dragging = useRef<string | null>(null);
  const litPath = useMemo(
    () =>
      guidance
        ? returnPath(pos, layout)
            .map((p) => `${p.x},${p.y}`)
            .join(" ")
        : "",
    [pos, layout, guidance],
  );
  function point(e: React.PointerEvent): Point {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(
      svg.current!.getScreenCTM()!.inverse(),
    );
    return {
      x: Math.max(45, Math.min(745, p.x)),
      y: Math.max(45, Math.min(445, p.y)),
    };
  }
  return (
    <div
      className={`floor-area ${expanded ? "expanded" : ""} ${editing ? "sensor-editing" : ""}`}
    >
      <svg
        ref={svg}
        className="floorplan"
        viewBox="0 0 800 500"
        role="group"
        aria-label={
          editing
            ? "Sensor placement map. Click an empty point to add a sensor; drag existing pins to move them."
            : "Interactive furnished home floor plan. Click or drag to move the demo avatar."
        }
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          if (editing) {
            dragging.current = onAdd(point(e));
          } else {
            dragging.current = "avatar";
            onMove(point(e));
          }
        }}
        onPointerMove={(e) => {
          if (dragging.current === "avatar" && !editing) onMove(point(e));
          else if (dragging.current && editing)
            onSensorMove(dragging.current, point(e));
        }}
        onPointerUp={() => {
          dragging.current = null;
        }}
        onPointerCancel={() => {
          dragging.current = null;
        }}
      >
        <defs>
          <pattern
            id="wood"
            width="110"
            height="22"
            patternUnits="userSpaceOnUse"
          >
            <rect width="110" height="22" fill="#b4a38c" />
            <path
              d="M0 21h110M55 0v21"
              stroke="#8d7b66"
              strokeWidth=".6"
              opacity=".6"
            />
            <path
              d="M6 6h39m18 6h38M7 17h32m33-12h28"
              stroke="#e3d2b5"
              strokeWidth=".7"
              opacity=".4"
            />
          </pattern>
          <pattern
            id="tile"
            width="27"
            height="27"
            patternUnits="userSpaceOnUse"
          >
            <rect width="27" height="27" fill="#929c9a" />
            <path d="M0 0h27v27" fill="none" stroke="#c1cac4" strokeWidth="1" />
          </pattern>
          <pattern id="rug" width="5" height="5" patternUnits="userSpaceOnUse">
            <rect width="5" height="5" fill="#b4ad9c" />
            <path d="M0 1h5" stroke="#e4dbca" strokeWidth=".7" opacity=".5" />
          </pattern>
          <filter id="shadow">
            <feDropShadow dx="0" dy="4" stdDeviation="4" floodOpacity=".28" />
          </filter>
          <radialGradient id="hazard">
            <stop stopColor="#f37766" stopOpacity=".4" />
            <stop offset="1" stopColor="#f37766" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="duvet" x2="1" y2="1">
            <stop stopColor="#c3d6d3" />
            <stop offset="1" stopColor="#7faaa3" />
          </linearGradient>
        </defs>
        <rect
          x="20"
          y="15"
          width="750"
          height="460"
          rx="5"
          fill="#050b12"
          stroke="#344552"
          strokeWidth="1"
        />
        <g filter="url(#shadow)">
          <rect x="34" y="29" width="722" height="432" fill="url(#wood)" />
          <rect x="40" y="271" width="161" height="184" fill="url(#tile)" />
          <rect x="602" y="279" width="148" height="176" fill="url(#tile)" />
          <rect
            x="40"
            y="35"
            width="243"
            height="216"
            fill="#5a9c81"
            opacity=".20"
          />
          <rect
            x="40"
            y="271"
            width="161"
            height="184"
            fill="#58bda0"
            opacity=".14"
          />
          <rect
            x="604"
            y="35"
            width="146"
            height="218"
            fill="#c96c66"
            opacity=".25"
          />
          <rect
            x="610"
            y="280"
            width="139"
            height="50"
            fill="#d76c61"
            opacity=".16"
          />
          <rect
            x="75"
            y="65"
            width="173"
            height="167"
            rx="3"
            fill="url(#rug)"
          />
          <g filter="url(#shadow)">
            <rect
              x="112"
              y="53"
              width="111"
              height="156"
              rx="6"
              fill="#5e655d"
            />
            <rect
              x="117"
              y="60"
              width="101"
              height="143"
              rx="5"
              fill="#e3dfd1"
            />
            <rect
              x="120"
              y="86"
              width="95"
              height="116"
              rx="3"
              fill="url(#duvet)"
            />
            <path d="M120 111h95M168 111v85" stroke="#d4e4db" opacity=".35" />
            <rect x="124" y="65" width="39" height="29" rx="6" fill="#eef0e5" />
            <rect x="171" y="65" width="39" height="29" rx="6" fill="#eef0e5" />
            <rect x="80" y="63" width="27" height="31" rx="3" fill="#786e5e" />
            <rect x="229" y="63" width="27" height="31" rx="3" fill="#786e5e" />
            <circle cx="94" cy="76" r="9" fill="#f3e5bb" />
            <circle cx="242" cy="76" r="9" fill="#f3e5bb" />
          </g>
          <rect
            x="50"
            y="130"
            width="19"
            height="79"
            rx="2"
            fill="#8d806d"
            stroke="#cabfa9"
          />
          <path d="M60 137v63" stroke="#c8b99d" />
          <rect
            x="326"
            y="75"
            width="227"
            height="143"
            rx="4"
            fill="url(#rug)"
          />
          <g filter="url(#shadow)">
            <rect
              x="336"
              y="55"
              width="197"
              height="58"
              rx="10"
              fill="#768687"
            />
            <rect x="345" y="53" width="59" height="43" rx="6" fill="#abb8b4" />
            <rect x="405" y="53" width="59" height="43" rx="6" fill="#b9c1b8" />
            <rect x="465" y="53" width="59" height="43" rx="6" fill="#a4b1ac" />
            <rect x="335" y="55" width="12" height="58" rx="5" fill="#9caeaa" />
            <rect x="523" y="55" width="12" height="58" rx="5" fill="#9caeaa" />
            <rect
              x="398"
              y="135"
              width="100"
              height="57"
              rx="18"
              fill="#786f5b"
              stroke="#bca989"
              strokeWidth="3"
            />
            <rect
              x="412"
              y="144"
              width="28"
              height="32"
              rx="2"
              fill="#c1bea9"
            />
            <rect x="415" y="145" width="4" height="30" fill="#6a7973" />
            <circle cx="475" cy="160" r="11" fill="#c8c9b3" />
            <circle cx="475" cy="160" r="6" fill="#70856a" />
            <rect
              x="555"
              y="135"
              width="22"
              height="85"
              rx="3"
              fill="#514f45"
            />
            <rect x="561" y="141" width="9" height="71" rx="2" fill="#263539" />
          </g>
          <g filter="url(#shadow)">
            <rect
              x="50"
              y="284"
              width="55"
              height="109"
              rx="9"
              fill="#d5dfd7"
            />
            <rect
              x="56"
              y="290"
              width="43"
              height="95"
              rx="13"
              fill="#abc1ba"
            />
            <path d="M69 292h16" stroke="#657d7a" strokeWidth="3" />
            <rect
              x="139"
              y="283"
              width="49"
              height="40"
              rx="2"
              fill="#6c7d74"
            />
            <ellipse cx="163" cy="302" rx="16" ry="12" fill="#e5e7db" />
            <ellipse cx="163" cy="302" rx="6" ry="4" fill="#7f9e98" />
            <g transform="translate(-37 0)">
              <rect
                x="148"
                y="366"
                width="30"
                height="23"
                rx="3"
                fill="#dce1d6"
              />
              <ellipse cx="163" cy="398" rx="17" ry="23" fill="#e1e6db" />
              <ellipse cx="163" cy="398" rx="10" ry="15" fill="#aabdb4" />
            </g>
          </g>
          <g filter="url(#shadow)">
            <rect
              x="612"
              y="287"
              width="128"
              height="34"
              rx="3"
              fill="#d4cbbb"
            />
            <rect
              x="707"
              y="288"
              width="34"
              height="115"
              rx="3"
              fill="#d4cbbb"
            />
            <rect
              x="625"
              y="290"
              width="43"
              height="28"
              rx="2"
              fill="#333c3c"
            />
            {[634, 656].map((x) =>
              [298, 310].map((y) => (
                <circle
                  key={x + y}
                  cx={x}
                  cy={y}
                  r="4"
                  stroke="#87958c"
                  fill="none"
                />
              )),
            )}
            <rect
              x="713"
              y="335"
              width="23"
              height="32"
              rx="4"
              fill="#8d9f9b"
            />
            <path d="M721 330v10" stroke="#566a69" strokeWidth="3" />
            <rect
              x="610"
              y="402"
              width="35"
              height="43"
              rx="4"
              fill="#bac3b8"
            />
          </g>
          <g filter="url(#shadow)">
            <rect
              x="416"
              y="334"
              width="107"
              height="69"
              rx="21"
              fill="#9b8266"
              stroke="#d0b28a"
              strokeWidth="3"
            />
            {[435, 491].map((x) => (
              <g key={x}>
                <rect
                  x={x}
                  y="319"
                  width="26"
                  height="19"
                  rx="5"
                  fill="#c7c2ae"
                />
                <rect
                  x={x}
                  y="401"
                  width="26"
                  height="19"
                  rx="5"
                  fill="#c7c2ae"
                />
              </g>
            ))}
            <ellipse cx="469" cy="369" rx="15" ry="9" fill="#d5d0bc" />
            <Plant x={469} y={367} scale={0.5} />
          </g>
          {layout === "house" ? (
            <g>
              <rect x="647" y="56" width="70" height="150" fill="#80685d" />
              {Array.from({ length: 10 }, (_, i) => (
                <g key={i}>
                  <rect
                    x="647"
                    y={57 + i * 14}
                    width="70"
                    height="12"
                    fill={i % 2 ? "#b79e87" : "#c3ab93"}
                  />
                  <path d={`M649 ${67 + i * 14}h66`} stroke="#715d53" />
                </g>
              ))}
              <path
                d="M641 55v151h80V55"
                fill="none"
                stroke="#594a44"
                strokeWidth="4"
              />
              <path
                d="M681 188V76m-5 7 5-7 5 7"
                fill="none"
                stroke="#4c4941"
                strokeWidth="2"
              />
            </g>
          ) : (
            <g>
              <rect x="618" y="53" width="117" height="150" fill="#8a9d90" />
              <path
                d="M623 60v140m14-140v140m14-140v140m14-140v140m14-140v140m14-140v140m14-140v140m14-140v140"
                stroke="#657b6d"
              />
              <circle cx="676" cy="119" r="27" fill="#b4ab8c" />
              <circle cx="676" cy="119" r="18" fill="#cabfa1" />
              <Plant x={724} y={66} />
              <Plant x={631} y={185} />
              <path
                d="M613 48h126v161"
                stroke="#d3dbcc"
                strokeWidth="5"
                fill="none"
              />
            </g>
          )}
          <Plant x={65} y={53} />
          <Plant x={566} y={52} />
          <Plant x={247} y={417} />
          <Plant x={740} y={435} />
          <g fill="#d7d9cd">
            {WALLS.map((w) => (
              <rect key={w.id} x={w.x} y={w.y} width={w.w} height={w.h} />
            ))}
          </g>
          <g stroke="#6b7976" fill="none" strokeWidth="1.4">
            <path d="M286 180h-48a48 48 0 0 0 48 48m-83 134h43a43 43 0 0 1-43 43m392-200h-43a43 43 0 0 0 43 43" />
          </g>
          <g stroke="#bdd8dd" strokeWidth="5">
            <path d="M137 30h83m170 0h111M35 320v68M755 350v53" />
          </g>
          <g stroke="#547a86" strokeWidth="1">
            <path d="M137 30h83m170 0h111M35 320v68M755 350v53" />
          </g>
          <path d="M291 460h67" stroke="#8b755b" strokeWidth="8" />
          <path
            d="M296 457v-50a50 50 0 0 1 50 50"
            stroke="#7c7f6e"
            fill="none"
          />
        </g>
        <g className="map-labels">
          <text x="169" y="233">
            Bedroom
          </text>
          <text x="120" y="441">
            Bathroom
          </text>
          <text x="436" y="243">
            Living room
          </text>
          <text x="470" y="444">
            Dining
          </text>
          <text x="677" y="440">
            Kitchen
          </text>
          <text x="324" y="430">
            Entry
          </text>
        </g>
        <g>
          <ellipse cx="668" cy="180" rx="137" ry="143" fill="url(#hazard)" />
          <rect
            x="581"
            y="26"
            width="173"
            height="242"
            rx="25"
            fill="none"
            stroke="#edb65f"
            strokeWidth="1.3"
            strokeDasharray="5 5"
            opacity=".8"
          />
          <rect
            x="608"
            y="44"
            width="136"
            height="202"
            rx="18"
            fill="none"
            stroke="#ee8674"
            strokeWidth="1.2"
            strokeDasharray="4 4"
          />
          <rect
            x="623"
            y="217"
            width="113"
            height="24"
            rx="5"
            fill="#643b36"
            stroke="#c97567"
            strokeWidth=".7"
          />
          <text
            x="679"
            y="233"
            textAnchor="middle"
            fill="#ffe5da"
            fontSize="11"
            fontWeight="650"
          >
            {layout === "house" ? "Stairs" : "Balcony"} · Danger
          </text>
        </g>
        {guidance && litPath && (
          <>
            <polyline
              points={litPath}
              fill="none"
              stroke="#ecbf67"
              strokeWidth="11"
              opacity=".10"
              strokeLinejoin="round"
            />
            <polyline
              points={litPath}
              fill="none"
              stroke="#f4d18c"
              strokeWidth="2.3"
              strokeDasharray="6 7"
              strokeLinejoin="round"
              className="guidance-path"
            />
          </>
        )}
        {sensors.map((b) => (
          <g
            key={b.id}
            data-sensor-pin={b.id}
            className={`sensor-pin ${editing ? "editable" : ""}`}
            role={editing ? "button" : undefined}
            tabIndex={editing ? 0 : undefined}
            aria-label={editing ? `Select sensor ${b.name}` : undefined}
            aria-pressed={editing ? selected === b.id : undefined}
            onPointerDown={(e) => {
              if (!editing) return;
              e.stopPropagation();
              svg.current!.setPointerCapture(e.pointerId);
              onSelect(b.id);
              dragging.current = b.id;
            }}
            onKeyDown={(e) => {
              if (!editing) return;
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onSelect(b.id);
              }
              const shifts: Record<string, Point> = {
                ArrowLeft: { x: -5, y: 0 },
                ArrowRight: { x: 5, y: 0 },
                ArrowUp: { x: 0, y: -5 },
                ArrowDown: { x: 0, y: 5 },
              };
              if (shifts[e.key]) {
                e.preventDefault();
                e.stopPropagation();
                onSelect(b.id);
                onSensorMove(b.id, {
                  x: b.x + shifts[e.key].x,
                  y: b.y + shifts[e.key].y,
                });
              }
            }}
          >
            <title>
              {b.name}:{" "}
              {b.rssi === null
                ? "No reading — placement preview"
                : "Simulated BLE RSSI from server"}
            </title>
            <circle cx={b.x} cy={b.y} r="21" fill="transparent" />
            {editing && selected === b.id && (
              <circle
                cx={b.x}
                cy={b.y}
                r="19"
                fill="#a99ae133"
                stroke="#c6aff3"
                strokeWidth="2"
                strokeDasharray="3 3"
              />
            )}
            <circle cx={b.x} cy={b.y} r="14" fill="#0c4249" opacity=".3" />
            <circle
              cx={b.x}
              cy={b.y}
              r="8"
              fill="#173f43"
              stroke="#70d6c4"
              strokeWidth="1.5"
            />
            <circle cx={b.x} cy={b.y} r="3" fill="#85e5d4" />
            <rect
              x={b.x - Math.max(61, (b.name.length + 6) * 5.8) / 2}
              y={b.y + 14}
              width={Math.max(61, (b.name.length + 6) * 5.8)}
              height="20"
              rx="4"
              fill="#102632"
              stroke={editing && selected === b.id ? "#c6aff3" : "#426571"}
              strokeWidth=".7"
            />
            <text
              x={b.x}
              y={b.y + 28}
              textAnchor="middle"
              fill="#c2e8e0"
              fontSize="10"
            >
              {b.name || "Sensor"} ·{" "}
              {b.rssi === null ? "—" : Math.round(b.rssi)}
            </text>
          </g>
        ))}
        <g
          data-testid="estimated-position"
          transform={`translate(${estimated.x} ${estimated.y})`}
          className="avatar"
        >
          <circle
            r="29"
            fill={level === "safe" ? "#64d6bd" : "#efb35f"}
            opacity=".14"
          />
          <circle
            r="28"
            fill="none"
            stroke={level === "safe" ? "#77d6c4" : "#e8b45e"}
            strokeWidth="1.5"
            strokeDasharray="3 4"
          />
          <ellipse cy="15" rx="14" ry="6" fill="#12232c" opacity=".35" />
          <circle
            data-testid="true-position"
            cx={pos.x - estimated.x}
            cy={pos.y - estimated.y}
            r="8"
            fill="none"
            stroke="#e1e8e0"
            strokeWidth="1.5"
            opacity=".75"
          />
          <path
            d="M-7 5-9 19m16-14 9 19"
            stroke="#202f50"
            strokeWidth="7"
            strokeLinecap="round"
          />
          <path
            d="m-8-2-9 9m25-9 9 9"
            stroke="#e4c7ae"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <rect
            x="-10"
            y="-9"
            width="20"
            height="25"
            rx="8"
            fill="#6777d0"
            stroke="#b7c6f5"
            strokeWidth="1.4"
          />
          <circle
            cy="-16"
            r="8"
            fill="#ddc3ab"
            stroke="#493d3b"
            strokeWidth="3"
          />
          <rect
            x="-28"
            y="33"
            width="56"
            height="20"
            rx="10"
            fill="#142335"
            stroke="#53627d"
          />
          <text y="47" textAnchor="middle" fill="#e7e9f0" fontSize="10">
            Alex
          </text>
        </g>
        <g fill="#607580" fontSize="10">
          <text x="400" y="490" textAnchor="middle">
            12.0 m
          </text>
          <path
            d="M35 486h325m80 0h315M35 482v8m720-8v8"
            stroke="#344c5b"
            strokeWidth="1"
          />
        </g>
      </svg>
      <button
        className="map-expand icon-button"
        aria-label={expanded ? "Exit enlarged map" : "Enlarge map"}
        onClick={onExpand}
      >
        <Icon name={expanded ? "close" : "expand"} size={16} />
      </button>
      <div className="map-corner-label">
        <span className="small-dot" /> SIMULATED ENVIRONMENT
      </div>
    </div>
  );
}
