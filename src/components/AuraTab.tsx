import React, { useEffect, useRef, useState } from "react";
import { Palette, Pipette, Power, Rainbow, Sparkles, Sun, Waves, Zap } from "lucide-react";
import type { SystemBootstrap } from "../types";

interface AuraTabProps {
  data: SystemBootstrap;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onSetBrightness: (level: number) => void;
  onSetRgb: (mode: number, r: number, g: number, b: number, speed: number) => void;
  onSetPowerState: (boot: boolean, awake: boolean, sleep: boolean, shutdown: boolean) => void;
}

const PALETTE: [number, number, number][] = [
  [229, 142, 38],
  [225, 29, 72],
  [239, 68, 68],
  [20, 184, 166],
  [56, 189, 248],
  [59, 130, 246],
  [168, 85, 247],
  [34, 197, 94],
  [244, 244, 245],
];

function rgbToHex(r: number, g: number, b: number): string {
  return (
    "#" +
    [r, g, b]
      .map((v) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, "0"))
      .join("")
  );
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return [229, 142, 38];
  return [
    parseInt(clean.slice(0, 2), 16) || 0,
    parseInt(clean.slice(2, 4), 16) || 0,
    parseInt(clean.slice(4, 6), 16) || 0,
  ];
}

export const AuraTab: React.FC<AuraTabProps> = ({
  data,
  t,
  onSetBrightness,
  onSetRgb,
  onSetPowerState,
}) => {
  const { keyboard } = data;
  const currentHex = rgbToHex(keyboard.red, keyboard.green, keyboard.blue).toUpperCase();
  const [hexInput, setHexInput] = useState(currentHex);
  const colorInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setHexInput(currentHex);
  }, [currentHex]);

  const effectCards = [
    { idx: 0, Icon: Sparkles, titleKey: "keyboard.modeStatic", descKey: "keyboard.modeStaticDesc" },
    { idx: 1, Icon: Waves, titleKey: "keyboard.modeBreathing", descKey: "keyboard.modeBreathingDesc" },
    { idx: 2, Icon: Rainbow, titleKey: "keyboard.modeCycle", descKey: "keyboard.modeCycleDesc" },
    { idx: 3, Icon: Zap, titleKey: "keyboard.modeStrobe", descKey: "keyboard.modeStrobeDesc" },
  ];

  return (
    <div className="flex min-h-full flex-col gap-4">
      {/* 1. Armoury Crate Effect Cards */}
      {keyboard.rgbSupported && (
        <div>
          <div className="mb-2 text-[12.5px] font-semibold">{t("keyboard.mode")}</div>
          <div className="grid grid-cols-4 gap-3">
            {effectCards.map(({ idx, Icon, titleKey, descKey }) => {
              const active = keyboard.mode === idx;
              return (
                <button
                  key={idx}
                  type="button"
                  data-active={active}
                  onClick={() => onSetRgb(idx, keyboard.red, keyboard.green, keyboard.blue, keyboard.speed)}
                  className="mode-card flex cursor-pointer flex-col items-start gap-2.5 p-4 text-left"
                >
                  <div
                    className="flex h-9 w-9 items-center justify-center rounded-lg"
                    style={{
                      backgroundColor: active ? "var(--accent)" : "var(--bg-well)",
                      color: active ? "var(--accent-fg)" : "var(--text-secondary)",
                    }}
                  >
                    <Icon size={17} strokeWidth={1.85} />
                  </div>
                  <div>
                    <div className="text-[13.5px] font-semibold">{t(titleKey)}</div>
                    <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {t(descKey)}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* 2. Brightness, Speed & Color Palette (adapts to single-color vs RGB keyboards) */}
      <div className={`grid items-start gap-3.5 ${keyboard.rgbSupported ? "grid-cols-2" : "grid-cols-1"}`}>
        <div className="surface-card flex flex-col gap-4 p-4">
          {/* Brightness */}
          <div>
            <div className="mb-2 flex items-center justify-between text-[12.5px] font-semibold">
              <div className="flex items-center gap-1.5">
                <Sun size={14} style={{ color: "var(--accent)" }} />
                <span>{t("keyboard.brightness")}</span>
              </div>
              <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                {keyboard.brightness}/{keyboard.maxBrightness}
              </span>
            </div>
            <div className="seg-well grid grid-cols-4 gap-1">
              {(["off", "low", "med", "high"] as const).map((k, lvl) => (
                <button
                  key={k}
                  type="button"
                  data-active={keyboard.brightness === lvl}
                  onClick={() => onSetBrightness(lvl)}
                  className="seg-btn cursor-pointer py-2 text-[12px]"
                >
                  {t(`keyboard.${k}`)}
                </button>
              ))}
            </div>
          </div>

          {/* Speed */}
          {keyboard.rgbSupported && (
            <div>
              <div className="mb-2 text-[12.5px] font-semibold">{t("keyboard.speed")}</div>
              <div className="seg-well grid grid-cols-3 gap-1">
                {(["speedSlow", "speedMed", "speedFast"] as const).map((sk, sIdx) => (
                  <button
                    key={sk}
                    type="button"
                    data-active={keyboard.speed === sIdx}
                    onClick={() =>
                      onSetRgb(keyboard.mode, keyboard.red, keyboard.green, keyboard.blue, sIdx)
                    }
                    className="seg-btn cursor-pointer py-2 text-[12px]"
                  >
                    {t(`keyboard.${sk}`)}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Color Palette & Sleek HEX Row */}
        {keyboard.rgbSupported && (
          <div className="surface-card flex flex-col gap-4 p-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-[12.5px] font-semibold">
                <Palette size={14} style={{ color: "var(--accent)" }} />
                <span>{t("keyboard.color")}</span>
              </div>
              <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                RGB({keyboard.red}, {keyboard.green}, {keyboard.blue})
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {PALETTE.map(([r, g, b], idx) => {
                const active = keyboard.red === r && keyboard.green === g && keyboard.blue === b;
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => onSetRgb(keyboard.mode, r, g, b, keyboard.speed)}
                    className="h-7 w-7 cursor-pointer rounded-full transition-transform hover:scale-110"
                    style={{
                      backgroundColor: `rgb(${r}, ${g}, ${b})`,
                      outline: active
                        ? "2.5px solid var(--text-primary)"
                        : "1px solid var(--border-strong)",
                      outlineOffset: active ? "2px" : "0px",
                    }}
                  />
                );
              })}

              <button
                type="button"
                onClick={() => colorInputRef.current?.click()}
                className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-full transition-transform hover:scale-110"
                style={{
                  backgroundColor: "var(--bg-well)",
                  color: "var(--text-secondary)",
                  border: "1px dashed var(--border-strong)",
                }}
                title={t("keyboard.color")}
              >
                <Pipette size={13} strokeWidth={1.9} />
              </button>

              <input
                ref={colorInputRef}
                type="color"
                value={currentHex.toLowerCase()}
                onChange={(e) => {
                  const [r, g, b] = hexToRgb(e.target.value);
                  onSetRgb(keyboard.mode, r, g, b, keyboard.speed);
                }}
                className="sr-only"
                tabIndex={-1}
                aria-hidden="true"
              />
            </div>

            {/* Compact HEX Input + Clickable Live Color Preview Pill */}
            <div
              className="flex items-center gap-2.5 rounded-xl px-3 py-2"
              style={{
                backgroundColor: "var(--bg-well)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <button
                type="button"
                onClick={() => colorInputRef.current?.click()}
                title={t("keyboard.color")}
                className="h-5 w-8 shrink-0 cursor-pointer rounded-md transition-transform hover:scale-105"
                style={{
                  backgroundColor: `rgb(${keyboard.red}, ${keyboard.green}, ${keyboard.blue})`,
                  border: "1px solid var(--border-strong)",
                  opacity: keyboard.brightness === 0 ? 0.25 : 1,
                }}
              />
              <input
                type="text"
                value={hexInput}
                maxLength={7}
                onChange={(e) => setHexInput(e.target.value.toUpperCase())}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && /^#?[0-9A-F]{6}$/i.test(hexInput.trim())) {
                    const [r, g, b] = hexToRgb(hexInput.trim());
                    onSetRgb(keyboard.mode, r, g, b, keyboard.speed);
                  }
                }}
                onBlur={() => {
                  if (/^#?[0-9A-F]{6}$/i.test(hexInput.trim())) {
                    const [r, g, b] = hexToRgb(hexInput.trim());
                    if (r !== keyboard.red || g !== keyboard.green || b !== keyboard.blue) {
                      onSetRgb(keyboard.mode, r, g, b, keyboard.speed);
                    }
                  } else {
                    setHexInput(currentHex);
                  }
                }}
                className="font-mono-num w-full bg-transparent text-[12.5px] font-semibold outline-none"
                style={{ color: "var(--text-primary)" }}
              />
            </div>
          </div>
        )}
      </div>

      {/* 3. Power State Lighting (kbd_rgb_state) */}
      {keyboard.rgbStateSupported && (
        <div className="surface-card flex flex-col gap-3 p-4">
          <div className="flex items-center gap-2 text-[13px] font-semibold">
            <Power size={14} style={{ color: "var(--accent)" }} />
            <span>{t("keyboard.powerStates")}</span>
          </div>
          <div className="grid grid-cols-4 gap-3">
            {(
              [
                ["stateBoot", keyboard.stateBoot],
                ["stateAwake", keyboard.stateAwake],
                ["stateSleep", keyboard.stateSleep],
                ["stateShutdown", keyboard.stateShutdown],
              ] as const
            ).map(([key, val], idx) => (
              <button
                key={key}
                type="button"
                onClick={() => {
                  const next = [
                    keyboard.stateBoot,
                    keyboard.stateAwake,
                    keyboard.stateSleep,
                    keyboard.stateShutdown,
                  ];
                  next[idx] = !next[idx];
                  onSetPowerState(next[0], next[1], next[2], next[3]);
                }}
                className="flex cursor-pointer items-center justify-between rounded-xl px-3.5 py-2.5 text-[12px] font-medium transition-colors"
                style={{
                  backgroundColor: val ? "var(--accent-soft)" : "var(--bg-well)",
                  color: val ? "var(--text-primary)" : "var(--text-secondary)",
                  border: `1px solid ${val ? "var(--accent)" : "var(--border-subtle)"}`,
                }}
              >
                <span>{t(`keyboard.${key}`)}</span>
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: val ? "var(--accent)" : "var(--text-muted)" }}
                />
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
