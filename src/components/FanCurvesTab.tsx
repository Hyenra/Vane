import React, { useEffect, useState } from "react";
import { Check, Cpu, RotateCcw, ShieldAlert } from "lucide-react";
import type { FanPoint, ProfileId, SystemBootstrap } from "../types";
import { FanCurveGraph } from "./FanCurveGraph";

interface FanCurvesTabProps {
  data: SystemBootstrap;
  t: (key: string, vars?: Record<string, string | number>) => string;
  focusTarget?: "cpu" | "gpu";
  onApplyFans: (
    profile: string,
    label: string | null,
    cpuPoints: FanPoint[] | null,
    gpuPoints: FanPoint[] | null,
    midPoints: FanPoint[] | null
  ) => void;
  onResetFans: (profile: string) => void;
  onApplyPowerLimits: (limits: {
    pl1Spl?: number;
    pl2Sppt?: number;
    pl3Fppt?: number;
    nvDynamicBoost?: number;
    nvTempTarget?: number;
  }) => void;
  onResetPowerLimits: () => void;
}

const FAN_PRESETS: Record<"quiet" | "balanced" | "aggressive", { cpu: FanPoint[]; gpu: FanPoint[] }> = {
  quiet: {
    cpu: [
      { temp: 45, pct: 0 },
      { temp: 55, pct: 8 },
      { temp: 62, pct: 16 },
      { temp: 70, pct: 26 },
      { temp: 76, pct: 38 },
      { temp: 82, pct: 48 },
      { temp: 88, pct: 64 },
      { temp: 94, pct: 82 },
    ],
    gpu: [
      { temp: 45, pct: 0 },
      { temp: 55, pct: 10 },
      { temp: 62, pct: 18 },
      { temp: 68, pct: 28 },
      { temp: 74, pct: 40 },
      { temp: 80, pct: 52 },
      { temp: 86, pct: 68 },
      { temp: 92, pct: 85 },
    ],
  },
  balanced: {
    cpu: [
      { temp: 40, pct: 0 },
      { temp: 50, pct: 16 },
      { temp: 58, pct: 28 },
      { temp: 66, pct: 42 },
      { temp: 72, pct: 56 },
      { temp: 78, pct: 70 },
      { temp: 85, pct: 82 },
      { temp: 92, pct: 95 },
    ],
    gpu: [
      { temp: 40, pct: 0 },
      { temp: 50, pct: 18 },
      { temp: 58, pct: 32 },
      { temp: 66, pct: 46 },
      { temp: 72, pct: 60 },
      { temp: 78, pct: 74 },
      { temp: 85, pct: 86 },
      { temp: 92, pct: 98 },
    ],
  },
  aggressive: {
    cpu: [
      { temp: 35, pct: 18 },
      { temp: 45, pct: 32 },
      { temp: 55, pct: 48 },
      { temp: 64, pct: 62 },
      { temp: 72, pct: 76 },
      { temp: 78, pct: 88 },
      { temp: 85, pct: 96 },
      { temp: 90, pct: 100 },
    ],
    gpu: [
      { temp: 35, pct: 20 },
      { temp: 45, pct: 36 },
      { temp: 55, pct: 52 },
      { temp: 64, pct: 66 },
      { temp: 72, pct: 80 },
      { temp: 78, pct: 90 },
      { temp: 85, pct: 98 },
      { temp: 90, pct: 100 },
    ],
  },
};

function fallbackCurveForProfile(p: ProfileId): { cpu: FanPoint[]; gpu: FanPoint[] } {
  if (p === "quiet") return FAN_PRESETS.quiet;
  if (p === "performance" || p === "manual") return FAN_PRESETS.aggressive;
  return FAN_PRESETS.balanced;
}

export const FanCurvesTab: React.FC<FanCurvesTabProps> = ({
  data,
  t,
  focusTarget,
  onApplyFans,
  onResetFans,
  onApplyPowerLimits,
  onResetPowerLimits,
}) => {
  const { fanCurves, telemetry, config, profile, powerLimits } = data;
  const [editProfile, setEditProfile] = useState<ProfileId>(profile);
  const [cpuPts, setCpuPts] = useState<FanPoint[]>(fallbackCurveForProfile(profile).cpu);
  const [gpuPts, setGpuPts] = useState<FanPoint[]>(fallbackCurveForProfile(profile).gpu);
  const [midPts, setMidPts] = useState<FanPoint[]>(fallbackCurveForProfile(profile).cpu);
  const [selectedPresetLabel, setSelectedPresetLabel] = useState<string | null>(null);
  const [manuallyModified, setManuallyModified] = useState(false);

  const [pl1, setPl1] = useState<number>(powerLimits.pl1Spl?.current ?? 45);
  const [pl2, setPl2] = useState<number>(powerLimits.pl2Sppt?.current ?? 65);
  const [pl3, setPl3] = useState<number>(powerLimits.pl3Fppt?.current ?? 80);
  const [nvBoost, setNvBoost] = useState<number>(powerLimits.nvDynamicBoost?.current ?? 25);
  const [nvTemp, setNvTemp] = useState<number>(powerLimits.nvTempTarget?.current ?? 87);

  useEffect(() => {
    const saved = config.savedFanCurves[editProfile];
    const hasBiosCpu =
      editProfile === profile &&
      fanCurves.supportedCpu &&
      fanCurves.cpuPoints.length === 8 &&
      fanCurves.cpuPoints.some((p) => p.pct > 0);
    const hasBiosGpu =
      editProfile === profile &&
      fanCurves.supportedGpu &&
      fanCurves.gpuPoints.length === 8 &&
      fanCurves.gpuPoints.some((p) => p.pct > 0);
    const hasBiosMid =
      editProfile === profile &&
      Boolean(fanCurves.supportedMid) &&
      (fanCurves.midPoints?.length ?? 0) === 8 &&
      Boolean(fanCurves.midPoints?.some((p) => p.pct > 0));

    if (saved && saved.enabled && saved.cpu.length === 8 && saved.gpu.length === 8) {
      setCpuPts(saved.cpu.map((p) => ({ ...p })));
      setGpuPts(saved.gpu.map((p) => ({ ...p })));
      setMidPts(
        saved.mid && saved.mid.length === 8
          ? saved.mid.map((p) => ({ ...p }))
          : saved.cpu.map((p) => ({ ...p }))
      );
      setSelectedPresetLabel(saved.label ?? null);
    } else {
      const def = fallbackCurveForProfile(editProfile);
      setCpuPts((hasBiosCpu ? fanCurves.cpuPoints : def.cpu).map((p) => ({ ...p })));
      setGpuPts((hasBiosGpu ? fanCurves.gpuPoints : def.gpu).map((p) => ({ ...p })));
      setMidPts(
        (hasBiosMid && fanCurves.midPoints ? fanCurves.midPoints : def.cpu).map((p) => ({ ...p }))
      );
      setSelectedPresetLabel(null);
    }
    setManuallyModified(false);
  }, [editProfile, profile, config.savedFanCurves, fanCurves]);

  useEffect(() => {
    if (powerLimits.pl1Spl) setPl1(powerLimits.pl1Spl.current);
    if (powerLimits.pl2Sppt) setPl2(powerLimits.pl2Sppt.current);
    if (powerLimits.pl3Fppt) setPl3(powerLimits.pl3Fppt.current);
    if (powerLimits.nvDynamicBoost) setNvBoost(powerLimits.nvDynamicBoost.current);
    if (powerLimits.nvTempTarget) setNvTemp(powerLimits.nvTempTarget.current);
  }, [powerLimits]);

  const hasPowerLimits = Boolean(
    powerLimits.pl1Spl ||
      powerLimits.pl2Sppt ||
      powerLimits.pl3Fppt ||
      powerLimits.nvDynamicBoost ||
      powerLimits.nvTempTarget
  );

  const savedRec = config.savedFanCurves[editProfile];
  const isCurveActive =
    (editProfile === profile &&
      (fanCurves.cpuEnabled || fanCurves.gpuEnabled || Boolean(fanCurves.midEnabled))) ||
    Boolean(savedRec?.enabled);

  const fanChannelCount =
    (fanCurves.supportedCpu ? 1 : 0) +
    (fanCurves.supportedGpu ? 1 : 0) +
    (fanCurves.supportedMid ? 1 : 0);

  const fanGridClass =
    fanChannelCount >= 3
      ? "grid-cols-1 lg:grid-cols-3"
      : fanChannelCount === 2
        ? "grid-cols-2"
        : "grid-cols-1";

  const activeCurveName = selectedPresetLabel || savedRec?.label || t(`profile.${editProfile}`);

  // Clean 2-state status badge: "BIOS Otomatik" OR "Aktif Eğri: [Name]" (+ "Düzenlendi" only on manual drag)
  const graphBadgeText = manuallyModified
    ? t("fans.modified")
    : isCurveActive
      ? t("fans.statusActive", { name: activeCurveName })
      : t("fans.statusAuto");

  return (
    <div className="flex min-h-full flex-col gap-4">
      {/* Top Toolbar: Profile Selector, Presets, Status Badge, Reset & Apply */}
      <div className="surface-card flex flex-wrap items-center justify-between gap-3 p-3.5">
        <div className="flex items-center gap-2.5">
          <span className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>
            {t("fans.profileLabel")}
          </span>
          <div className="seg-well grid grid-cols-4 gap-1">
            {(["quiet", "balanced", "performance", "manual"] as const).map((p) => (
              <button
                key={p}
                type="button"
                data-active={editProfile === p}
                onClick={() => setEditProfile(p)}
                className="seg-btn cursor-pointer px-2.5 py-1 text-[11.5px]"
              >
                {t(`profile.${p}`)}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {(
            [
              ["quiet", "fans.presetQuiet"],
              ["balanced", "fans.presetBalanced"],
              ["aggressive", "fans.presetAggressive"],
            ] as const
          ).map(([pid, key]) => {
            const presetTitle = t(key);
            const isPicked = selectedPresetLabel === presetTitle && !manuallyModified;
            return (
              <button
                key={pid}
                type="button"
                onClick={() => {
                  setCpuPts(FAN_PRESETS[pid].cpu.map((p) => ({ ...p })));
                  setGpuPts(FAN_PRESETS[pid].gpu.map((p) => ({ ...p })));
                  setMidPts(FAN_PRESETS[pid].cpu.map((p) => ({ ...p })));
                  setSelectedPresetLabel(presetTitle);
                  setManuallyModified(false);
                }}
                className="cursor-pointer rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition-colors"
                style={{
                  backgroundColor: isPicked ? "var(--accent-soft)" : "var(--bg-well)",
                  color: isPicked ? "var(--accent)" : "var(--text-secondary)",
                  border: `1px solid ${isPicked ? "var(--accent)" : "var(--border-subtle)"}`,
                }}
              >
                {presetTitle}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          <span
            className="rounded-lg px-2.5 py-1 text-[11px] font-medium"
            style={{
              backgroundColor: manuallyModified
                ? "rgba(234, 179, 8, 0.14)"
                : isCurveActive
                  ? "var(--accent-soft)"
                  : "var(--bg-well)",
              color: manuallyModified
                ? "var(--warn)"
                : isCurveActive
                  ? "var(--accent)"
                  : "var(--text-secondary)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            {graphBadgeText}
          </span>

          <button
            type="button"
            onClick={() => {
              onResetFans(editProfile);
              setSelectedPresetLabel(null);
              setManuallyModified(false);
            }}
            className="flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium"
            style={{
              backgroundColor: "var(--bg-well)",
              color: "var(--text-secondary)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <RotateCcw size={13} />
            <span>{t("fans.reset")}</span>
          </button>

          <button
            type="button"
            onClick={() => {
              onApplyFans(
                editProfile,
                activeCurveName,
                fanCurves.supportedCpu ? cpuPts : null,
                fanCurves.supportedGpu ? gpuPts : null,
                fanCurves.supportedMid ? midPts : null
              );
              setManuallyModified(false);
            }}
            className="flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12px] font-semibold transition-transform"
            style={{
              backgroundColor: "var(--accent)",
              color: "var(--accent-fg)",
              outline: manuallyModified ? "2px solid var(--text-primary)" : "none",
              outlineOffset: "1px",
            }}
          >
            <Check size={13} strokeWidth={2.2} />
            <span>{t("fans.apply")}</span>
          </button>
        </div>
      </div>

      {/* Dynamic 1 / 2 / 3 Fan 8-Point SVG Fan Curve Editors */}
      {fanChannelCount === 0 ? (
        <div
          className="surface-card flex flex-1 items-center justify-center gap-2.5 p-6 text-[12.5px]"
          style={{ color: "var(--text-secondary)" }}
        >
          <ShieldAlert size={18} style={{ color: "var(--warn)" }} />
          <span>{t("fans.unsupported")}</span>
        </div>
      ) : (
        <div className={`grid min-h-[260px] flex-1 ${fanGridClass} gap-3.5`}>
          {fanCurves.supportedCpu && (
            <FanCurveGraph
              title={t("fans.cpuCurve")}
              points={cpuPts}
              liveTemp={telemetry.cpuTemp}
              liveRpm={telemetry.cpuFanRpm}
              enabled={isCurveActive && !manuallyModified}
              isAutoReference={!isCurveActive && !manuallyModified && !selectedPresetLabel}
              statusLabel={graphBadgeText}
              highlighted={focusTarget === "cpu"}
              onChange={(next) => {
                setCpuPts(next);
                setManuallyModified(true);
              }}
            />
          )}
          {fanCurves.supportedGpu && (
            <FanCurveGraph
              title={t("fans.gpuCurve")}
              points={gpuPts}
              liveTemp={telemetry.gpuTemp}
              liveRpm={telemetry.gpuFanRpm}
              enabled={isCurveActive && !manuallyModified}
              isAutoReference={!isCurveActive && !manuallyModified && !selectedPresetLabel}
              statusLabel={graphBadgeText}
              highlighted={focusTarget === "gpu"}
              onChange={(next) => {
                setGpuPts(next);
                setManuallyModified(true);
              }}
            />
          )}
          {fanCurves.supportedMid && (
            <FanCurveGraph
              title={t("fans.midCurve")}
              points={midPts}
              liveTemp={telemetry.cpuTemp}
              liveRpm={telemetry.midFanRpm ?? 0}
              enabled={isCurveActive && !manuallyModified}
              isAutoReference={!isCurveActive && !manuallyModified && !selectedPresetLabel}
              statusLabel={graphBadgeText}
              onChange={(next) => {
                setMidPts(next);
                setManuallyModified(true);
              }}
            />
          )}
        </div>
      )}

      {/* Safety Notice */}
      <div
        className="flex shrink-0 items-center gap-2 rounded-xl px-3.5 py-2 text-[11.5px]"
        style={{
          backgroundColor: "var(--bg-well)",
          color: "var(--text-secondary)",
          border: "1px solid var(--border-subtle)",
        }}
      >
        <ShieldAlert size={14} style={{ color: "var(--warn)", flexShrink: 0 }} />
        <span>{t("fans.safetyNote")}</span>
      </div>

      {/* CPU & GPU Power Limits with 1-Click Reset Defaults */}
      {hasPowerLimits && (
        <div className="surface-card flex shrink-0 flex-col gap-3 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-semibold">
              <Cpu size={15} strokeWidth={1.75} style={{ color: "var(--accent)" }} />
              <span>{t("power.title")}</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onResetPowerLimits}
                className="flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-medium transition-colors"
                style={{
                  backgroundColor: "var(--bg-well)",
                  color: "var(--text-secondary)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <RotateCcw size={13} />
                <span>{t("power.reset")}</span>
              </button>
              <button
                type="button"
                onClick={() =>
                  onApplyPowerLimits({
                    pl1Spl: powerLimits.pl1Spl ? pl1 : undefined,
                    pl2Sppt: powerLimits.pl2Sppt ? pl2 : undefined,
                    pl3Fppt: powerLimits.pl3Fppt ? pl3 : undefined,
                    nvDynamicBoost: powerLimits.nvDynamicBoost ? nvBoost : undefined,
                    nvTempTarget: powerLimits.nvTempTarget ? nvTemp : undefined,
                  })
                }
                className="flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12px] font-semibold"
                style={{ backgroundColor: "var(--accent)", color: "var(--accent-fg)" }}
              >
                <Check size={13} strokeWidth={2.2} />
                <span>{t("power.apply")}</span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-x-6 gap-y-4 md:grid-cols-2 lg:grid-cols-3">
            {powerLimits.pl1Spl && (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                    {t("power.spl")}
                  </span>
                  <span className="font-mono-num shrink-0 font-semibold">{pl1}W</span>
                </div>
                <input
                  type="range"
                  min={powerLimits.pl1Spl.min}
                  max={powerLimits.pl1Spl.max}
                  value={pl1}
                  onChange={(e) => setPl1(Number(e.target.value))}
                  className="vane-slider"
                />
                <div className="font-mono-num flex justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                  <span>{powerLimits.pl1Spl.min}W</span>
                  <span>{powerLimits.pl1Spl.max}W</span>
                </div>
              </div>
            )}

            {powerLimits.pl2Sppt && (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                    {t("power.sppt")}
                  </span>
                  <span className="font-mono-num shrink-0 font-semibold">{pl2}W</span>
                </div>
                <input
                  type="range"
                  min={powerLimits.pl2Sppt.min}
                  max={powerLimits.pl2Sppt.max}
                  value={pl2}
                  onChange={(e) => setPl2(Number(e.target.value))}
                  className="vane-slider"
                />
                <div className="font-mono-num flex justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                  <span>{powerLimits.pl2Sppt.min}W</span>
                  <span>{powerLimits.pl2Sppt.max}W</span>
                </div>
              </div>
            )}

            {powerLimits.pl3Fppt && (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                    {t("power.fppt")}
                  </span>
                  <span className="font-mono-num shrink-0 font-semibold">{pl3}W</span>
                </div>
                <input
                  type="range"
                  min={powerLimits.pl3Fppt.min}
                  max={powerLimits.pl3Fppt.max}
                  value={pl3}
                  onChange={(e) => setPl3(Number(e.target.value))}
                  className="vane-slider"
                />
                <div className="font-mono-num flex justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                  <span>{powerLimits.pl3Fppt.min}W</span>
                  <span>{powerLimits.pl3Fppt.max}W</span>
                </div>
              </div>
            )}

            {powerLimits.nvDynamicBoost && (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                    {t("power.nvBoost")}
                  </span>
                  <span className="font-mono-num shrink-0 font-semibold">{nvBoost}W</span>
                </div>
                <input
                  type="range"
                  min={powerLimits.nvDynamicBoost.min}
                  max={powerLimits.nvDynamicBoost.max}
                  value={nvBoost}
                  onChange={(e) => setNvBoost(Number(e.target.value))}
                  className="vane-slider"
                />
                <div className="font-mono-num flex justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                  <span>{powerLimits.nvDynamicBoost.min}W</span>
                  <span>{powerLimits.nvDynamicBoost.max}W</span>
                </div>
              </div>
            )}

            {powerLimits.nvTempTarget && (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                    {t("power.nvTemp")}
                  </span>
                  <span className="font-mono-num shrink-0 font-semibold">{nvTemp}°C</span>
                </div>
                <input
                  type="range"
                  min={powerLimits.nvTempTarget.min}
                  max={powerLimits.nvTempTarget.max}
                  value={nvTemp}
                  onChange={(e) => setNvTemp(Number(e.target.value))}
                  className="vane-slider"
                />
                <div className="font-mono-num flex justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                  <span>{powerLimits.nvTempTarget.min}°C</span>
                  <span>{powerLimits.nvTempTarget.max}°C</span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
