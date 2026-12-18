use super::{read_trimmed, sensors::is_on_ac, write_sysfs};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct GpuState {
    pub supported: bool,
    pub mux_supported: bool,
    pub dgpu_disable_supported: bool,
    pub current_mode: String, // "eco" | "hybrid" | "optimized" | "ultimate"
    pub pending_mode: Option<String>,
    pub pending_reboot: bool,
    pub panel_overdrive_supported: bool,
    pub panel_overdrive: bool,
}

fn find_armoury_or_wmi(armoury_attr: &str, wmi_attr: &str) -> Option<PathBuf> {
    let armoury = PathBuf::from(format!(
        "/sys/class/firmware-attributes/asus-armoury/attributes/{armoury_attr}/current_value"
    ));
    if armoury.exists() {
        return Some(armoury);
    }
    let wmi = PathBuf::from(format!("/sys/devices/platform/asus-nb-wmi/{wmi_attr}"));
    if wmi.exists() {
        return Some(wmi);
    }
    None
}

pub fn find_panel_od_path() -> Option<PathBuf> {
    find_armoury_or_wmi("panel_overdrive", "panel_od")
}

pub fn detect_gpu_support() -> (bool, bool) {
    let mux = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode").is_some();
    let dgpu = find_armoury_or_wmi("dgpu_disable", "dgpu_disable").is_some();
    (mux, dgpu)
}

/// Reads /sys/class/drm/card*/device/vendor to determine true booted hardware GPU routing:
/// returns (has_igpu [AMD 0x1002 or Intel 0x8086], has_nvidia [0x10de]).
fn inspect_drm_vendors() -> (bool, bool) {
    let mut has_igpu = false;
    let mut has_nvidia = false;

    if let Ok(entries) = fs::read_dir("/sys/class/drm") {
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().to_string();
            // Match card0, card1, ... (skip connector entries like card1-eDP-1)
            if !name.starts_with("card") || name.contains('-') {
                continue;
            }
            let vendor_path = entry.path().join("device/vendor");
            if let Some(vendor) = read_trimmed(&vendor_path) {
                let v = vendor.to_lowercase();
                if v == "0x1002" || v == "0x8086" {
                    has_igpu = true;
                } else if v == "0x10de" {
                    has_nvidia = true;
                }
            }
        }
    }

    (has_igpu, has_nvidia)
}

/// True hardware detection of whether the laptop is currently booted in Ultimate (dGPU-only MUX) mode.
fn is_booted_ultimate() -> bool {
    let (has_igpu, has_nvidia) = inspect_drm_vendors();
    has_nvidia && !has_igpu
}

pub fn read_gpu_state(optimized_enabled: bool) -> GpuState {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");
    let od_path = find_panel_od_path();

    let written_mux = mux_path.as_ref().and_then(|p| read_trimmed(p));
    let dgpu_val = dgpu_path.as_ref().and_then(|p| read_trimmed(p));
    let booted_ultimate = is_booted_ultimate();

    // 1. Determine TRUE current active mode directly from DRM vendors + dgpu_disable
    let current_mode = if booted_ultimate {
        "ultimate".to_string()
    } else if dgpu_val.as_deref() == Some("1") {
        if optimized_enabled && !is_on_ac() {
            "optimized".to_string()
        } else {
            "eco".to_string()
        }
    } else if optimized_enabled && dgpu_path.is_some() {
        "optimized".to_string()
    } else {
        "hybrid".to_string()
    };

    // 2. Compare written gpu_mux_mode (0=Ultimate, 1=Hybrid) with real booted mode
    let (pending_reboot, pending_mode) = match (booted_ultimate, written_mux.as_deref()) {
        (false, Some("0")) => (true, Some("ultimate".to_string())),
        (true, Some("1")) => (true, Some("hybrid".to_string())),
        _ => (false, None),
    };

    let panel_overdrive = od_path
        .as_ref()
        .and_then(|p| read_trimmed(p))
        .as_deref()
        == Some("1");

    GpuState {
        supported: mux_path.is_some() || dgpu_path.is_some(),
        mux_supported: mux_path.is_some(),
        dgpu_disable_supported: dgpu_path.is_some(),
        current_mode,
        pending_mode,
        pending_reboot,
        panel_overdrive_supported: od_path.is_some(),
        panel_overdrive,
    }
}

fn map_dgpu_write_error(err: String) -> String {
    let low = err.to_lowercase();
    if low.contains("os error 5")
        || low.contains("input/output error")
        || low.contains("os error 16")
        || low.contains("busy")
    {
        "ERR_GPU_BUSY".into()
    } else {
        err
    }
}

/// Cancels any pending MUX reboot switch by writing the currently booted MUX value back to gpu_mux_mode.
pub fn cancel_pending_gpu_mode(optimized_enabled: bool) -> Result<GpuState, String> {
    if let Some(mux_path) = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode") {
        let booted_mux = if is_booted_ultimate() { "0" } else { "1" };
        write_sysfs(&mux_path, booted_mux)?;
    }
    Ok(read_gpu_state(optimized_enabled))
}

/// Applies requested GPU mode without locking buttons:
/// If a pending MUX switch exists when switching to Eco/Optimized/Standard, clears pending MUX first!
pub fn set_gpu_mode(mode: &str) -> Result<(GpuState, bool), String> {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");
    let booted_ultimate = is_booted_ultimate();

    let mut optimized_flag = false;

    match mode {
        "eco" => {
            if let Some(m) = &mux_path {
                // Always ensure MUX is Hybrid (1) before touching dgpu_disable
                if read_trimmed(m).as_deref() != Some("1") {
                    write_sysfs(m, "1")?;
                }
            }
            if booted_ultimate {
                // Cannot disable dGPU while booted in Ultimate; MUX=1 is now pending for reboot
                return Ok((read_gpu_state(false), false));
            }
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() != Some("1") {
                    write_sysfs(&d, "1").map_err(map_dgpu_write_error)?;
                }
            } else {
                return Err("Eco mode (dgpu_disable) is not supported on this laptop".into());
            }
        }
        "optimized" => {
            optimized_flag = true;
            if let Some(m) = &mux_path {
                if read_trimmed(m).as_deref() != Some("1") {
                    write_sysfs(m, "1")?;
                }
            }
            if booted_ultimate {
                return Ok((read_gpu_state(true), true));
            }
            if let Some(d) = dgpu_path {
                let target = if is_on_ac() { "0" } else { "1" };
                if read_trimmed(&d).as_deref() != Some(target) {
                    write_sysfs(&d, target).map_err(map_dgpu_write_error)?;
                }
            } else {
                return Err("Optimized GPU mode requires dgpu_disable support".into());
            }
        }
        "hybrid" => {
            if let Some(m) = &mux_path {
                if read_trimmed(m).as_deref() != Some("1") {
                    write_sysfs(m, "1")?;
                }
            }
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() == Some("1") {
                    write_sysfs(&d, "0").map_err(map_dgpu_write_error)?;
                }
            }
        }
        "ultimate" => {
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() == Some("1") {
                    write_sysfs(&d, "0").map_err(map_dgpu_write_error)?;
                }
            }
            if let Some(m) = mux_path {
                write_sysfs(&m, "0")?;
            } else {
                return Err("Ultimate MUX switch is not supported on this laptop".into());
            }
        }
        _ => return Err(format!("Unknown GPU mode: {mode}")),
    }

    Ok((read_gpu_state(optimized_flag), optimized_flag))
}

pub fn set_panel_overdrive(enabled: bool) -> Result<bool, String> {
    let path = find_panel_od_path()
        .ok_or_else(|| "Panel Overdrive is not supported on this laptop".to_string())?;
    write_sysfs(&path, if enabled { "1" } else { "0" })?;
    Ok(read_trimmed(&path).as_deref() == Some("1"))
}
