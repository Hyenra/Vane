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

use serde::Serialize;
use std::fs::{self, OpenOptions};
use std::io::{ErrorKind, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HardwareCapabilities {
    pub profile_control: bool,
    pub fan_curve_cpu: bool,
    pub fan_curve_gpu: bool,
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

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PermissionStatus {
    pub udev_ready: bool,
    pub writable_count: usize,
    pub total_checked: usize,
    pub missing_paths: Vec<String>,
}

pub fn read_trimmed(path: &Path) -> Option<String> {
    fs::read_to_string(path).ok().map(|s| s.trim().to_string())
}

pub fn is_writable(path: &Path) -> bool {
    if !path.exists() {
        return false;
    }
    OpenOptions::new().write(true).open(path).is_ok()
}

/// Write a single value to a sysfs node with trailing newline.
/// Only falls back to `pkexec` on PermissionDenied; surfaces real kernel errors immediately.
pub fn write_sysfs(path: &Path, value: &str) -> Result<(), String> {
    if !path.exists() {
        return Err(format!("Sysfs path not found: {}", path.display()));
    }

    let payload = format!("{}\n", value.trim());

    match OpenOptions::new().write(true).open(path) {
        Ok(mut file) => {
            if let Err(err) = file.write_all(payload.as_bytes()).and_then(|_| file.flush()) {
                return Err(format!("Kernel rejected '{}' for {}: {}", value.trim(), path.display(), err));
            }
            return Ok(());
        }
        Err(err) if err.kind() != ErrorKind::PermissionDenied => {
            return Err(format!("Cannot open {}: {}", path.display(), err));
        }
        Err(_) => {}
    }

    // PermissionDenied fallback via pkexec tee
    let path_str = path.to_string_lossy().to_string();
    let mut child = Command::new("pkexec")
        .arg("tee")
        .arg(&path_str)
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Permission denied on {} (pkexec failed: {e})", path.display()))?;

    if let Some(mut stdin) = child.stdin.take() {
        stdin
            .write_all(payload.as_bytes())
            .map_err(|e| format!("pkexec stdin failed for {}: {e}", path.display()))?;
    }

    let output = child
        .wait_with_output()
        .map_err(|e| format!("pkexec wait failed for {}: {e}", path.display()))?;

    if output.status.success() {
        Ok(())
    } else {
        let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
        Err(if stderr.is_empty() {
            format!("Permission denied: {}", path.display())
        } else {
            format!("Permission denied on {}: {}", path.display(), stderr)
        })
    }
}

/// Write multiple sysfs (path, value) pairs atomically; uses a single pkexec call if any path lacks write perms.
pub fn write_sysfs_batch(writes: &[(PathBuf, String)]) -> Result<(), String> {
    if writes.is_empty() {
        return Ok(());
    }

    let all_writable = writes.iter().all(|(p, _)| is_writable(p));
    if all_writable {
        for (path, val) in writes {
            let payload = format!("{}\n", val.trim());
            let mut f = OpenOptions::new()
                .write(true)
                .open(path)
                .map_err(|e| format!("Permission denied on {}: {e}", path.display()))?;
            f.write_all(payload.as_bytes())
                .and_then(|_| f.flush())
                .map_err(|e| format!("Kernel rejected '{}' for {}: {e}", val.trim(), path.display()))?;
        }
        return Ok(());
    }

    let mut script = String::from("set -e\n");
    for (path, val) in writes {
        let p = path.to_string_lossy().replace('\'', "'\\''");
        let v = val.trim().replace('\'', "'\\''");
        script.push_str(&format!("printf '%s\\n' '{}' > '{}'\n", v, p));
    }

    let output = Command::new("pkexec")
        .arg("sh")
        .arg("-c")
        .arg(&script)
        .output()
        .map_err(|e| format!("pkexec failed: {e}"))?;

    if output.status.success() {
        Ok(())
    } else {
        let first_missing = writes
            .iter()
            .find(|(p, _)| !is_writable(p))
            .map(|(p, _)| p.display().to_string())
            .unwrap_or_else(|| "sysfs".into());
        let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
        Err(if stderr.is_empty() {
            format!("Permission denied: {first_missing}")
        } else {
            format!("Permission denied on {first_missing}: {stderr}")
        })
    }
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

pub fn check_permissions() -> PermissionStatus {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Some(p) = profiles::find_profile_path() {
        candidates.push(p);
    }
    if let Some(b) = battery::find_threshold_path() {
        candidates.push(b);
    }
    for k in [
        "/sys/class/leds/asus::kbd_backlight/brightness",
        "/sys/class/leds/asus::kbd_backlight/kbd_rgb_mode",
        "/sys/devices/system/cpu/cpufreq/boost",
        "/sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value",
        "/sys/class/firmware-attributes/asus-armoury/attributes/panel_overdrive/current_value",
    ] {
        let p = PathBuf::from(k);
        if p.exists() {
            candidates.push(p);
        }
    }
    if let Some(fc_dir) = find_hwmon_by_name("asus_custom_fan_curve") {
        let pwm1 = fc_dir.join("pwm1_enable");
        if pwm1.exists() {
            candidates.push(pwm1);
        }
    }

    let mut writable_count = 0usize;
    let mut missing_paths = Vec::new();
    for p in &candidates {
        if is_writable(p) {
            writable_count += 1;
        } else {
            missing_paths.push(p.to_string_lossy().to_string());
        }
    }

    PermissionStatus {
        udev_ready: !candidates.is_empty() && missing_paths.is_empty(),
        writable_count,
        total_checked: candidates.len(),
        missing_paths,
    }
}
