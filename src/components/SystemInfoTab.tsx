import React, { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import {
  BatteryCharging,
  Copy,
  Cpu,
  Gpu,
  HardDrive,
  Laptop,
  Terminal,
} from "lucide-react";
import type { GpuState, SystemInfoSnapshot } from "../types";

interface SystemInfoTabProps {
  gpu: GpuState;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onNotify: (msg: string) => void;
}

function formatUptime(secs: number): string {
  const days = Math.floor(secs / 86400);
  const hours = Math.floor((secs % 86400) / 3600);
  const mins = Math.floor((secs % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h ${mins}m`;
  if (hours > 0) return `${hours}h ${mins}m`;
  return `${mins}m`;
}

const InfoRow: React.FC<{ label: string; value: string; mono?: boolean }> = ({
  label,
  value,
  mono = false,
}) => (
  <div
    className="flex items-center justify-between gap-3 py-1.5 text-[12px]"
    style={{ borderBottom: "1px solid var(--border-subtle)" }}
  >
    <span className="shrink-0" style={{ color: "var(--text-secondary)" }}>
      {label}
    </span>
    <span
      className={`truncate text-right font-medium ${mono ? "font-mono-num" : ""}`}
      style={{ color: "var(--text-primary)" }}
      title={value}
    >
      {value || "--"}
    </span>
  </div>
);

const UsageBar: React.FC<{ label: string; used: number; total: number; unit: string }> = ({
  label,
  used,
  total,
  unit,
}) => {
  const pct = total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0;
  return (
    <div className="flex flex-col gap-1.5 py-1">
      <div className="flex items-center justify-between text-[12px]">
        <span style={{ color: "var(--text-secondary)" }}>{label}</span>
        <span className="font-mono-num font-medium">
          {used.toFixed(1)} / {total.toFixed(1)} {unit} ({pct}%)
        </span>
      </div>
      <div
        className="h-2 w-full overflow-hidden rounded-full"
        style={{ backgroundColor: "var(--bg-well)" }}
      >
        <div
          className="h-full rounded-full transition-all"
          style={{
            width: `${pct}%`,
            backgroundColor: pct >= 90 ? "var(--danger)" : pct >= 75 ? "var(--warn)" : "var(--accent)",
          }}
        />
      </div>
    </div>
  );
};

export const SystemInfoTab: React.FC<SystemInfoTabProps> = ({ gpu, t, onNotify }) => {
  const [info, setInfo] = useState<SystemInfoSnapshot | null>(null);

  useEffect(() => {
    let alive = true;
    invoke<SystemInfoSnapshot>("cmd_get_system_info")
      .then((res) => {
        if (alive) setInfo(res);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const handleCopySpecs = async () => {
    if (!info) return;
    const lines = [
      `## ${info.productName} (${info.boardName})`,
      `- **BIOS:** ${info.biosVersion} (${info.biosDate})`,
      `- **CPU:** ${info.cpuFullName} (${info.cpuCores}C/${info.cpuThreads}T, max ${info.cpuMaxFreqMhz} MHz, ${info.cpuArch})`,
      `- **iGPU:** ${info.igpuName ?? "N/A"}${info.igpuDriver ? ` [${info.igpuDriver}]` : ""}`,
      `- **dGPU:** ${info.dgpuName ?? "N/A"}${info.dgpuDriver ? ` [${info.dgpuDriver}]` : ""}`,
      `- **GPU Mode:** ${gpu.currentMode}`,
      `- **RAM:** ${info.ramUsedGb.toFixed(1)} / ${info.ramTotalGb.toFixed(1)} GB`,
      `- **Root Disk (/):** ${info.rootDiskUsedGb.toFixed(1)} / ${info.rootDiskTotalGb.toFixed(1)} GB`,
      `- **Battery:** ${info.batFullWh ?? "?"} / ${info.batDesignWh ?? "?"} Wh (${info.batHealthPct ?? "?"}% health)`,
      `- **OS:** ${info.osName} | Kernel ${info.kernelVersion} | ${info.desktopEnv} (${info.sessionType})`,
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      onNotify(t("sysinfo.copied"));
    } catch {
      onNotify(lines[0]);
    }
  };

  if (!info) {
    return (
      <div className="flex flex-1 items-center justify-center text-[13px]" style={{ color: "var(--text-secondary)" }}>
        {t("app.loading")}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Header + Copy Specs Button */}
      <div className="flex items-center justify-between">
        <span className="text-[14px] font-semibold tracking-tight">{t("sysinfo.title")}</span>
        <button
          type="button"
          onClick={handleCopySpecs}
          className="flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition-opacity hover:opacity-90"
          style={{
            backgroundColor: "var(--accent)",
            color: "var(--accent-fg)",
          }}
        >
          <Copy size={13} />
          <span>{t("sysinfo.copySpecs")}</span>
        </button>
      </div>

      {/* 6 Structured Hardware Cards (2 columns x 3 rows) */}
      <div className="grid grid-cols-2 gap-4">
        {/* 1. Device & BIOS */}
        <div className="surface-card flex flex-col gap-2 p-4">
          <div className="mb-1 flex items-center gap-2 text-[13px] font-semibold">
            <Laptop size={15} style={{ color: "var(--accent)" }} />
            <span>{t("sysinfo.device")}</span>
          </div>
          <InfoRow label={t("sysinfo.model")} value={info.productName} />
          <InfoRow label={t("sysinfo.board")} value={info.boardName} mono />
          <InfoRow label={t("sysinfo.bios")} value={info.biosVersion} mono />
          <InfoRow label={t("sysinfo.biosDate")} value={info.biosDate} mono />
        </div>

        {/* 2. CPU */}
        <div className="surface-card flex flex-col gap-2 p-4">
          <div className="mb-1 flex items-center gap-2 text-[13px] font-semibold">
            <Cpu size={15} style={{ color: "var(--accent)" }} />
            <span>{t("sysinfo.cpu")}</span>
          </div>
          <InfoRow label={t("sysinfo.model")} value={info.cpuFullName} />
          <InfoRow
            label={t("sysinfo.cores")}
            value={`${info.cpuCores}C / ${info.cpuThreads}T`}
            mono
          />
          <InfoRow
            label={t("sysinfo.clock")}
            value={`${info.cpuFreqMhz} MHz / ${info.cpuMaxFreqMhz} MHz`}
            mono
          />
          <InfoRow label={t("sysinfo.arch")} value={info.cpuArch} mono />
        </div>

        {/* 3. Graphics & Display */}
        <div className="surface-card flex flex-col gap-2 p-4">
          <div className="mb-1 flex items-center gap-2 text-[13px] font-semibold">
            <Gpu size={15} style={{ color: "var(--accent)" }} />
            <span>{t("sysinfo.gpu")}</span>
          </div>
          <InfoRow
            label={t("sysinfo.igpu")}
            value={
              info.igpuName
                ? `${info.igpuName}${info.igpuDriver ? ` (${info.igpuDriver})` : ""}`
                : "--"
            }
          />
          <InfoRow
            label={t("sysinfo.dgpu")}
            value={
              info.dgpuName
                ? `${info.dgpuName}${info.dgpuDriver ? ` (${info.dgpuDriver})` : ""}`
                : "--"
            }
          />
          <InfoRow label={t("gpu.title")} value={t(`gpu.${gpu.currentMode}`)} />
          <InfoRow label={t("sysinfo.display")} value={info.displayResolution ?? "--"} mono />
        </div>

        {/* 4. Memory & Storage */}
        <div className="surface-card flex flex-col gap-2 p-4">
          <div className="mb-1 flex items-center gap-2 text-[13px] font-semibold">
            <HardDrive size={15} style={{ color: "var(--accent)" }} />
            <span>{t("sysinfo.memory")}</span>
          </div>
          <UsageBar label={t("sysinfo.ram")} used={info.ramUsedGb} total={info.ramTotalGb} unit="GB" />
          {info.swapTotalGb > 0 && (
            <UsageBar
              label={t("sysinfo.swap")}
              used={info.swapUsedGb}
              total={info.swapTotalGb}
              unit="GB"
            />
          )}
          <UsageBar
            label={t("sysinfo.rootDisk")}
            used={info.rootDiskUsedGb}
            total={info.rootDiskTotalGb}
            unit="GB"
          />
        </div>

        {/* 5. Battery & Power */}
        <div className="surface-card flex flex-col gap-2 p-4">
          <div className="mb-1 flex items-center gap-2 text-[13px] font-semibold">
            <BatteryCharging size={15} style={{ color: "var(--ok)" }} />
            <span>{t("sysinfo.battery")}</span>
          </div>
          <InfoRow label={t("sysinfo.batModel")} value={info.batModel ?? "--"} mono />
          <InfoRow
            label={t("sysinfo.batCapacity")}
            value={
              info.batFullWh !== null && info.batDesignWh !== null
                ? `${info.batFullWh.toFixed(1)} Wh / ${info.batDesignWh.toFixed(1)} Wh`
                : "--"
            }
            mono
          />
          <InfoRow
            label={t("sysinfo.batHealth")}
            value={info.batHealthPct !== null ? `${info.batHealthPct.toFixed(1)}%` : "--"}
            mono
          />
          <InfoRow
            label={t("sysinfo.batVoltage")}
            value={`${info.batVoltageV !== null ? `${info.batVoltageV.toFixed(2)}V` : "--"} · ${info.batStatus}${
              info.batCycles !== null && info.batCycles > 0 ? ` · ${info.batCycles} cyc` : ""
            }`}
            mono
          />
        </div>

        {/* 6. Operating System */}
        <div className="surface-card flex flex-col gap-2 p-4">
          <div className="mb-1 flex items-center gap-2 text-[13px] font-semibold">
            <Terminal size={15} style={{ color: "var(--accent)" }} />
            <span>{t("sysinfo.os")}</span>
          </div>
          <InfoRow label={t("sysinfo.distro")} value={info.osName} />
          <InfoRow label={t("sysinfo.kernel")} value={info.kernelVersion} mono />
          <InfoRow
            label={t("sysinfo.desktop")}
            value={`${info.desktopEnv} (${info.sessionType})`}
          />
          <InfoRow label={t("sysinfo.uptime")} value={formatUptime(info.uptimeSecs)} mono />
        </div>
      </div>
    </div>
  );
};
