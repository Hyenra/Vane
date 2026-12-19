use crate::hardware::dmi::DeviceInfo;
use crate::hardware::fan_curve::{FanCurveState, FanPoint};
use crate::hardware::gpu::GpuState;
use crate::hardware::hotkeys::{HotkeyEventPayload, HotkeyListenerStatus};
use crate::hardware::keyboard::KeyboardState;
use crate::hardware::power_limits::PowerLimitsState;
use crate::hardware::sensors::TelemetrySnapshot;
use crate::hardware::system_info::SystemInfoSnapshot;
use crate::hardware::HardwareCapabilities;
use serde::{Deserialize, Serialize};

pub const SOCKET_PATH: &str = "/run/vaned.sock";

/// Strictly whitelisted hardware commands accepted by the root `vaned` daemon.
/// Arbitrary file paths or shell commands are NEVER accepted.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "cmd", content = "args", rename_all = "camelCase")]
pub enum DaemonRequest {
    Ping,
    Subscribe,
    GetHardwareSnapshot {
        gpu_optimized: bool,
        kbd_mode: u8,
        kbd_speed: u8,
        kbd_rgb: [u8; 3],
        kbd_state: [bool; 4],
    },
    GetTelemetry,
    GetGpuState,
    GetSystemInfo,
    GetPowerLimits,
    GetHotkeyStatus,
    SetProfile {
        profile: String,
    },
    SetGpuMode {
        mode: String,
    },
    CancelPendingGpu {
        gpu_optimized: bool,
    },
    SetBatteryLimit {
        limit: u8,
    },
    ApplyFanCurve {
        profile: String,
        cpu_points: Option<Vec<FanPoint>>,
        gpu_points: Option<Vec<FanPoint>>,
        #[serde(default)]
        mid_points: Option<Vec<FanPoint>>,
    },
    ResetFanCurve,
    SetPowerLimits {
        pl1_spl: Option<u32>,
        pl2_sppt: Option<u32>,
        pl3_fppt: Option<u32>,
        nv_dynamic_boost: Option<u32>,
        nv_temp_target: Option<u32>,
    },
    ResetPowerLimits,
    SetKeyboardBrightness {
        level: u8,
    },
    SetKeyboardRgb {
        mode: u8,
        red: u8,
        green: u8,
        blue: u8,
        speed: u8,
    },
    SetKeyboardState {
        boot: bool,
        awake: bool,
        sleep: bool,
        shutdown: bool,
    },
    SetPanelOverdrive {
        enabled: bool,
    },
    SetCpuBoost {
        enabled: bool,
    },
    SetBootSound {
        enabled: bool,
    },
    RebootSystem,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HardwareSnapshot {
    pub device: DeviceInfo,
    pub capabilities: HardwareCapabilities,
    pub hotkey_listener: HotkeyListenerStatus,
    pub profile: String,
    pub battery_limit: Option<u8>,
    pub keyboard: KeyboardState,
    pub gpu: GpuState,
    pub fan_curves: FanCurveState,
    pub power_limits: PowerLimitsState,
    pub telemetry: TelemetrySnapshot,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "status", content = "data", rename_all = "camelCase")]
pub enum DaemonResponse {
    Ok,
    Pong,
    Profile(String),
    BatteryLimit(u8),
    Brightness(u8),
    BoolVal(bool),
    Telemetry(TelemetrySnapshot),
    HotkeyStatus(HotkeyListenerStatus),
    Gpu {
        state: GpuState,
        optimized: bool,
    },
    FanCurve(FanCurveState),
    PowerLimits(PowerLimitsState),
    SystemInfo(SystemInfoSnapshot),
    HardwareSnapshot(HardwareSnapshot),
    Error(String),
}

/// Real-time events pushed by `vaned` to connected `vane` GUI clients.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "event", content = "payload", rename_all = "camelCase")]
pub enum DaemonEvent {
    ToggleWindow,
    ProfileChanged(String),
    KeyboardBrightnessChanged(u8),
    AuraModeCycleRequested,
    HotkeyPressed(HotkeyEventPayload),
    AcStateChanged(bool),
    GpuBusyOnBattery,
}
