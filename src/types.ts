export interface DeviceInfo {
  productName: string;
  displayName: string;
  boardName: string;
  sysVendor: string;
  biosVersion: string;
  series: string;
}

export interface HardwareCapabilities {
  profileControl: boolean;
  fanCurveCpu: boolean;
  fanCurveGpu: boolean;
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
}

export type ThemeId = "auto" | "tuf" | "rog" | "cosmic" | "obsidian" | "daylight";
export type BgStyleId = "solid" | "ambient" | "translucent";
export type LanguageId = "auto" | "tr" | "en";
export type ProfileId = "quiet" | "balanced" | "performance" | "manual";
export type GpuModeId = "eco" | "hybrid" | "optimized" | "ultimate";

export interface AppConfig {
  theme: ThemeId;
  bgStyle: BgStyleId;
  language: LanguageId;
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
  cpuEnabled: boolean;
  gpuEnabled: boolean;
  cpuPoints: FanPoint[];
  gpuPoints: FanPoint[];
}

export interface TelemetrySnapshot {
  cpuTemp: number | null;
  gpuTemp: number | null;
  gpuSource: "dgpu" | "igpu" | "sleeping" | "disabled";
  cpuFanRpm: number;
  gpuFanRpm: number;
  batteryPercent: number | null;
  batteryStatus: string;
  batteryHealth: number | null;
  batteryVoltageV: number | null;
  onAc: boolean;
  powerWatts: number | null;
}

export interface SystemBootstrap {
  device: DeviceInfo;
  capabilities: HardwareCapabilities;
  permissions: PermissionStatus;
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
