import React from "react";
import { ChevronRight } from "lucide-react";

interface CircularGaugeProps {
  label: string;
  valueText: string;
  subText: string;
  percent: number; // 0..100
  tone?: "accent" | "ok" | "warn" | "danger";
  icon?: React.ReactNode;
  onClick?: () => void;
}

export const CircularGauge: React.FC<CircularGaugeProps> = ({
  label,
  valueText,
  subText,
  percent,
  tone = "accent",
  icon,
  onClick,
}) => {
  const clamped = Math.max(0, Math.min(100, percent));
  const r = 38;
  const cx = 48;
  const cy = 48;
  const circumference = 2 * Math.PI * r;
  const arcFraction = 0.75; // 270 degrees
  const arcLen = circumference * arcFraction;
  const filledLen = (clamped / 100) * arcLen;

  const strokeColor =
    tone === "danger"
      ? "var(--danger)"
      : tone === "warn"
        ? "var(--warn)"
        : tone === "ok"
          ? "var(--ok)"
          : "var(--accent)";

  const clickable = Boolean(onClick);

  return (
    <div
      role={clickable ? "button" : undefined}
      tabIndex={clickable ? 0 : undefined}
      onClick={onClick}
      onKeyDown={
        clickable
          ? (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClick?.();
              }
            }
          : undefined
      }
      className={`surface-card relative flex items-center gap-3.5 px-4 py-3.5 ${
        clickable ? "surface-card-clickable group" : ""
      }`}
    >
      {clickable && (
        <ChevronRight
          size={14}
          className="absolute top-3 right-3 transition-transform group-hover:translate-x-0.5"
          style={{ color: "var(--text-muted)" }}
        />
      )}

      <div className="relative h-[88px] w-[88px] shrink-0">
        <svg viewBox="0 0 96 96" className="h-full w-full">
          <circle
            cx={cx}
            cy={cy}
            r={r}
            fill="none"
            stroke="var(--bg-well)"
            strokeWidth={7}
            strokeLinecap="round"
            strokeDasharray={`${arcLen} ${circumference}`}
            transform={`rotate(135 ${cx} ${cy})`}
          />
          {clamped > 0.5 && (
            <circle
              cx={cx}
              cy={cy}
              r={r}
              fill="none"
              stroke={strokeColor}
              strokeWidth={7}
              strokeLinecap="round"
              strokeDasharray={`${filledLen} ${circumference}`}
              transform={`rotate(135 ${cx} ${cy})`}
              style={{ transition: "stroke-dasharray 240ms ease" }}
            />
          )}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-mono-num text-[17px] font-bold leading-none">{valueText}</span>
        </div>
      </div>

      <div className="min-w-0 flex-1 pr-3">
        <div className="flex items-center gap-1.5 text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>
          {icon}
          <span className="truncate">{label}</span>
        </div>
        <div
          className="font-mono-num mt-1.5 line-clamp-2 text-[11px] leading-snug"
          style={{ color: "var(--text-muted)" }}
          title={subText}
        >
          {subText}
        </div>
      </div>
    </div>
  );
};
