import React, { useCallback, useEffect, useMemo, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import {
  Battery,
  Check,
  ChevronRight,
  Fan,
  Keyboard,
  LayoutDashboard,
  PlugZap,
  Settings,
  ShieldAlert,
} from "lucide-react";
import { AuraTab } from "./components/AuraTab";
import { DashboardTab } from "./components/DashboardTab";
import { FanCurvesTab } from "./components/FanCurvesTab";
import { SettingsTab } from "./components/SettingsTab";
import { createTranslator, resolveLocale } from "./i18n";
import type {
  AppConfig,
  BgStyleId,
  FanCurveState,
  FanPoint,
  GpuModeId,
  GpuState,
  HotkeyEventPayload,
  KeyboardState,
  LanguageId,
  PermissionStatus,
  PowerLimitsState,
  ProfileId,
  SystemBootstrap,
  TelemetrySnapshot,
  ThemeId,
} from "./types";

type NavPageId = "dashboard" | "manual" | "aura" | "settings";

interface StatusMsg {
  text: string;
  kind: "ok" | "error" | "idle";
}

export const App: React.FC = () => {
  const [data, setData] = useState<SystemBootstrap | null>(null);
  const [page, setPage] = useState<NavPageId>("dashboard");
  const [fanFocus, setFanFocus] = useState<"cpu" | "gpu" | undefined>(undefined);
  const [lastHotkey, setLastHotkey] = useState<HotkeyEventPayload | null>(null);
  const [status, setStatus] = useState<StatusMsg>({ text: "", kind: "idle" });
  const [sysPrefersLight, setSysPrefersLight] = useState<boolean>(() =>
    window.matchMedia("(prefers-color-scheme: light)").matches
  );

  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const handler = (e: MediaQueryListEvent) => setSysPrefersLight(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  useEffect(() => {
    let alive = true;
    invoke<SystemBootstrap>("get_system_bootstrap")
      .then((res) => {
        if (alive) setData(res);
      })
      .catch((err) => {
        if (alive) setStatus({ text: String(err), kind: "error" });
      });

    // Smart 2000ms telemetry polling — completely paused while window is hidden in tray
    let pollTimer: number | null = null;
    const pollOnce = () => {
      if (document.hidden) return;
      invoke<TelemetrySnapshot>("get_telemetry")
        .then((telemetry) => {
          if (alive) {
            setData((prev) => (prev ? { ...prev, telemetry } : prev));
          }
        })
        .catch(() => {});
    };

    const startPolling = () => {
      if (pollTimer === null && !document.hidden) {
        pollTimer = window.setInterval(pollOnce, 2000);
      }
    };
    const stopPolling = () => {
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const onVisChange = () => {
      if (document.hidden) {
        stopPolling();
      } else {
        pollOnce();
        startPolling();
      }
    };
    document.addEventListener("visibilitychange", onVisChange);
    startPolling();

    const unlistenProf = listen<string>("profile-changed", (event) => {
      const nextProf = event.payload as ProfileId;
      setData((prev) => (prev ? { ...prev, profile: nextProf } : prev));
    });

    const unlistenAc = listen<boolean>("ac-state-changed", () => {
      invoke<SystemBootstrap>("get_system_bootstrap")
        .then((res) => {
          if (alive) setData(res);
        })
        .catch(() => {});
    });

    const unlistenKbd = listen<KeyboardState>("keyboard-changed", (event) => {
      setData((prev) => (prev ? { ...prev, keyboard: event.payload } : prev));
    });

    const unlistenHotkey = listen<HotkeyEventPayload>("hotkey-pressed", (event) => {
      setLastHotkey(event.payload);
    });

    return () => {
      alive = false;
      stopPolling();
      document.removeEventListener("visibilitychange", onVisChange);
      unlistenProf.then((fn) => fn()).catch(() => {});
      unlistenAc.then((fn) => fn()).catch(() => {});
      unlistenKbd.then((fn) => fn()).catch(() => {});
      unlistenHotkey.then((fn) => fn()).catch(() => {});
    };
  }, []);

  const locale = useMemo(() => {
    if (!data) return "en";
    return resolveLocale(data.config.language, data.systemLocale);
  }, [data]);

  const t = useMemo(() => createTranslator(locale), [locale]);

  const resolvedTheme = useMemo(() => {
    const pref = data?.config.theme ?? "tuf";
    if (pref === "auto") return sysPrefersLight ? "daylight" : "tuf";
    return pref;
  }, [data?.config.theme, sysPrefersLight]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", resolvedTheme);
  }, [resolvedTheme]);

  const notify = useCallback((text: string, kind: "ok" | "error" = "ok") => {
    setStatus({ text, kind });
  }, []);

  const handleSelectProfile = async (profile: ProfileId) => {
    try {
      const applied = await invoke<ProfileId>("cmd_set_profile", { profile });
      setData((prev) => (prev ? { ...prev, profile: applied } : prev));
      notify(t("profile.applied", { name: t(`profile.${applied}`) }));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleSelectGpuMode = async (mode: GpuModeId) => {
    try {
      const gpu = await invoke<GpuState>("cmd_set_gpu_mode", { mode });
      setData((prev) => (prev ? { ...prev, gpu } : prev));
      notify(t("gpu.applied", { mode: t(`gpu.${mode}`) }));
    } catch (err) {
      const raw = String(err);
      if (raw.includes("ERR_GPU_BUSY")) {
        notify(t("gpu.errBusy"), "error");
      } else if (raw.includes("ERR_GPU_PENDING_MUX")) {
        notify(t("gpu.errPendingMux"), "error");
      } else {
        notify(raw, "error");
      }
    }
  };

  const handleCancelPendingGpu = async () => {
    try {
      const gpu = await invoke<GpuState>("cmd_cancel_pending_gpu");
      setData((prev) => (prev ? { ...prev, gpu } : prev));
      notify(t("gpu.pendingCancelled"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleToggleAutostart = async (enabled: boolean) => {
    try {
      const autostartEnabled = await invoke<boolean>("cmd_set_autostart", { enabled });
      setData((prev) => (prev ? { ...prev, autostartEnabled } : prev));
      notify(t("settings.saved"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleRebootSystem = async () => {
    try {
      await invoke("cmd_reboot_system");
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleToggleOverdrive = async (enabled: boolean) => {
    try {
      const nextVal = await invoke<boolean>("cmd_set_panel_overdrive", { enabled });
      setData((prev) =>
        prev ? { ...prev, gpu: { ...prev.gpu, panelOverdrive: nextVal } } : prev
      );
      notify(t("sys.updated"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleToggleCpuBoost = async (enabled: boolean) => {
    try {
      const nextVal = await invoke<boolean>("cmd_set_cpu_boost", { enabled });
      setData((prev) =>
        prev ? { ...prev, powerLimits: { ...prev.powerLimits, cpuBoost: nextVal } } : prev
      );
      notify(t("sys.updated"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleToggleBootSound = async (enabled: boolean) => {
    try {
      const nextVal = await invoke<boolean>("cmd_set_boot_sound", { enabled });
      setData((prev) =>
        prev ? { ...prev, powerLimits: { ...prev.powerLimits, bootSound: nextVal } } : prev
      );
      notify(t("sys.updated"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleSetBatteryLimit = async (limit: number) => {
    try {
      const applied = await invoke<number>("cmd_set_battery_limit", { limit });
      setData((prev) => (prev ? { ...prev, batteryLimit: applied } : prev));
      notify(t("battery.applied", { limit: applied }));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleSetKbdBrightness = async (level: number) => {
    try {
      const applied = await invoke<number>("cmd_set_keyboard_brightness", { level });
      setData((prev) =>
        prev ? { ...prev, keyboard: { ...prev.keyboard, brightness: applied } } : prev
      );
      notify(t("keyboard.applied"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleSetKbdRgb = async (
    mode: number,
    red: number,
    green: number,
    blue: number,
    speed: number
  ) => {
    try {
      const keyboard = await invoke<KeyboardState>("cmd_set_keyboard_rgb", {
        mode,
        red,
        green,
        blue,
        speed,
      });
      setData((prev) => (prev ? { ...prev, keyboard } : prev));
      notify(t("keyboard.applied"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleSetKbdState = async (
    boot: boolean,
    awake: boolean,
    sleep: boolean,
    shutdown: boolean
  ) => {
    try {
      const keyboard = await invoke<KeyboardState>("cmd_set_keyboard_state", {
        boot,
        awake,
        sleep,
        shutdown,
      });
      setData((prev) => (prev ? { ...prev, keyboard } : prev));
      notify(t("keyboard.applied"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleApplyFanCurves = async (
    profile: string,
    label: string | null,
    cpuPoints: FanPoint[] | null,
    gpuPoints: FanPoint[] | null
  ) => {
    try {
      const fanCurves = await invoke<FanCurveState>("cmd_apply_fan_curves", {
        profile,
        label,
        cpuPoints,
        gpuPoints,
      });
      const fresh = await invoke<SystemBootstrap>("get_system_bootstrap");
      setData({ ...fresh, fanCurves });
      notify(t("fans.applied", { name: label || t(`profile.${profile}`) }));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleResetFanCurves = async (profile: string) => {
    try {
      const fanCurves = await invoke<FanCurveState>("cmd_reset_fan_curves", { profile });
      const fresh = await invoke<SystemBootstrap>("get_system_bootstrap");
      setData({ ...fresh, fanCurves });
      notify(t("fans.resetDone"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleApplyPowerLimits = async (limits: {
    pl1Spl?: number;
    pl2Sppt?: number;
    pl3Fppt?: number;
    nvDynamicBoost?: number;
    nvTempTarget?: number;
  }) => {
    try {
      const powerLimits = await invoke<PowerLimitsState>("cmd_apply_power_limits", limits);
      setData((prev) => (prev ? { ...prev, powerLimits } : prev));
      notify(t("power.applied"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleResetPowerLimits = async () => {
    try {
      const powerLimits = await invoke<PowerLimitsState>("cmd_reset_power_limits");
      setData((prev) => (prev ? { ...prev, powerLimits } : prev));
      notify(t("power.resetDone"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleUpdateConfig = async (patch: {
    theme?: ThemeId;
    bgStyle?: BgStyleId;
    language?: LanguageId;
    closeToTray?: boolean;
    acBatAuto?: boolean;
    acProfile?: ProfileId;
    batProfile?: ProfileId;
  }) => {
    try {
      const config = await invoke<AppConfig>("cmd_update_config", patch);
      setData((prev) => (prev ? { ...prev, config } : prev));
      notify(t("settings.saved"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleInstallUdev = async () => {
    try {
      await invoke<PermissionStatus>("cmd_install_udev_rules");
      const fresh = await invoke<SystemBootstrap>("get_system_bootstrap");
      setData(fresh);
      notify(t("settings.udevInstalled"));
    } catch (err) {
      notify(String(err), "error");
    }
  };

  const handleCopyCommand = async (cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      notify(t("settings.copied"));
    } catch {
      notify(cmd);
    }
  };

  if (!data) {
    return (
      <div
        className="app-shell flex h-full items-center justify-center text-[13px]"
        data-bg="ambient"
        style={{ color: "var(--text-secondary)" }}
      >
        {t("app.loading")}
      </div>
    );
  }

  const biosShort = data.device.biosVersion.includes(".")
    ? data.device.biosVersion.split(".").pop()
    : data.device.biosVersion;

  const navItems: { id: NavPageId; Icon: React.ElementType; labelKey: string }[] = [
    { id: "dashboard", Icon: LayoutDashboard, labelKey: "nav.dashboard" },
    { id: "manual", Icon: Fan, labelKey: "nav.manual" },
    ...(data.keyboard.supported
      ? [{ id: "aura" as NavPageId, Icon: Keyboard, labelKey: "nav.aura" }]
      : []),
    { id: "settings", Icon: Settings, labelKey: "nav.settings" },
  ];

  return (
    <div className="app-shell flex h-full" data-bg={data.config.bgStyle}>
      {/* Slim 68px Left Icon Rail */}
      <aside
        className="flex w-[68px] shrink-0 flex-col items-center justify-between py-4"
        style={{
          backgroundColor: "var(--bg-rail)",
          borderRight: "1px solid var(--border-subtle)",
        }}
      >
        <div className="flex flex-col items-center gap-3">
          {/* Minimal Vane Brand Mark */}
          <div
            className="font-mono-num flex h-9 w-9 items-center justify-center rounded-xl text-[14px] font-bold"
            style={{
              backgroundColor: "var(--accent-soft)",
              color: "var(--accent)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            V
          </div>

          <nav className="mt-2 flex flex-col items-center gap-1.5">
            {navItems.map(({ id, Icon, labelKey }) => {
              const active = page === id;
              return (
                <button
                  key={id}
                  type="button"
                  title={t(labelKey)}
                  onClick={() => setPage(id)}
                  className="relative flex h-11 w-11 cursor-pointer items-center justify-center rounded-xl transition-colors"
                  style={{
                    backgroundColor: active ? "var(--accent-soft)" : "transparent",
                    color: active ? "var(--accent)" : "var(--text-secondary)",
                  }}
                >
                  {active && (
                    <span
                      className="absolute left-0 h-5 w-[3px] rounded-r-full"
                      style={{ backgroundColor: "var(--accent)" }}
                    />
                  )}
                  <Icon size={19} strokeWidth={1.85} />
                </button>
              );
            })}
          </nav>
        </div>

        <span className="font-mono-num text-[10px]" style={{ color: "var(--text-muted)" }}>
          1.1
        </span>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Hardware Identity & Live Power Bar */}
        <header
          className="flex shrink-0 items-center justify-between gap-3 px-5 py-3"
          style={{ borderBottom: "1px solid var(--border-subtle)" }}
        >
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="truncate text-[15px] font-semibold tracking-tight">
              {data.device.displayName}
            </span>
            <button
              type="button"
              onClick={() => setPage("settings")}
              title={t("nav.settings")}
              className="font-mono-num group flex shrink-0 cursor-pointer items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors hover:opacity-90"
              style={{
                backgroundColor: "var(--bg-elevated)",
                color: "var(--text-secondary)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <span>{data.device.boardName}</span>
              <ChevronRight
                size={12}
                className="transition-transform group-hover:translate-x-0.5"
                style={{ color: "var(--text-muted)" }}
              />
            </button>
            {biosShort && (
              <span
                className="font-mono-num shrink-0 rounded-md px-2 py-0.5 text-[10.5px]"
                style={{
                  backgroundColor: "var(--bg-well)",
                  color: "var(--text-muted)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                {t("app.bios")} {biosShort}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Live AC / BAT + Watt Pill */}
            <div
              className="font-mono-num flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11.5px] font-medium"
              style={{
                backgroundColor: "var(--bg-surface)",
                color: data.telemetry.onAc ? "var(--ok)" : "var(--text-secondary)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              {data.telemetry.onAc ? <PlugZap size={13} /> : <Battery size={13} />}
              <span>{data.telemetry.onAc ? t("app.ac") : t("app.bat")}</span>
              {data.telemetry.powerWatts !== null && (
                <span style={{ color: "var(--text-muted)" }}>
                  · {data.telemetry.powerWatts.toFixed(1)}W
                </span>
              )}
            </div>

            {/* Quick TR / EN Toggle */}
            <button
              type="button"
              onClick={() => handleUpdateConfig({ language: locale === "tr" ? "en" : "tr" })}
              className="font-mono-num cursor-pointer rounded-lg px-2.5 py-1 text-[11px] font-semibold transition-colors hover:opacity-85"
              style={{
                backgroundColor: "var(--bg-surface)",
                color: "var(--text-primary)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              {locale.toUpperCase()}
            </button>
          </div>
        </header>

        {/* Permission repair banner when any sysfs path lacks write access */}
        {!data.permissions.udevReady && page !== "settings" && (
          <div className="shrink-0 px-5 pt-3">
            <div
              className="flex items-center justify-between gap-3 rounded-xl px-3.5 py-2 text-[12px]"
              style={{
                backgroundColor: "var(--accent-soft)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <div className="flex min-w-0 items-center gap-2">
                <ShieldAlert size={15} style={{ color: "var(--accent)", flexShrink: 0 }} />
                <span className="truncate">
                  {t("banner.udevPrompt")}{" "}
                  {data.permissions.missingPaths[0] && (
                    <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                      ({data.permissions.missingPaths[0]})
                    </span>
                  )}
                </span>
              </div>
              <button
                type="button"
                onClick={handleInstallUdev}
                className="shrink-0 cursor-pointer rounded-lg px-3 py-1 text-[11.5px] font-semibold"
                style={{ backgroundColor: "var(--accent)", color: "var(--accent-fg)" }}
              >
                {t("banner.udevAction")}
              </button>
            </div>
          </div>
        )}

        {/* Active Page Content: full width, zero dead gaps on full-screen, clean scroll on compact windows */}
        <main className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-5">
          <div className="flex flex-1 min-h-full w-full flex-col">
            {page === "dashboard" && (
              <DashboardTab
                data={data}
                t={t}
                onSelectProfile={handleSelectProfile}
                onSelectGpuMode={handleSelectGpuMode}
                onToggleOverdrive={handleToggleOverdrive}
                onToggleCpuBoost={handleToggleCpuBoost}
                onToggleBootSound={handleToggleBootSound}
                onToggleAcBatAuto={(enabled) => handleUpdateConfig({ acBatAuto: enabled })}
                onSetBatteryLimit={handleSetBatteryLimit}
                onSetKbdBrightness={handleSetKbdBrightness}
                onSetKbdRgb={handleSetKbdRgb}
                onOpenManual={(focus) => {
                  setFanFocus(focus);
                  setPage("manual");
                }}
                onOpenAura={() => setPage("aura")}
                onRebootSystem={handleRebootSystem}
                onCancelPendingGpu={handleCancelPendingGpu}
              />
            )}

            {page === "manual" && (
              <FanCurvesTab
                data={data}
                t={t}
                focusTarget={fanFocus}
                onApplyFans={handleApplyFanCurves}
                onResetFans={handleResetFanCurves}
                onApplyPowerLimits={handleApplyPowerLimits}
                onResetPowerLimits={handleResetPowerLimits}
              />
            )}

            {page === "aura" && (
              <AuraTab
                data={data}
                t={t}
                onSetBrightness={handleSetKbdBrightness}
                onSetRgb={handleSetKbdRgb}
                onSetPowerState={handleSetKbdState}
              />
            )}

            {page === "settings" && (
              <SettingsTab
                data={data}
                t={t}
                lastHotkey={lastHotkey}
                onUpdateConfig={handleUpdateConfig}
                onToggleAutostart={handleToggleAutostart}
                onInstallUdev={handleInstallUdev}
                onCopyCommand={handleCopyCommand}
              />
            )}
          </div>
        </main>

        {/* Quiet Status Bar (surfaces exact sysfs/permission errors cleanly) */}
        <footer
          className="flex shrink-0 items-center justify-between gap-3 px-5 py-1.5 text-[11.5px]"
          style={{
            borderTop: "1px solid var(--border-subtle)",
            backgroundColor: "var(--bg-surface)",
            color:
              status.kind === "error"
                ? "var(--danger)"
                : status.kind === "ok"
                  ? "var(--ok)"
                  : "var(--text-muted)",
          }}
        >
          <div className="flex min-w-0 items-center gap-1.5">
            {status.kind === "ok" && <Check size={13} strokeWidth={2.3} />}
            {status.kind === "error" && <ShieldAlert size={13} strokeWidth={2.2} />}
            <span className="truncate">{status.text || t("app.ready")}</span>
          </div>
          {status.kind === "error" && status.text.toLowerCase().includes("permission") && (
            <button
              type="button"
              onClick={handleInstallUdev}
              className="shrink-0 cursor-pointer rounded-md px-2 py-0.5 text-[10.5px] font-semibold"
              style={{ backgroundColor: "var(--accent)", color: "var(--accent-fg)" }}
            >
              {t("banner.udevAction")}
            </button>
          )}
        </footer>
      </div>
    </div>
  );
};
