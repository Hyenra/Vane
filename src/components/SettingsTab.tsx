import React from "react";
import { CheckCircle2, Copy, Globe, Keyboard, Palette, ShieldAlert, Terminal } from "lucide-react";
import type {
  BgStyleId,
  HotkeyEventPayload,
  LanguageId,
  OsdModeId,
  ProfileId,
  SystemBootstrap,
  ThemeId,
} from "../types";

interface SettingsTabProps {
  data: SystemBootstrap;
  t: (key: string, vars?: Record<string, string | number>) => string;
  lastHotkey: HotkeyEventPayload | null;
  onUpdateConfig: (patch: {
    theme?: ThemeId;
    bgStyle?: BgStyleId;
    language?: LanguageId;
    osdMode?: OsdModeId;
    osdKbdBrightness?: boolean;
    closeToTray?: boolean;
    acProfile?: ProfileId;
    batProfile?: ProfileId;
  }) => void;
  onTestOsd: () => void;
  onToggleAutostart: (enabled: boolean) => void;
  onReconnectDaemon: () => void;
  onCopyCommand: (cmd: string) => void;
}

const THEME_OPTIONS: { id: ThemeId; key: string; swatch: string }[] = [
  { id: "tuf", key: "settings.themeTuf", swatch: "#e58e26" },
  { id: "rog", key: "settings.themeRog", swatch: "#e11d48" },
  { id: "cosmic", key: "settings.themeCosmic", swatch: "#14b8a6" },
  { id: "obsidian", key: "settings.themeObsidian", swatch: "#38bdf8" },
  { id: "daylight", key: "settings.themeDaylight", swatch: "#e2e8f0" },
  { id: "auto", key: "settings.themeAuto", swatch: "linear-gradient(135deg,#100f0e 50%,#f2f3f5 50%)" },
];

export const SettingsTab: React.FC<SettingsTabProps> = ({
  data,
  t,
  lastHotkey,
  onUpdateConfig,
  onTestOsd,
  onToggleAutostart,
  onReconnectDaemon,
  onCopyCommand,
}) => {
  const { config, daemonOnline, hotkeyListener, shortcuts, autostartEnabled } = data;

  return (
    <div className="grid grid-cols-2 items-start gap-4">
      {/* Left Column: Appearance, Language, OSD, Automation */}
      <div className="flex flex-col gap-4">
        <div className="surface-card flex flex-col gap-4 p-4">
          <div className="flex items-center gap-2 text-[13px] font-semibold">
            <Palette size={15} strokeWidth={1.75} style={{ color: "var(--accent)" }} />
            <span>{t("settings.appearance")}</span>
          </div>

          {/* 5 + 1 Themes */}
          <div>
            <div className="mb-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
              {t("settings.theme")}
            </div>
            <div className="grid grid-cols-3 gap-2">
              {THEME_OPTIONS.map((opt) => {
                const active = config.theme === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => onUpdateConfig({ theme: opt.id })}
                    className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-[11.5px] font-medium transition-colors"
                    style={{
                      backgroundColor: active ? "var(--accent-soft)" : "var(--bg-well)",
                      color: active ? "var(--text-primary)" : "var(--text-secondary)",
                      border: `1px solid ${active ? "var(--accent)" : "var(--border-subtle)"}`,
                    }}
                  >
                    <span
                      className="h-3.5 w-3.5 shrink-0 rounded-full"
                      style={{
                        background: opt.swatch,
                        border: "1px solid var(--border-strong)",
                      }}
                    />
                    <span className="truncate">{t(opt.key)}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Background Style */}
          <div>
            <div className="mb-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
              {t("settings.bgStyle")}
            </div>
            <div className="seg-well grid grid-cols-3 gap-1">
              {(
                [
                  ["solid", "settings.bgSolid"],
                  ["ambient", "settings.bgAmbient"],
                  ["translucent", "settings.bgTranslucent"],
                ] as const
              ).map(([id, key]) => (
                <button
                  key={id}
                  type="button"
                  data-active={config.bgStyle === id}
                  onClick={() => onUpdateConfig({ bgStyle: id })}
                  className="seg-btn cursor-pointer py-1.5 text-[11.5px]"
                >
                  {t(key)}
                </button>
              ))}
            </div>
          </div>

          {/* Language */}
          <div>
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
              <Globe size={12} />
              <span>{t("settings.language")}</span>
            </div>
            <div className="seg-well grid grid-cols-3 gap-1">
              {(
                [
                  ["auto", "settings.langAuto"],
                  ["tr", "settings.langTr"],
                  ["en", "settings.langEn"],
                ] as const
              ).map(([id, key]) => (
                <button
                  key={id}
                  type="button"
                  data-active={config.language === id}
                  onClick={() => onUpdateConfig({ language: id })}
                  className="seg-btn cursor-pointer py-1.5 text-[11.5px]"
                >
                  {t(key)}
                </button>
              ))}
            </div>
          </div>

          {/* Hotkey OSD Mode + Test */}
          <div>
            <div className="mb-1.5 flex items-center justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
              <span>{t("settings.osdMode")}</span>
              <button
                type="button"
                onClick={onTestOsd}
                className="cursor-pointer rounded-md px-2 py-0.5 text-[10.5px] font-semibold"
                style={{
                  backgroundColor: "var(--bg-well)",
                  color: "var(--accent)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                {t("settings.osdTest")}
              </button>
            </div>
            <div className="seg-well grid grid-cols-3 gap-1">
              {(
                [
                  ["vane_osd", "settings.osdVane"],
                  ["native", "settings.osdNative"],
                  ["off", "settings.osdOff"],
                ] as const
              ).map(([id, key]) => (
                <button
                  key={id}
                  type="button"
                  data-active={config.osdMode === id}
                  onClick={() => onUpdateConfig({ osdMode: id })}
                  className="seg-btn cursor-pointer py-1.5 text-[11.5px]"
                >
                  {t(key)}
                </button>
              ))}
            </div>

            {config.osdMode !== "off" && (
              <div className="mt-2.5 flex items-center justify-between gap-2">
                <span className="text-[11.5px]" style={{ color: "var(--text-secondary)" }}>
                  {t("settings.osdKbdBrightness")}
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={config.osdKbdBrightness}
                  onClick={() => onUpdateConfig({ osdKbdBrightness: !config.osdKbdBrightness })}
                  className="relative h-5 w-9 shrink-0 cursor-pointer rounded-full transition-colors"
                  style={{
                    backgroundColor: config.osdKbdBrightness ? "var(--accent)" : "var(--bg-well)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <span
                    className="block h-3.5 w-3.5 rounded-full transition-transform"
                    style={{
                      backgroundColor: config.osdKbdBrightness
                        ? "var(--accent-fg)"
                        : "var(--text-secondary)",
                      transform: config.osdKbdBrightness ? "translateX(17px)" : "translateX(2px)",
                    }}
                  />
                </button>
              </div>
            )}
          </div>

          {/* AC / BAT Auto Profile Preferences */}
          <div className="grid grid-cols-2 gap-2.5 pt-1" style={{ borderTop: "1px solid var(--border-subtle)" }}>
            <div>
              <div className="mb-1 text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                {t("settings.acProfile")}
              </div>
              <div className="seg-well grid grid-cols-3 gap-0.5">
                {(["quiet", "balanced", "performance"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    data-active={config.acProfile === p}
                    onClick={() => onUpdateConfig({ acProfile: p })}
                    className="seg-btn cursor-pointer py-1 text-[10.5px]"
                  >
                    {t(`profile.${p}`)}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <div className="mb-1 text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                {t("settings.batProfile")}
              </div>
              <div className="seg-well grid grid-cols-3 gap-0.5">
                {(["quiet", "balanced", "performance"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    data-active={config.batProfile === p}
                    onClick={() => onUpdateConfig({ batProfile: p })}
                    className="seg-btn cursor-pointer py-1 text-[10.5px]"
                  >
                    {t(`profile.${p}`)}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Close to tray & Start on Login */}
          <div
            className="flex flex-col gap-2.5 pt-2"
            style={{ borderTop: "1px solid var(--border-subtle)" }}
          >
            <div className="flex items-center justify-between">
              <span className="text-[12px]" style={{ color: "var(--text-secondary)" }}>
                {t("settings.closeToTray")}
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={config.closeToTray}
                onClick={() => onUpdateConfig({ closeToTray: !config.closeToTray })}
                className="relative h-5 w-9 cursor-pointer rounded-full transition-colors"
                style={{
                  backgroundColor: config.closeToTray ? "var(--accent)" : "var(--bg-well)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <span
                  className="block h-3.5 w-3.5 rounded-full transition-transform"
                  style={{
                    backgroundColor: config.closeToTray ? "var(--accent-fg)" : "var(--text-secondary)",
                    transform: config.closeToTray ? "translateX(17px)" : "translateX(2px)",
                  }}
                />
              </button>
            </div>

            <div className="flex items-center justify-between">
              <span className="text-[12px]" style={{ color: "var(--text-secondary)" }}>
                {t("settings.autostart")}
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={autostartEnabled}
                onClick={() => onToggleAutostart(!autostartEnabled)}
                className="relative h-5 w-9 cursor-pointer rounded-full transition-colors"
                style={{
                  backgroundColor: autostartEnabled ? "var(--accent)" : "var(--bg-well)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <span
                  className="block h-3.5 w-3.5 rounded-full transition-transform"
                  style={{
                    backgroundColor: autostartEnabled ? "var(--accent-fg)" : "var(--text-secondary)",
                    transform: autostartEnabled ? "translateX(17px)" : "translateX(2px)",
                  }}
                />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Right Column: vaned Daemon Status + Model Shortcuts & Wayland CLI */}
      <div className="flex flex-col gap-4">
        {/* vaned Root Daemon Status Card */}
        <div className="surface-card flex flex-col gap-2.5 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-semibold">
              {daemonOnline ? (
                <CheckCircle2 size={15} style={{ color: "var(--ok)" }} />
              ) : (
                <ShieldAlert size={15} style={{ color: "var(--danger)" }} />
              )}
              <span>{t("daemon.title")}</span>
            </div>
            <button
              type="button"
              onClick={onReconnectDaemon}
              className="cursor-pointer rounded-lg px-2.5 py-1 text-[11.5px] font-semibold"
              style={{
                backgroundColor: daemonOnline ? "var(--bg-well)" : "var(--accent)",
                color: daemonOnline ? "var(--text-secondary)" : "var(--accent-fg)",
                border: daemonOnline ? "1px solid var(--border-subtle)" : "none",
              }}
            >
              {t("daemon.retry")}
            </button>
          </div>

          <p className="text-[11.5px]" style={{ color: "var(--text-secondary)" }}>
            {daemonOnline ? t("daemon.online") : t("daemon.offline")}
          </p>
        </div>

        {/* Model Shortcuts & COSMIC CLI */}
        <div className="surface-card flex flex-col gap-3 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-semibold">
              <Keyboard size={15} strokeWidth={1.75} style={{ color: "var(--accent)" }} />
              <span>{t("settings.shortcutsTitle")}</span>
            </div>
            <span className="font-mono-num text-[11px]" style={{ color: "var(--accent)" }}>
              {shortcuts.profileName}
            </span>
          </div>

          {/* Hardware Hotkey evdev Multi-Device Listener Status + Live Key Tester */}
          <div
            className="flex flex-col gap-1.5 rounded-lg p-2.5 text-[11px]"
            style={{
              backgroundColor: "var(--bg-well)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 min-w-0">
                <span
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{
                    backgroundColor: hotkeyListener.active
                      ? "var(--ok)"
                      : hotkeyListener.permissionNeeded
                        ? "var(--warn)"
                        : "var(--text-muted)",
                  }}
                />
                <span
                  className="truncate font-medium"
                  style={{
                    color: hotkeyListener.active
                      ? "var(--ok)"
                      : hotkeyListener.permissionNeeded
                        ? "var(--warn)"
                        : "var(--text-secondary)",
                  }}
                >
                  {hotkeyListener.active
                    ? t("settings.hotkeyActive")
                    : hotkeyListener.permissionNeeded
                      ? t("settings.hotkeyPermNeeded")
                      : t("settings.hotkeyUnavailable")}
                </span>
              </div>
              <span className="font-mono-num text-[10px]" style={{ color: "var(--text-muted)" }}>
                {hotkeyListener.devices.length} dev
              </span>
            </div>

            {hotkeyListener.devices.length > 0 && (
              <div className="flex flex-col gap-1 pt-1" style={{ borderTop: "1px solid var(--border-subtle)" }}>
                {hotkeyListener.devices.map((d) => (
                  <div key={d.path} className="flex items-center justify-between gap-2 text-[10.5px]">
                    <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                      {d.name}
                    </span>
                    <span
                      className="font-mono-num shrink-0"
                      style={{
                        color: d.active ? "var(--ok)" : d.permissionNeeded ? "var(--warn)" : "var(--text-muted)",
                      }}
                    >
                      {d.path}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {/* Live Last Detected Key Indicator */}
            <div
              className="flex items-center justify-between gap-2 pt-1.5"
              style={{ borderTop: "1px solid var(--border-subtle)" }}
            >
              <span style={{ color: "var(--text-muted)" }}>{t("settings.lastDetectedKey")}:</span>
              <span
                className="font-mono-num truncate font-semibold"
                style={{ color: lastHotkey ? "var(--accent)" : "var(--text-muted)" }}
              >
                {lastHotkey
                  ? `${lastHotkey.keyName} [${lastHotkey.keyCode}]`
                  : t("settings.pressKeyHint")}
              </span>
            </div>
          </div>

          <div className="flex flex-col divide-y" style={{ borderColor: "var(--border-subtle)" }}>
            {shortcuts.shortcuts.map((sc, idx) => (
              <div
                key={idx}
                className="flex items-center justify-between py-1.5 text-[11.5px]"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <span style={{ color: "var(--text-secondary)" }}>{t(sc.actionKey)}</span>
                <span
                  className="font-mono-num rounded-md px-2 py-0.5 text-[10.5px]"
                  style={{
                    backgroundColor: "var(--bg-well)",
                    color: "var(--text-primary)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  {sc.keys}
                </span>
              </div>
            ))}
          </div>

          <div className="pt-2" style={{ borderTop: "1px solid var(--border-subtle)" }}>
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
              <Terminal size={12} />
              <span>{t("settings.cosmicTitle")}</span>
            </div>
            <div className="flex flex-col gap-1.5">
              {[
                { label: t("settings.copyToggle"), cmd: shortcuts.cliToggleCmd },
                { label: t("settings.copyCycle"), cmd: shortcuts.cliCycleProfileCmd },
              ].map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5"
                  style={{
                    backgroundColor: "var(--bg-well)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <div className="min-w-0">
                    <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                      {item.label}
                    </div>
                    <div className="font-mono-num truncate text-[11px]" style={{ color: "var(--text-primary)" }}>
                      {item.cmd}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onCopyCommand(item.cmd)}
                    className="shrink-0 cursor-pointer rounded-md p-1.5 transition-colors hover:opacity-80"
                    style={{ backgroundColor: "var(--bg-elevated)", color: "var(--text-primary)" }}
                    title={item.label}
                  >
                    <Copy size={13} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
