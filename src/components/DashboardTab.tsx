import React, { useEffect, useState } from "react";
import {
  BatteryCharging,
  ChevronRight,
  Cpu,
  Fan,
  Flame,
  Gauge,
  Gpu,
  Keyboard,
  Leaf,
  Loader2,
  Monitor,
  RotateCw,
  Sliders,
  Volume2,
  Zap,
} from "lucide-react";
import type { GpuModeId, ProfileId, SystemBootstrap } from "../types";
import { CircularGauge } from "./CircularGauge";

interface DashboardTabProps {
  data: SystemBootstrap;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onSelectProfile: (profile: ProfileId) => void;
  onSelectGpuMode: (mode: GpuModeId) => Promise<void> | void;
  onToggleOverdrive: (enabled: boolean) => void;
  onToggleCpuBoost: (enabled: boolean) => void;
  onToggleBootSound: (enabled: boolean) => void;
  onToggleAcBatAuto: (enabled: boolean) => void;
  onSetBatteryLimit: (limit: number) => void;
  onSetKbdBrightness: (level: number) => void;
  onSetKbdRgb: (mode: number, r: number, g: number, b: number, speed: number) => void;
  onOpenManual: (focus?: "cpu" | "gpu") => void;
  onOpenAura: () => void;
  onRebootSystem: () => void;
  onCancelPendingGpu: () => Promise<void> | void;
}

const QUICK_SWATCHES: [number, number, number][] = [
  [229, 142, 38],
  [225, 29, 72],
  [20, 184, 166],
  [56, 189, 248],
  [168, 85, 247],
  [244, 244, 245],
];

const ToggleSwitch: React.FC<{ checked: boolean; onToggle: () => void }> = ({
  checked,
  onToggle,
}) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    onClick={(e) => {
      e.stopPropagation();
      onToggle();
    }}
    className="relative h-5 w-9 shrink-0 cursor-pointer rounded-full transition-colors"
    style={{
      backgroundColor: checked ? "var(--accent)" : "var(--bg-well)",
      border: "1px solid var(--border-subtle)",
    }}
  >
    <span
      className="block h-3.5 w-3.5 rounded-full transition-transform"
      style={{
        backgroundColor: checked ? "var(--accent-fg)" : "var(--text-secondary)",
        transform: checked ? "translateX(17px)" : "translateX(2px)",
      }}
    />
  </button>
);

export const DashboardTab: React.FC<DashboardTabProps> = ({
  data,
  t,
  onSelectProfile,
  onSelectGpuMode,
  onToggleOverdrive,
  onToggleCpuBoost,
  onToggleBootSound,
  onToggleAcBatAuto,
  onSetBatteryLimit,
  onSetKbdBrightness,
  onSetKbdRgb,
  onOpenManual,
  onOpenAura,
  onRebootSystem,
  onCancelPendingGpu,
}) => {
  const { telemetry, capabilities, profile, gpu, batteryLimit, keyboard, powerLimits, config } =
    data;
  const [sliderBat, setSliderBat] = useState<number>(batteryLimit ?? 80);
  const [rebootMinimized, setRebootMinimized] = useState(false);
  const [confirmReboot, setConfirmReboot] = useState(false);
  const [gpuBusy, setGpuBusy] = useState<GpuModeId | "cancel" | null>(null);

  const triggerGpuMode = async (mode: GpuModeId) => {
    if (gpuBusy !== null) return;
    setGpuBusy(mode);
    try {
      await onSelectGpuMode(mode);
    } finally {
      setGpuBusy(null);
    }
  };

  const triggerCancelPendingGpu = async () => {
    if (gpuBusy !== null) return;
    setGpuBusy("cancel");
    try {
      await onCancelPendingGpu();
    } finally {
      setGpuBusy(null);
    }
  };

  useEffect(() => {
    if (batteryLimit !== null) setSliderBat(batteryLimit);
  }, [batteryLimit]);

  useEffect(() => {
    if (gpu.pendingReboot) {
      setRebootMinimized(false);
      setConfirmReboot(false);
    }
  }, [gpu.pendingReboot, gpu.pendingMode]);

  const cpuPct = telemetry.cpuTemp !== null ? telemetry.cpuTemp : 0;
  const gpuPct = telemetry.gpuTemp !== null ? telemetry.gpuTemp : 0;
  const maxFanRpm = Math.max(
    telemetry.cpuFanRpm,
    telemetry.gpuFanRpm,
    telemetry.midFanRpm ?? 0
  );
  const fanSubText =
    telemetry.midFanRpm !== undefined && telemetry.midFanRpm !== null
      ? `CPU ${telemetry.cpuFanRpm} · GPU ${telemetry.gpuFanRpm} · MID ${telemetry.midFanRpm}`
      : `CPU ${telemetry.cpuFanRpm} · GPU ${telemetry.gpuFanRpm}`;
  const fanPct = Math.min(100, (maxFanRpm / 6000) * 100);
  const batPct = telemetry.batteryPercent ?? 0;

  const cleanGpuShort = (name: string) =>
    name.replace(/\s*\((iGPU|dGPU)\)\s*/gi, "").trim();

  const igpuShort = data.device.igpuShortName ? cleanGpuShort(data.device.igpuShortName) : "";
  const dgpuShort = data.device.dgpuShortName ? cleanGpuShort(data.device.dgpuShortName) : "";
  const hasDualGpu = Boolean(igpuShort && dgpuShort && gpu.currentMode !== "ultimate");

  const gpuDisplayLabel =
    telemetry.gpuSource === "dgpu" && dgpuShort
      ? dgpuShort
      : igpuShort || dgpuShort || t("gauge.gpu");

  const gpuSubLabel = hasDualGpu
    ? telemetry.gpuSource === "dgpu"
      ? `${dgpuShort} (${t("gpu.badgeActive")}) · ${igpuShort}`
      : `${igpuShort} (${t("gpu.badgeActive")}) · ${dgpuShort} (${
          telemetry.gpuSource === "disabled"
            ? t("telemetry.stateOff")
            : t("telemetry.stateSleep")
        })`
    : telemetry.gpuSource === "sleeping"
      ? t("telemetry.dgpuSleeping")
      : telemetry.gpuSource === "disabled"
        ? t("telemetry.dgpuDisabled")
        : telemetry.gpuSource === "dgpu"
          ? t("telemetry.dgpuActive")
          : t("telemetry.igpu");

  const gpuModes: GpuModeId[] = [];
  if (gpu.dgpuDisableSupported) gpuModes.push("eco");
  gpuModes.push("hybrid");
  if (gpu.dgpuDisableSupported) gpuModes.push("optimized");
  if (gpu.muxSupported) gpuModes.push("ultimate");

  const modeCards: { id: ProfileId; Icon: React.ElementType; titleKey: string; descKey: string }[] =
    [
      { id: "quiet", Icon: Leaf, titleKey: "profile.quiet", descKey: "profile.quietDesc" },
      { id: "balanced", Icon: Gauge, titleKey: "profile.balanced", descKey: "profile.balancedDesc" },
      {
        id: "performance",
        Icon: Flame,
        titleKey: "profile.performance",
        descKey: "profile.performanceDesc",
      },
      { id: "manual", Icon: Sliders, titleKey: "profile.manual", descKey: "profile.manualDesc" },
    ];

  return (
    <div className="flex flex-1 min-h-full flex-col gap-4">
      {/* 1. Top Row: 4 Clickable SVG Circular Gauges with Real Hardware Names */}
      <div className="grid grid-cols-4 gap-3.5">
        <CircularGauge
          label={data.device.cpuShortName || t("gauge.cpu")}
          valueText={telemetry.cpuTemp !== null ? `${telemetry.cpuTemp.toFixed(0)}°` : "--"}
          subText={`${telemetry.cpuFanRpm} RPM`}
          percent={cpuPct}
          tone={cpuPct >= 88 ? "danger" : cpuPct >= 76 ? "warn" : "accent"}
          icon={<Cpu size={14} strokeWidth={1.75} />}
          onClick={() => onOpenManual("cpu")}
        />

        <CircularGauge
          label={gpuDisplayLabel}
          valueText={telemetry.gpuTemp !== null ? `${telemetry.gpuTemp.toFixed(0)}°` : "--"}
          subText={gpuSubLabel}
          percent={gpuPct}
          tone={gpuPct >= 82 ? "danger" : gpuPct >= 72 ? "warn" : "ok"}
          icon={<Gpu size={14} strokeWidth={1.75} />}
          onClick={() => onOpenManual("gpu")}
        />

        <CircularGauge
          label={t("gauge.fans")}
          valueText={`${maxFanRpm}`}
          subText={fanSubText}
          percent={fanPct}
          tone="accent"
          icon={<Fan size={14} strokeWidth={1.75} />}
          onClick={() => onOpenManual()}
        />

        <CircularGauge
          label={t("gauge.battery")}
          valueText={telemetry.batteryPercent !== null ? `${telemetry.batteryPercent}%` : "--"}
          subText={
            telemetry.batteryHealth !== null
              ? `${t("gauge.health")} ${telemetry.batteryHealth.toFixed(0)}%${
                  telemetry.batteryVoltageV !== null ? ` · ${telemetry.batteryVoltageV.toFixed(1)}V` : ""
                }`
              : telemetry.batteryStatus
          }
          percent={batPct}
          tone={batPct <= 20 && !telemetry.onAc ? "danger" : "ok"}
          icon={<BatteryCharging size={14} strokeWidth={1.75} />}
        />
      </div>

      {/* 2. Middle Row: 4 Armoury Crate Operating Mode Cards */}
      {capabilities.profileControl && (
        <div>
          <div className="mb-2 flex items-center justify-between">
            <span className="text-[12.5px] font-semibold tracking-tight">{t("profile.title")}</span>
            <span className="font-mono-num text-[11px]" style={{ color: "var(--accent)" }}>
              {t(`profile.${profile}`)}
            </span>
          </div>
          <div className="grid grid-cols-4 gap-3.5">
            {modeCards.map(({ id, Icon, titleKey, descKey }) => {
              const active = profile === id;
              return (
                <button
                  key={id}
                  type="button"
                  data-active={active}
                  onClick={() => onSelectProfile(id)}
                  className="mode-card flex cursor-pointer flex-col items-start gap-2.5 p-4 text-left"
                >
                  <div className="flex w-full items-center justify-between">
                    <div
                      className="flex h-8 w-8 items-center justify-center rounded-lg"
                      style={{
                        backgroundColor: active ? "var(--accent)" : "var(--bg-well)",
                        color: active ? "var(--accent-fg)" : "var(--text-secondary)",
                      }}
                    >
                      <Icon size={16} strokeWidth={1.9} />
                    </div>
                    {active && (
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: "var(--accent)" }}
                      />
                    )}
                  </div>
                  <div>
                    <div className="text-[13.5px] font-semibold">{t(titleKey)}</div>
                    <div className="mt-0.5 text-[11px] leading-snug" style={{ color: "var(--text-muted)" }}>
                      {t(descKey)}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* 3. Bottom Row: Balanced 2x2 Grid (natural height on small windows, stretches cleanly on full-screen) */}
      <div className="grid flex-1 grid-cols-2 gap-3.5 auto-rows-fr">
        {/* GPU Mode Card */}
        {gpu.supported && (
          <div className="surface-card flex flex-col justify-start gap-3.5 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-[13px] font-semibold">
                <Gpu size={15} strokeWidth={1.75} style={{ color: "var(--accent)" }} />
                <span>{t("gpu.title")}</span>
              </div>
              <span className="font-mono-num text-[11px]" style={{ color: "var(--text-secondary)" }}>
                {t(`gpu.${gpu.currentMode}`)}
              </span>
            </div>

            <div
              className="grid gap-1.5"
              style={{ gridTemplateColumns: `repeat(${gpuModes.length}, minmax(0, 1fr))` }}
            >
              {gpuModes.map((m) => {
                const isCurrent = gpu.currentMode === m;
                const isPending = gpu.pendingReboot && gpu.pendingMode === m;
                const isLoading = gpuBusy === m;
                const isDisabled = gpuBusy !== null;
                return (
                  <button
                    key={m}
                    type="button"
                    disabled={isDisabled}
                    title={t(`gpu.${m}Desc`)}
                    onClick={() => triggerGpuMode(m)}
                    className={`flex flex-col items-center justify-start gap-1 rounded-xl px-2 py-2.5 text-center transition-colors ${
                      isDisabled ? "cursor-wait opacity-75" : "cursor-pointer"
                    }`}
                    style={{
                      backgroundColor: isCurrent
                        ? "var(--accent)"
                        : isPending
                          ? "var(--accent-soft)"
                          : "var(--bg-well)",
                      color: isCurrent
                        ? "var(--accent-fg)"
                        : isPending
                          ? "var(--accent)"
                          : "var(--text-secondary)",
                      border: isPending
                        ? "1.5px dashed var(--accent)"
                        : isCurrent
                          ? "1px solid var(--accent)"
                          : "1px solid var(--border-subtle)",
                    }}
                  >
                    <span className="flex items-center gap-1 text-[12px] font-semibold">
                      {isLoading && <Loader2 size={12} className="animate-spin" />}
                      <span>{t(`gpu.${m}`)}</span>
                    </span>
                    <span
                      className="line-clamp-2 min-h-[24px] text-[9.5px] leading-tight"
                      style={{
                        color: isCurrent
                          ? "var(--accent-fg)"
                          : isPending
                            ? "var(--accent)"
                            : "var(--text-muted)",
                        opacity: isCurrent ? 0.85 : 1,
                      }}
                    >
                      {t(`gpu.${m}Short`)}
                    </span>
                    <div className="flex h-5 items-center justify-center">
                      {isCurrent && (
                        <span
                          className="rounded-full px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide"
                          style={{ backgroundColor: "rgba(0,0,0,0.16)" }}
                        >
                          {t("gpu.badgeActive")}
                        </span>
                      )}
                      {isPending && !isCurrent && (
                        <span className="text-[9px] font-semibold">
                          {t("gpu.badgePending")}
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-col gap-2">
              <div className="text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                {t(`gpu.${gpu.pendingMode ?? gpu.currentMode}Desc`)}
              </div>

              {gpu.pendingReboot && gpu.pendingMode && (
                rebootMinimized ? (
                  <button
                    type="button"
                    onClick={() => setRebootMinimized(false)}
                    className="flex cursor-pointer items-center justify-between rounded-lg px-2.5 py-1.5 text-[11px] font-medium"
                    style={{
                      backgroundColor: "var(--accent-soft)",
                      color: "var(--accent)",
                      border: "1px dashed var(--accent)",
                    }}
                  >
                    <span className="truncate">
                      {t("gpu.rebootSummary", {
                        current: t(`gpu.${gpu.currentMode}`),
                        pending: t(`gpu.${gpu.pendingMode}`),
                      })}
                    </span>
                    <RotateCw size={12} className="shrink-0" />
                  </button>
                ) : (
                  <div
                    className="flex flex-col gap-2 rounded-xl p-2.5 text-[11.5px]"
                    style={{
                      backgroundColor: "var(--accent-soft)",
                      border: "1px solid var(--accent)",
                    }}
                  >
                    <div className="font-medium" style={{ color: "var(--text-primary)" }}>
                      {confirmReboot
                        ? t("gpu.rebootConfirm")
                        : t("gpu.rebootSummary", {
                            current: t(`gpu.${gpu.currentMode}`),
                            pending: t(`gpu.${gpu.pendingMode}`),
                          })}
                    </div>

                    <div className="flex items-center justify-end gap-2">
                      {confirmReboot ? (
                        <>
                          <button
                            type="button"
                            onClick={() => setConfirmReboot(false)}
                            className="cursor-pointer rounded-lg px-2.5 py-1 text-[11px] font-medium"
                            style={{
                              backgroundColor: "var(--bg-surface)",
                              color: "var(--text-secondary)",
                            }}
                          >
                            {t("gpu.rebootCancel")}
                          </button>
                          <button
                            type="button"
                            onClick={onRebootSystem}
                            className="flex cursor-pointer items-center gap-1 rounded-lg px-3 py-1 text-[11px] font-semibold"
                            style={{ backgroundColor: "var(--danger)", color: "#ffffff" }}
                          >
                            <RotateCw size={12} />
                            <span>{t("gpu.rebootConfirmYes")}</span>
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            disabled={gpuBusy !== null}
                            onClick={triggerCancelPendingGpu}
                            className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-medium ${
                              gpuBusy !== null ? "cursor-wait opacity-70" : "cursor-pointer"
                            }`}
                            style={{
                              backgroundColor: "var(--bg-surface)",
                              color: "var(--text-primary)",
                              border: "1px solid var(--border-subtle)",
                            }}
                          >
                            {gpuBusy === "cancel" && <Loader2 size={11} className="animate-spin" />}
                            <span>{t("gpu.cancelPending")}</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => setRebootMinimized(true)}
                            className="cursor-pointer rounded-lg px-2 py-1 text-[11px] font-medium"
                            style={{
                              backgroundColor: "transparent",
                              color: "var(--text-secondary)",
                            }}
                          >
                            {t("gpu.rebootLater")}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmReboot(true)}
                            className="flex cursor-pointer items-center gap-1 rounded-lg px-3 py-1 text-[11px] font-semibold"
                            style={{
                              backgroundColor: "var(--accent)",
                              color: "var(--accent-fg)",
                            }}
                          >
                            <RotateCw size={12} />
                            <span>{t("gpu.rebootNow")}</span>
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                )
              )}
            </div>
          </div>
        )}

        {/* Battery Charge Limit Card */}
        {capabilities.batteryLimit && (
          <div className="surface-card flex flex-col justify-start gap-3.5 p-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="flex items-center gap-2 text-[13px] font-semibold">
                  <BatteryCharging size={15} strokeWidth={1.75} style={{ color: "var(--ok)" }} />
                  <span>{t("battery.title")}</span>
                </div>
                <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {t("battery.subtitle")}
                </div>
              </div>
              <span className="font-mono-num text-[17px] font-bold" style={{ color: "var(--accent)" }}>
                {sliderBat}%
              </span>
            </div>

            <input
              type="range"
              min={60}
              max={100}
              step={5}
              value={sliderBat}
              onChange={(e) => setSliderBat(Number(e.target.value))}
              onMouseUp={() => onSetBatteryLimit(sliderBat)}
              onTouchEnd={() => onSetBatteryLimit(sliderBat)}
              className="vane-slider"
            />

            <div className="grid grid-cols-3 gap-2">
              {[60, 80, 100].map((val) => {
                const active = batteryLimit !== null && Math.abs(batteryLimit - val) <= 2;
                return (
                  <button
                    key={val}
                    type="button"
                    onClick={() => {
                      setSliderBat(val);
                      onSetBatteryLimit(val);
                    }}
                    className="font-mono-num cursor-pointer rounded-lg py-1.5 text-[12px] font-medium transition-colors"
                    style={{
                      backgroundColor: active ? "var(--accent-soft)" : "var(--bg-well)",
                      color: active ? "var(--accent)" : "var(--text-secondary)",
                      border: `1px solid ${active ? "var(--accent)" : "var(--border-subtle)"}`,
                    }}
                  >
                    {val}%
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* System Configuration Card */}
        <div className="surface-card flex flex-col justify-start gap-3.5 p-4">
          <div className="text-[13px] font-semibold">{t("sys.title")}</div>

          <div className="flex flex-col gap-2.5">
            {gpu.panelOverdriveSupported && (
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <Monitor size={14} style={{ color: "var(--text-secondary)", flexShrink: 0 }} />
                  <div className="min-w-0">
                    <div className="truncate text-[12px] font-medium">{t("sys.panelOverdrive")}</div>
                    <div className="truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                      {t("sys.panelOverdriveDesc")}
                    </div>
                  </div>
                </div>
                <ToggleSwitch
                  checked={gpu.panelOverdrive}
                  onToggle={() => onToggleOverdrive(!gpu.panelOverdrive)}
                />
              </div>
            )}

            {powerLimits.cpuBoostSupported && (
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <Zap size={14} style={{ color: "var(--text-secondary)", flexShrink: 0 }} />
                  <div className="min-w-0">
                    <div className="truncate text-[12px] font-medium">{t("sys.cpuBoost")}</div>
                    <div className="truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                      {t("sys.cpuBoostDesc")}
                    </div>
                  </div>
                </div>
                <ToggleSwitch
                  checked={powerLimits.cpuBoost}
                  onToggle={() => onToggleCpuBoost(!powerLimits.cpuBoost)}
                />
              </div>
            )}

            {powerLimits.bootSoundSupported && (
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <Volume2 size={14} style={{ color: "var(--text-secondary)", flexShrink: 0 }} />
                  <div className="min-w-0">
                    <div className="truncate text-[12px] font-medium">{t("sys.bootSound")}</div>
                    <div className="truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                      {t("sys.bootSoundDesc")}
                    </div>
                  </div>
                </div>
                <ToggleSwitch
                  checked={powerLimits.bootSound}
                  onToggle={() => onToggleBootSound(!powerLimits.bootSound)}
                />
              </div>
            )}

            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <BatteryCharging size={14} style={{ color: "var(--text-secondary)", flexShrink: 0 }} />
                <div className="min-w-0">
                  <div className="truncate text-[12px] font-medium">{t("sys.acBatAuto")}</div>
                  <div className="truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    {t("sys.acBatAutoDesc")}
                  </div>
                </div>
              </div>
              <ToggleSwitch
                checked={config.acBatAuto}
                onToggle={() => onToggleAcBatAuto(!config.acBatAuto)}
              />
            </div>
          </div>
        </div>

        {/* Quick Keyboard Lighting Card (Header clicks open Aura & Keyboard tab) */}
        {keyboard.supported && (
          <div className="surface-card flex flex-col justify-start gap-3.5 p-4">
            <button
              type="button"
              onClick={onOpenAura}
              className="group flex w-full cursor-pointer items-center justify-between rounded-lg text-left transition-colors"
            >
              <div className="flex items-center gap-2 text-[13px] font-semibold">
                <Keyboard size={15} strokeWidth={1.75} style={{ color: "var(--accent)" }} />
                <span>{t("keyboard.quickTitle")}</span>
              </div>
              <div className="flex items-center gap-1.5" style={{ color: "var(--text-muted)" }}>
                <span className="font-mono-num text-[11px]">
                  {keyboard.brightness}/{keyboard.maxBrightness}
                </span>
                <ChevronRight
                  size={14}
                  className="transition-transform group-hover:translate-x-0.5"
                />
              </div>
            </button>

            <div
              className="seg-well grid grid-cols-4 gap-1"
              onClick={(e) => e.stopPropagation()}
            >
              {(["off", "low", "med", "high"] as const).map((k, lvl) => (
                <button
                  key={k}
                  type="button"
                  data-active={keyboard.brightness === lvl}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSetKbdBrightness(lvl);
                  }}
                  className="seg-btn cursor-pointer py-1.5 text-[11.5px]"
                >
                  {t(`keyboard.${k}`)}
                </button>
              ))}
            </div>

            {keyboard.rgbSupported && (
              <div
                className="flex items-center justify-between gap-2"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="flex items-center gap-2">
                  {QUICK_SWATCHES.map(([r, g, b], i) => {
                    const isMatch = keyboard.red === r && keyboard.green === g && keyboard.blue === b;
                    return (
                      <button
                        key={i}
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSetKbdRgb(keyboard.mode, r, g, b, keyboard.speed);
                        }}
                        className="h-5 w-5 cursor-pointer rounded-full transition-transform hover:scale-110"
                        style={{
                          backgroundColor: `rgb(${r}, ${g}, ${b})`,
                          outline: isMatch
                            ? "2px solid var(--text-primary)"
                            : "1px solid var(--border-strong)",
                          outlineOffset: isMatch ? "1px" : "0px",
                        }}
                      />
                    );
                  })}
                </div>
                <div className="seg-well flex items-center gap-0.5">
                  {(["modeStatic", "modeBreathing", "modeCycle"] as const).map((mk, idx) => (
                    <button
                      key={mk}
                      type="button"
                      data-active={keyboard.mode === idx}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSetKbdRgb(idx, keyboard.red, keyboard.green, keyboard.blue, keyboard.speed);
                      }}
                      className="seg-btn cursor-pointer px-2 py-1 text-[10.5px]"
                    >
                      {t(`keyboard.${mk}`)}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
