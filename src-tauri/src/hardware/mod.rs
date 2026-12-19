pub mod battery;
pub mod dmi;
pub mod fan_curve;
pub mod gpu;
pub mod hotkeys;
pub mod keyboard;
pub mod power_limits;
pub mod profiles;
pub mod sensors;
pub mod shortcuts;
pub mod system_info;

use serde::{Deserialize, Serialize};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HardwareCapabilities {
    pub profile_control: bool,
    pub fan_curve_cpu: bool,
    pub fan_curve_gpu: bool,
    #[serde(default)]
    pub fan_curve_mid: bool,
    pub battery_limit: bool,
    pub kbd_backlight: bool,
    pub kbd_rgb: bool,
    pub kbd_rgb_state: bool,
    pub gpu_mux: bool,
    pub dgpu_disable: bool,
    pub panel_overdrive: bool,
    pub cpu_ppt: bool,
    pub nv_dynamic_boost: bool,
    pub nv_temp_target: bool,
    pub cpu_boost: bool,
    pub boot_sound: bool,
}

pub fn read_trimmed(path: &Path) -> Option<String> {
    fs::read_to_string(path).ok().map(|s| s.trim().to_string())
}

/// Direct sysfs write executed by the privileged `vaned` root daemon.
pub fn write_sysfs(path: &Path, value: &str) -> Result<(), String> {
    if !path.exists() {
        return Err(format!("Sysfs path not found: {}", path.display()));
    }
    let payload = format!("{}\n", value.trim());
    let mut file = OpenOptions::new()
        .write(true)
        .open(path)
        .map_err(|e| format!("Cannot open {}: {e}", path.display()))?;
    file.write_all(payload.as_bytes())
        .and_then(|_| file.flush())
        .map_err(|e| format!("Kernel rejected '{}' for {}: {e}", value.trim(), path.display()))
}

/// Batch sysfs write executed by the privileged `vaned` root daemon.
pub fn write_sysfs_batch(writes: &[(PathBuf, String)]) -> Result<(), String> {
    for (path, val) in writes {
        write_sysfs(path, val)?;
    }
    Ok(())
}

/// Dynamically scans /sys/class/hwmon/* by `name` file (never hardcoded indices).
pub fn find_hwmon_by_name(target: &str) -> Option<PathBuf> {
    let entries = fs::read_dir("/sys/class/hwmon").ok()?;
    for entry in entries.flatten() {
        let path = entry.path();
        if let Some(name) = read_trimmed(&path.join("name")) {
            if name == target {
                return Some(path);
            }
        }
    }
    None
}

pub fn detect_capabilities() -> HardwareCapabilities {
    let fan_caps = fan_curve::detect_fan_curve_support();
    let gpu_caps = gpu::detect_gpu_support();
    let pwr = power_limits::read_power_limits();
    HardwareCapabilities {
        profile_control: profiles::find_profile_path().is_some()
            || Path::new("/sys/devices/platform/asus-nb-wmi/throttle_thermal_policy").exists(),
        fan_curve_cpu: fan_caps.0,
        fan_curve_gpu: fan_caps.1,
        fan_curve_mid: fan_caps.2,
        battery_limit: battery::find_threshold_path().is_some(),
        kbd_backlight: Path::new("/sys/class/leds/asus::kbd_backlight/brightness").exists(),
        kbd_rgb: Path::new("/sys/class/leds/asus::kbd_backlight/kbd_rgb_mode").exists(),
        kbd_rgb_state: Path::new("/sys/class/leds/asus::kbd_backlight/kbd_rgb_state").exists(),
        gpu_mux: gpu_caps.0,
        dgpu_disable: gpu_caps.1,
        panel_overdrive: gpu::find_panel_od_path().is_some(),
        cpu_ppt: pwr.pl1_spl.is_some() || pwr.pl2_sppt.is_some() || pwr.pl3_fppt.is_some(),
        nv_dynamic_boost: pwr.nv_dynamic_boost.is_some(),
        nv_temp_target: pwr.nv_temp_target.is_some(),
        cpu_boost: pwr.cpu_boost_supported,
        boot_sound: pwr.boot_sound_supported,
    }
}
