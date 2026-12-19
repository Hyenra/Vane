export interface DeviceInfo {
  productName: string;
  displayName: string;
  boardName: string;
  sysVendor: string;
  biosVersion: string;
  biosDate: string;
  series: string;
  cpuShortName: string;
  igpuShortName: string | null;
  dgpuShortName: string | null;
}

export interface SystemInfoSnapshot {
  productName: string;
  boardName: string;
  biosVersion: string;
  biosDate: string;
  cpuFullName: string;
  cpuShortName: string;
  cpuCores: number;
  cpuThreads: number;
  cpuFreqMhz: number;
  cpuMaxFreqMhz: number;
  cpuArch: string;
  igpuName: string | null;
  dgpuName: string | null;
  igpuDriver: string | null;
  dgpuDriver: string | null;
  displayResolution: string | null;
  ramTotalGb: number;
  ramUsedGb: number;
  swapTotalGb: number;
  swapUsedGb: number;
  rootDiskTotalGb: number;
  rootDiskUsedGb: number;
  batModel: string | null;
  batDesignWh: number | null;
  batFullWh: number | null;
  batHealthPct: number | null;
  batCycles: number | null;
  batVoltageV: number | null;
  batStatus: string;
  osName: string;
  kernelVersion: string;
  desktopEnv: string;
  sessionType: string;
  uptimeSecs: number;
}

export interface HardwareCapabilities {
  profileControl: boolean;
  fanCurveCpu: boolean;
  fanCurveGpu: boolean;
  fanCurveMid?: boolean;
  batteryLimit: boolean;
  kbdBacklight: boolean;
  kbdRgb: boolean;
  kbdRgbState: boolean;
  gpuMux: boolean;
  dgpuDisable: boolean;
  panelOverdrive: boolean;
  cpuPpt: boolean;
  nvDynamicBoost: boolean;
  nvTempTarget: boolean;
  cpuBoost: boolean;
  bootSound: boolean;
}

export interface PermissionStatus {
  udevReady: boolean;
  writableCount: number;
  totalChecked: number;
  missingPaths: string[];
}

export interface HotkeyDeviceInfo {
  name: string;
  path: string;
  active: boolean;
  permissionNeeded: boolean;
}

export interface HotkeyListenerStatus {
  active: boolean;
  permissionNeeded: boolean;
  devices: HotkeyDeviceInfo[];
}

export interface HotkeyEventPayload {
  deviceName: string;
  keyName: string;
  keyCode: number;
}

export interface ShortcutEntry {
  actionKey: string;
  keys: string;
  keycode: string;
}

export interface ShortcutProfile {
  series: string;
  profileName: string;
  shortcuts: ShortcutEntry[];
  cliToggleCmd: string;
  cliCycleProfileCmd: string;
}

export interface FanPoint {
  temp: number;
  pct: number;
}

export interface ProfileFanCurveRecord {
  enabled: boolean;
  label?: string | null;
  cpu: FanPoint[];
  gpu: FanPoint[];
  mid?: FanPoint[];
}

export type ThemeId = "auto" | "tuf" | "rog" | "cosmic" | "obsidian" | "daylight";
export type BgStyleId = "solid" | "ambient" | "translucent";
export type LanguageId = "auto" | "tr" | "en";
export type OsdModeId = "vane_osd" | "native" | "off";
export type ProfileId = "quiet" | "balanced" | "performance" | "manual";
export type GpuModeId = "eco" | "hybrid" | "optimized" | "ultimate";

export interface AppConfig {
  theme: ThemeId;
  bgStyle: BgStyleId;
  language: LanguageId;
  osdMode: OsdModeId;
  osdKbdBrightness: boolean;
  closeToTray: boolean;
  manualMode: boolean;
  acBatAuto: boolean;
  acProfile: ProfileId;
  batProfile: ProfileId;
  acKbdBrightness: number;
  batKbdBrightness: number;
  gpuOptimized: boolean;
  kbdMode: number;
  kbdSpeed: number;
  kbdRgb: [number, number, number];
  kbdState: [boolean, boolean, boolean, boolean];
  savedFanCurves: Record<string, ProfileFanCurveRecord>;
}

export interface KeyboardState {
  supported: boolean;
  rgbSupported: boolean;
  rgbStateSupported: boolean;
  brightness: number;
  maxBrightness: number;
  mode: number;
  speed: number;
  red: number;
  green: number;
  blue: number;
  stateBoot: boolean;
  stateAwake: boolean;
  stateSleep: boolean;
  stateShutdown: boolean;
}

export interface GpuState {
  supported: boolean;
  muxSupported: boolean;
  dgpuDisableSupported: boolean;
  currentMode: GpuModeId;
  pendingMode: GpuModeId | null;
  pendingReboot: boolean;
  panelOverdriveSupported: boolean;
  panelOverdrive: boolean;
}

export interface NumericAttr {
  current: number;
  min: number;
  max: number;
  defaultVal: number;
}

export interface PowerLimitsState {
  pl1Spl: NumericAttr | null;
  pl2Sppt: NumericAttr | null;
  pl3Fppt: NumericAttr | null;
  nvDynamicBoost: NumericAttr | null;
  nvTempTarget: NumericAttr | null;
  cpuBoostSupported: boolean;
  cpuBoost: boolean;
  bootSoundSupported: boolean;
  bootSound: boolean;
}

export interface FanCurveState {
  supportedCpu: boolean;
  supportedGpu: boolean;
  supportedMid?: boolean;
  cpuEnabled: boolean;
  gpuEnabled: boolean;
  midEnabled?: boolean;
  cpuPoints: FanPoint[];
  gpuPoints: FanPoint[];
  midPoints?: FanPoint[];
}

export interface TelemetrySnapshot {
  cpuTemp: number | null;
  gpuTemp: number | null;
  gpuSource: "dgpu" | "igpu" | "sleeping" | "disabled";
  cpuFanRpm: number;
  gpuFanRpm: number;
  midFanRpm?: number | null;
  batteryPercent: number | null;
  batteryStatus: string;
  batteryHealth: number | null;
  batteryVoltageV: number | null;
  onAc: boolean;
  powerWatts: number | null;
}

export interface SystemBootstrap {
  daemonOnline: boolean;
  device: DeviceInfo;
  capabilities: HardwareCapabilities;
  hotkeyListener: HotkeyListenerStatus;
  shortcuts: ShortcutProfile;
  config: AppConfig;
  autostartEnabled: boolean;
  systemLocale: "tr" | "en";
  profile: ProfileId;
  batteryLimit: number | null;
  keyboard: KeyboardState;
  gpu: GpuState;
  fanCurves: FanCurveState;
  powerLimits: PowerLimitsState;
  telemetry: TelemetrySnapshot;
}
