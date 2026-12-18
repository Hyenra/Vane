use super::{read_trimmed, sensors::is_on_ac, write_sysfs};
use serde::Serialize;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize)]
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

pub fn is_pending_reboot() -> bool {
    read_trimmed(Path::new(
        "/sys/class/firmware-attributes/asus-armoury/attributes/pending_reboot",
    ))
    .as_deref()
        == Some("1")
}

pub fn read_gpu_state(optimized_enabled: bool, saved_pending_mode: Option<&str>) -> GpuState {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");
    let od_path = find_panel_od_path();

    let mux_val = mux_path.as_ref().and_then(|p| read_trimmed(p));
    let dgpu_val = dgpu_path.as_ref().and_then(|p| read_trimmed(p));

    let hardware_mode = if dgpu_val.as_deref() == Some("1") {
        "eco"
    } else if mux_val.as_deref() == Some("0") {
        "ultimate"
    } else {
        "hybrid"
    }
    .to_string();

    let current_mode = if optimized_enabled && dgpu_path.is_some() && hardware_mode != "ultimate" {
        "optimized".to_string()
    } else {
        hardware_mode.clone()
    };

    let pending_reboot = is_pending_reboot();
    let pending_mode = if pending_reboot {
        if let Some(pm) = saved_pending_mode {
            if pm != current_mode {
                Some(pm.to_string())
            } else {
                Some(if current_mode == "ultimate" { "hybrid" } else { "ultimate" }.to_string())
            }
        } else {
            Some(if current_mode == "ultimate" { "hybrid" } else { "ultimate" }.to_string())
        }
    } else {
        None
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

/// Cancels any pending MUX reboot switch by restoring gpu_mux_mode to its currently booted state.
pub fn cancel_pending_gpu_mode(optimized_enabled: bool) -> Result<GpuState, String> {
    let cur = read_gpu_state(optimized_enabled, None);
    if let Some(mux_path) = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode") {
        let booted_mux = if cur.current_mode == "ultimate" { "0" } else { "1" };
        write_sysfs(&mux_path, booted_mux)?;
    }
    Ok(read_gpu_state(optimized_enabled, None))
}

/// Returns (updated GpuState, optimized_flag, pending_mode_to_persist)
pub fn set_gpu_mode(mode: &str, optimized_currently: bool) -> Result<(GpuState, bool, Option<String>), String> {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");
    let current = read_gpu_state(optimized_currently, None);

    // If a MUX reboot is already pending:
    // - Clicking the currently active mode cancels the pending MUX switch cleanly
    // - Clicking Eco/Optimized while MUX reboot is pending returns ERR_GPU_PENDING_MUX instead of os error 5
    if current.pending_reboot {
        if mode == current.current_mode {
            let cancelled = cancel_pending_gpu_mode(optimized_currently)?;
            return Ok((cancelled, optimized_currently, None));
        }
        if mode == "eco" || mode == "optimized" {
            return Err("ERR_GPU_PENDING_MUX".into());
        }
    }

    let mut optimized_flag = false;
    let mut pending_target: Option<String> = None;

    match mode {
        "eco" => {
            if let Some(m) = &mux_path {
                if read_trimmed(m).as_deref() == Some("0") {
                    write_sysfs(m, "1")?;
                    pending_target = Some("eco".into());
                    let st = read_gpu_state(false, pending_target.as_deref());
                    return Ok((st, false, pending_target));
                }
            }
            if let Some(d) = dgpu_path {
                write_sysfs(&d, "1").map_err(map_dgpu_write_error)?;
            } else {
                return Err("Eco mode (dgpu_disable) is not supported on this laptop".into());
            }
        }
        "optimized" => {
            optimized_flag = true;
            if let Some(m) = &mux_path {
                if read_trimmed(m).as_deref() == Some("0") {
                    write_sysfs(m, "1")?;
                    pending_target = Some("optimized".into());
                    let st = read_gpu_state(true, pending_target.as_deref());
                    return Ok((st, true, pending_target));
                }
            }
            if let Some(d) = dgpu_path {
                let target = if is_on_ac() { "0" } else { "1" };
                write_sysfs(&d, target).map_err(map_dgpu_write_error)?;
            } else {
                return Err("Optimized GPU mode requires dgpu_disable support".into());
            }
        }
        "hybrid" => {
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() == Some("1") {
                    write_sysfs(&d, "0").map_err(map_dgpu_write_error)?;
                }
            }
            if let Some(m) = mux_path {
                if read_trimmed(&m).as_deref() == Some("0") {
                    pending_target = Some("hybrid".into());
                }
                write_sysfs(&m, "1")?;
            }
        }
        "ultimate" => {
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() == Some("1") {
                    write_sysfs(&d, "0").map_err(map_dgpu_write_error)?;
                }
            }
            if let Some(m) = mux_path {
                if read_trimmed(&m).as_deref() != Some("0") {
                    pending_target = Some("ultimate".into());
                }
                write_sysfs(&m, "0")?;
            } else {
                return Err("Ultimate MUX switch is not supported on this laptop".into());
            }
        }
        _ => return Err(format!("Unknown GPU mode: {mode}")),
    }

    let st = read_gpu_state(optimized_flag, pending_target.as_deref());
    let persisted_pending = if st.pending_reboot { st.pending_mode.clone() } else { None };
    Ok((st, optimized_flag, persisted_pending))
}

pub fn set_panel_overdrive(enabled: bool) -> Result<bool, String> {
    let path = find_panel_od_path()
        .ok_or_else(|| "Panel Overdrive is not supported on this laptop".to_string())?;
    write_sysfs(&path, if enabled { "1" } else { "0" })?;
    Ok(read_trimmed(&path).as_deref() == Some("1"))
}
