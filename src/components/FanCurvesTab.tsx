import React, { useEffect, useState } from "react";
import { Check, Cpu, RotateCcw, ShieldAlert } from "lucide-react";
import type { FanPoint, ProfileId, SystemBootstrap } from "../types";
import { FanCurveGraph } from "./FanCurveGraph";

interface FanCurvesTabProps {
  data: SystemBootstrap;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onApplyFans: (profile: string, cpuPoints: FanPoint[] | null, gpuPoints: FanPoint[] | null) => void;
  onResetFans: (profile: string) => void;
  onApplyPowerLimits: (limits: {
    pl1Spl?: number;
    pl2Sppt?: number;
    pl3Fppt?: number;
    nvDynamicBoost?: number;
    nvTempTarget?: number;
  }) => void;
}

const FAN_PRESETS: Record<"quiet" | "balanced" | "aggressive", { cpu: FanPoint[]; gpu: FanPoint[] }> = {
  quiet: {
    cpu: [
      { temp: 45, pct: 0 },
      { temp: 55, pct: 10 },
      { temp: 62, pct: 20 },
      { temp: 70, pct: 32 },
      { temp: 76, pct: 45 },
      { temp: 82, pct: 55 },
      { temp: 88, pct: 70 },
      { temp: 94, pct: 85 },
    ],
    gpu: [
      { temp: 45, pct: 0 },
      { temp: 55, pct: 12 },
      { temp: 62, pct: 22 },
      { temp: 68, pct: 35 },
      { temp: 74, pct: 48 },
      { temp: 80, pct: 60 },
      { temp: 86, pct: 75 },
      { temp: 92, pct: 90 },
    ],
  },
  balanced: {
    cpu: [
      { temp: 40, pct: 0 },
      { temp: 50, pct: 18 },
      { temp: 58, pct: 30 },
      { temp: 65, pct: 44 },
      { temp: 72, pct: 58 },
      { temp: 78, pct: 72 },
      { temp: 85, pct: 84 },
      { temp: 92, pct: 96 },
    ],
    gpu: [
      { temp: 40, pct: 0 },
      { temp: 50, pct: 20 },
      { temp: 58, pct: 34 },
      { temp: 65, pct: 48 },
      { temp: 72, pct: 62 },
      { temp: 78, pct: 76 },
      { temp: 85, pct: 88 },
      { temp: 90, pct: 100 },
    ],
  },
  aggressive: {
    cpu: [
      { temp: 35, pct: 20 },
      { temp: 45, pct: 35 },
      { temp: 55, pct: 50 },
      { temp: 62, pct: 65 },
      { temp: 70, pct: 78 },
      { temp: 76, pct: 88 },
      { temp: 85, pct: 96 },
      { temp: 90, pct: 100 },
    ],
    gpu: [
      { temp: 35, pct: 22 },
      { temp: 45, pct: 38 },
      { temp: 55, pct: 54 },
      { temp: 62, pct: 68 },
      { temp: 70, pct: 82 },
      { temp: 76, pct: 92 },
      { temp: 85, pct: 100 },
      { temp: 90, pct: 100 },
    ],
  },
};

export const FanCurvesTab: React.FC<FanCurvesTabProps> = ({
  data,
  t,
  onApplyFans,
  onResetFans,
  onApplyPowerLimits,
}) => {
  const { fanCurves, telemetry, config, profile, powerLimits } = data;
  const [editProfile, setEditProfile] = useState<ProfileId>(profile);
  const [cpuPts, setCpuPts] = useState<FanPoint[]>(fanCurves.cpuPoints);
  const [gpuPts, setGpuPts] = useState<FanPoint[]>(fanCurves.gpuPoints);
  const [dirtyFans, setDirtyFans] = useState(false);

  // CPU & GPU Power limit slider local state
  const [pl1, setPl1] = useState<number>(powerLimits.pl1Spl?.current ?? 45);
  const [pl2, setPl2] = useState<number>(powerLimits.pl2Sppt?.current ?? 65);
  const [pl3, setPl3] = useState<number>(powerLimits.pl3Fppt?.current ?? 80);
  const [nvBoost, setNvBoost] = useState<number>(powerLimits.nvDynamicBoost?.current ?? 25);
  const [nvTemp, setNvTemp] = useState<number>(powerLimits.nvTempTarget?.current ?? 87);

  useEffect(() => {
    const saved = config.savedFanCurves[editProfile];
    if (saved && saved.cpu.length === 8 && saved.gpu.length === 8) {
      setCpuPts(saved.cpu.map((p) => ({ ...p })));
      setGpuPts(saved.gpu.map((p) => ({ ...p })));
    } else {
      setCpuPts(fanCurves.cpuPoints.map((p) => ({ ...p })));
      setGpuPts(fanCurves.gpuPoints.map((p) => ({ ...p })));
    }
    setDirtyFans(false);
  }, [editProfile, config.savedFanCurves, fanCurves.cpuPoints, fanCurves.gpuPoints]);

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

  const isCustomForSelected =
    (editProfile === profile && (fanCurves.cpuEnabled || fanCurves.gpuEnabled)) ||
    Boolean(config.savedFanCurves[editProfile]?.enabled);

  return (
    <div className="flex flex-col gap-4">
      {/* Top Toolbar: Profile Selector, Armoury Presets, Reset & Apply */}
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
          ).map(([pid, key]) => (
            <button
              key={pid}
              type="button"
              onClick={() => {
                setCpuPts(FAN_PRESETS[pid].cpu.map((p) => ({ ...p })));
                setGpuPts(FAN_PRESETS[pid].gpu.map((p) => ({ ...p })));
                setDirtyFans(true);
              }}
              className="cursor-pointer rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition-colors hover:opacity-90"
              style={{
                backgroundColor: "var(--bg-well)",
                color: "var(--text-secondary)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              {t(key)}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          {dirtyFans && (
            <span className="text-[11px]" style={{ color: "var(--warn)" }}>
              {t("fans.unsaved")}
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              onResetFans(editProfile);
              setDirtyFans(false);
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
                fanCurves.supportedCpu ? cpuPts : null,
                fanCurves.supportedGpu ? gpuPts : null
              );
              setDirtyFans(false);
            }}
            className="flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12px] font-semibold"
            style={{ backgroundColor: "var(--accent)", color: "var(--accent-fg)" }}
          >
            <Check size={13} strokeWidth={2.2} />
            <span>{t("fans.apply")}</span>
          </button>
        </div>
      </div>

      {/* Wide Side-by-Side CPU & GPU 8-Point SVG Fan Curve Editors */}
      {!fanCurves.supportedCpu && !fanCurves.supportedGpu ? (
        <div className="surface-card flex items-center gap-2.5 p-6 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
          <ShieldAlert size={18} style={{ color: "var(--warn)" }} />
          <span>{t("fans.unsupported")}</span>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          {fanCurves.supportedCpu && (
            <FanCurveGraph
              title={t("fans.cpuCurve")}
              points={cpuPts}
              liveTemp={telemetry.cpuTemp}
              liveRpm={telemetry.cpuFanRpm}
              enabled={isCustomForSelected}
              statusLabel={isCustomForSelected ? t("fans.statusCustom") : t("fans.statusAuto")}
              onChange={(next) => {
                setCpuPts(next);
                setDirtyFans(true);
              }}
            />
          )}
          {fanCurves.supportedGpu && (
            <FanCurveGraph
              title={t("fans.gpuCurve")}
              points={gpuPts}
              liveTemp={telemetry.gpuTemp}
              liveRpm={telemetry.gpuFanRpm}
              enabled={isCustomForSelected}
              statusLabel={isCustomForSelected ? t("fans.statusCustom") : t("fans.statusAuto")}
              onChange={(next) => {
                setGpuPts(next);
                setDirtyFans(true);
              }}
            />
          )}
        </div>
      )}

      {/* Safety Notice */}
      <div
        className="flex items-center gap-2 rounded-xl px-3.5 py-2 text-[11.5px]"
        style={{
          backgroundColor: "var(--bg-well)",
          color: "var(--text-secondary)",
          border: "1px solid var(--border-subtle)",
        }}
      >
        <ShieldAlert size={14} style={{ color: "var(--warn)", flexShrink: 0 }} />
        <span>{t("fans.safetyNote")}</span>
      </div>

      {/* CPU & GPU Power Limits (Armoury Crate Manual Mode) */}
      {hasPowerLimits && (
        <div className="surface-card flex flex-col gap-3 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-[13px] font-semibold">
              <Cpu size={15} strokeWidth={1.75} style={{ color: "var(--accent)" }} />
              <span>{t("power.title")}</span>
            </div>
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

          <div className="grid grid-cols-3 gap-4">
            {powerLimits.pl1Spl && (
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{t("power.spl")}</span>
                  <span className="font-mono-num font-semibold">{pl1}W</span>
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
                <div className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{t("power.sppt")}</span>
                  <span className="font-mono-num font-semibold">{pl2}W</span>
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
                <div className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{t("power.fppt")}</span>
                  <span className="font-mono-num font-semibold">{pl3}W</span>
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
                <div className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{t("power.nvBoost")}</span>
                  <span className="font-mono-num font-semibold">{nvBoost}W</span>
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
                <div className="flex items-center justify-between text-[11.5px]">
                  <span style={{ color: "var(--text-secondary)" }}>{t("power.nvTemp")}</span>
                  <span className="font-mono-num font-semibold">{nvTemp}°C</span>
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
