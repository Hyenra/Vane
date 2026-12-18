import React, { useRef, useState } from "react";
import type { FanPoint } from "../types";

interface FanCurveGraphProps {
  title: string;
  points: FanPoint[];
  liveTemp: number | null;
  liveRpm: number;
  enabled: boolean;
  isAutoReference?: boolean;
  statusLabel: string;
  highlighted?: boolean;
  onChange: (next: FanPoint[]) => void;
}

const TEMP_MIN = 30;
const TEMP_MAX = 100;
const PCT_MIN = 0;
const PCT_MAX = 100;

const VB_W = 460;
const VB_H = 190;
const PAD_L = 36;
const PAD_R = 14;
const PAD_T = 14;
const PAD_B = 26;
const PLOT_W = VB_W - PAD_L - PAD_R;
const PLOT_H = VB_H - PAD_T - PAD_B;

function tempToX(temp: number): number {
  return PAD_L + ((temp - TEMP_MIN) / (TEMP_MAX - TEMP_MIN)) * PLOT_W;
}

function pctToY(pct: number): number {
  return PAD_T + (1 - (pct - PCT_MIN) / (PCT_MAX - PCT_MIN)) * PLOT_H;
}

function clampPoint(points: FanPoint[], index: number, rawTemp: number, rawPct: number): FanPoint[] {
  const next = points.map((p) => ({ ...p }));
  let t = Math.round(Math.max(TEMP_MIN, Math.min(TEMP_MAX, rawTemp)));
  let p = Math.round(Math.max(PCT_MIN, Math.min(PCT_MAX, rawPct)));

  // Enforce monotonicity against left & right neighbors
  if (index > 0) {
    t = Math.max(t, next[index - 1].temp);
    p = Math.max(p, next[index - 1].pct);
  }
  if (index < next.length - 1) {
    t = Math.min(t, next[index + 1].temp);
    p = Math.min(p, next[index + 1].pct);
  }

  // Mandatory thermal safety rule: >= 85°C cannot drop below 50%
  if (t >= 85 && p < 50) {
    p = 50;
  }

  next[index] = { temp: t, pct: p };

  // Propagate monotonicity forward if needed
  for (let i = index + 1; i < next.length; i++) {
    if (next[i].temp < next[i - 1].temp) next[i].temp = next[i - 1].temp;
    if (next[i].pct < next[i - 1].pct) next[i].pct = next[i - 1].pct;
    if (next[i].temp >= 85 && next[i].pct < 50) next[i].pct = 50;
  }

  return next;
}

function interpolatePct(points: FanPoint[], temp: number): number {
  if (points.length === 0) return 0;
  if (temp <= points[0].temp) return points[0].pct;
  const last = points[points.length - 1];
  if (temp >= last.temp) return last.pct;
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    if (temp >= a.temp && temp <= b.temp) {
      if (b.temp === a.temp) return b.pct;
      const ratio = (temp - a.temp) / (b.temp - a.temp);
      return a.pct + ratio * (b.pct - a.pct);
    }
  }
  return last.pct;
}

export const FanCurveGraph: React.FC<FanCurveGraphProps> = ({
  title,
  points,
  liveTemp,
  liveRpm,
  enabled,
  isAutoReference = false,
  statusLabel,
  highlighted = false,
  onChange,
}) => {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const activeIdx = dragIdx ?? hoverIdx;

  const updateFromPointer = (clientX: number, clientY: number, idx: number) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const sx = ((clientX - rect.left) / rect.width) * VB_W;
    const sy = ((clientY - rect.top) / rect.height) * VB_H;

    const rawTemp = TEMP_MIN + ((sx - PAD_L) / PLOT_W) * (TEMP_MAX - TEMP_MIN);
    const rawPct = PCT_MIN + (1 - (sy - PAD_T) / PLOT_H) * (PCT_MAX - PCT_MIN);
    onChange(clampPoint(points, idx, rawTemp, rawPct));
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (dragIdx === null) return;
    updateFromPointer(e.clientX, e.clientY, dragIdx);
  };

  const handlePointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    if (dragIdx !== null) {
      e.currentTarget.releasePointerCapture(e.pointerId);
      setDragIdx(null);
    }
  };

  const polyPoints = points.map((p) => `${tempToX(p.temp)},${pctToY(p.pct)}`).join(" ");
  const areaPath =
    points.length > 0
      ? `M ${tempToX(points[0].temp)} ${pctToY(0)} ` +
        points.map((p) => `L ${tempToX(p.temp)} ${pctToY(p.pct)}`).join(" ") +
        ` L ${tempToX(points[points.length - 1].temp)} ${pctToY(0)} Z`
      : "";

  const clampedLiveTemp =
    liveTemp !== null ? Math.max(TEMP_MIN, Math.min(TEMP_MAX, liveTemp)) : null;
  const liveX = clampedLiveTemp !== null ? tempToX(clampedLiveTemp) : null;
  const liveY =
    clampedLiveTemp !== null ? pctToY(interpolatePct(points, clampedLiveTemp)) : null;

  const safetyX = tempToX(85);
  const safetyY = pctToY(50);

  return (
    <div
      className="surface-card flex h-full flex-col p-4"
      style={highlighted ? { borderColor: "var(--accent)" } : undefined}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold tracking-tight">{title}</span>
          <span
            className="rounded-md px-2 py-0.5 text-[10.5px] font-medium"
            style={{
              backgroundColor: enabled ? "var(--accent-soft)" : "var(--bg-well)",
              color: enabled ? "var(--accent)" : "var(--text-secondary)",
            }}
          >
            {statusLabel}
          </span>
        </div>
        <div className="font-mono-num text-[11.5px]" style={{ color: "var(--text-secondary)" }}>
          {liveTemp !== null ? `${liveTemp.toFixed(0)}°C` : "--°C"} · {liveRpm} RPM
        </div>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${VB_W} ${VB_H}`}
        className="min-h-[190px] w-full flex-1 touch-none select-none overflow-visible"
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        {/* Thermal safety restricted zone (>=85°C, <50%) */}
        <rect
          x={safetyX}
          y={safetyY}
          width={PAD_L + PLOT_W - safetyX}
          height={PAD_T + PLOT_H - safetyY}
          fill="var(--danger)"
          fillOpacity={0.07}
          rx={3}
        />

        {/* Horizontal grid lines */}
        {[0, 25, 50, 75, 100].map((pct) => {
          const y = pctToY(pct);
          return (
            <g key={pct}>
              <line
                x1={PAD_L}
                y1={y}
                x2={PAD_L + PLOT_W}
                y2={y}
                stroke="var(--border-subtle)"
                strokeDasharray={pct === 0 ? undefined : "2 3"}
              />
              <text
                x={PAD_L - 6}
                y={y + 3}
                textAnchor="end"
                fontSize={9}
                fill="var(--text-muted)"
                className="font-mono-num"
              >
                {pct}%
              </text>
            </g>
          );
        })}

        {/* Vertical temperature grid lines */}
        {[30, 50, 70, 85, 100].map((temp) => {
          const x = tempToX(temp);
          return (
            <g key={temp}>
              <line
                x1={x}
                y1={PAD_T}
                x2={x}
                y2={PAD_T + PLOT_H}
                stroke="var(--border-subtle)"
                strokeDasharray="2 3"
              />
              <text
                x={x}
                y={VB_H - 7}
                textAnchor="middle"
                fontSize={9}
                fill={temp === 85 ? "var(--warn)" : "var(--text-muted)"}
                className="font-mono-num"
              >
                {temp}°
              </text>
            </g>
          );
        })}

        {/* Curve area fill */}
        <path
          d={areaPath}
          fill={isAutoReference ? "var(--text-secondary)" : "var(--accent)"}
          fillOpacity={isAutoReference ? 0.05 : 0.12}
        />

        {/* Curve line (dashed subtle reference when BIOS Auto is active) */}
        <polyline
          points={polyPoints}
          fill="none"
          stroke={isAutoReference ? "var(--text-secondary)" : "var(--accent)"}
          strokeWidth={isAutoReference ? 1.75 : 2}
          strokeOpacity={isAutoReference ? 0.65 : 1}
          strokeDasharray={isAutoReference ? "5 4" : undefined}
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {/* Live temperature + RPM marker */}
        {liveX !== null && liveY !== null && (
          <g>
            <line
              x1={liveX}
              y1={PAD_T}
              x2={liveX}
              y2={PAD_T + PLOT_H}
              stroke="var(--ok)"
              strokeWidth={1}
              strokeDasharray="3 3"
              strokeOpacity={0.65}
            />
            <circle cx={liveX} cy={liveY} r={4} fill="var(--ok)" stroke="var(--bg-surface)" strokeWidth={1.5} />
          </g>
        )}

        {/* 8 Draggable Control Points */}
        {points.map((pt, idx) => {
          const cx = tempToX(pt.temp);
          const cy = pctToY(pt.pct);
          const isActive = activeIdx === idx;
          return (
            <g
              key={idx}
              style={{ cursor: "grab" }}
              onPointerDown={(e) => {
                e.stopPropagation();
                svgRef.current?.setPointerCapture(e.pointerId);
                setDragIdx(idx);
              }}
              onPointerEnter={() => setHoverIdx(idx)}
              onPointerLeave={() => setHoverIdx(null)}
            >
              {/* Larger invisible hit area */}
              <circle cx={cx} cy={cy} r={12} fill="transparent" />
              <circle
                cx={cx}
                cy={cy}
                r={isActive ? 5.5 : 4}
                fill={isActive ? "var(--accent)" : "var(--bg-surface)"}
                stroke="var(--accent)"
                strokeWidth={2}
              />
            </g>
          );
        })}

        {/* Active Tooltip */}
        {activeIdx !== null && points[activeIdx] && (() => {
          const pt = points[activeIdx];
          const rawX = tempToX(pt.temp);
          const rawY = pctToY(pt.pct);
          const boxW = 68;
          const boxH = 20;
          const bx = Math.max(PAD_L, Math.min(PAD_L + PLOT_W - boxW, rawX - boxW / 2));
          const by = rawY < PAD_T + 28 ? rawY + 10 : rawY - boxH - 10;
          return (
            <g pointerEvents="none">
              <rect
                x={bx}
                y={by}
                width={boxW}
                height={boxH}
                rx={5}
                fill="var(--bg-elevated)"
                stroke="var(--border-strong)"
                strokeWidth={1}
              />
              <text
                x={bx + boxW / 2}
                y={by + 13.5}
                textAnchor="middle"
                fontSize={9.5}
                fontWeight={600}
                fill="var(--text-primary)"
                className="font-mono-num"
              >
                {pt.temp}°C · {pt.pct}%
              </text>
            </g>
          );
        })()}
      </svg>
    </div>
  );
};
