use super::{read_trimmed, sensors::is_on_ac, write_sysfs};
use serde::Serialize;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct GpuState {
    pub supported: bool,
    pub mux_supported: bool,
    pub dgpu_disable_supported: bool,
    pub mode: String, // "eco" | "hybrid" | "optimized" | "ultimate"
    pub hardware_mode: String,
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

pub fn read_gpu_state(optimized_enabled: bool) -> GpuState {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");
    let od_path = find_panel_od_path();

    let mux_val = mux_path.as_ref().and_then(|p| read_trimmed(p));
    let dgpu_val = dgpu_path.as_ref().and_then(|p| read_trimmed(p));

    // ASUS kernel semantics:
    // dgpu_disable == 1 => Eco (iGPU only)
    // gpu_mux_mode == 0 => Ultimate (dGPU direct)
    // gpu_mux_mode == 1 => Hybrid / Standard (Optimus)
    let hardware_mode = if dgpu_val.as_deref() == Some("1") {
        "eco"
    } else if mux_val.as_deref() == Some("0") {
        "ultimate"
    } else {
        "hybrid"
    }
    .to_string();

    let mode = if optimized_enabled && dgpu_path.is_some() && hardware_mode != "ultimate" {
        "optimized".to_string()
    } else {
        hardware_mode.clone()
    };

    let pending_reboot = read_trimmed(Path::new(
        "/sys/class/firmware-attributes/asus-armoury/attributes/pending_reboot",
    ))
    .as_deref()
        == Some("1");

    let panel_overdrive = od_path
        .as_ref()
        .and_then(|p| read_trimmed(p))
        .as_deref()
        == Some("1");

    GpuState {
        supported: mux_path.is_some() || dgpu_path.is_some(),
        mux_supported: mux_path.is_some(),
        dgpu_disable_supported: dgpu_path.is_some(),
        mode,
        hardware_mode,
        pending_reboot,
        panel_overdrive_supported: od_path.is_some(),
        panel_overdrive,
    }
}

pub fn set_gpu_mode(mode: &str) -> Result<(GpuState, bool), String> {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");

    let mut optimized_flag = false;

    match mode {
        "eco" => {
            if let Some(m) = &mux_path {
                if read_trimmed(m).as_deref() == Some("0") {
                    // Switching from Ultimate requires MUX=1 + reboot before dgpu_disable=1 works
                    write_sysfs(m, "1")?;
                    return Ok((read_gpu_state(false), false));
                }
            }
            if let Some(d) = dgpu_path {
                write_sysfs(&d, "1")?;
            } else {
                return Err("Eco mode (dgpu_disable) is not supported on this laptop".into());
            }
        }
        "optimized" => {
            optimized_flag = true;
            if let Some(m) = &mux_path {
                if read_trimmed(m).as_deref() == Some("0") {
                    write_sysfs(m, "1")?;
                    return Ok((read_gpu_state(true), true));
                }
            }
            if let Some(d) = dgpu_path {
                let target = if is_on_ac() { "0" } else { "1" };
                let _ = write_sysfs(&d, target);
            } else {
                return Err("Optimized GPU mode requires dgpu_disable support".into());
            }
        }
        "hybrid" => {
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() == Some("1") {
                    write_sysfs(&d, "0")?;
                }
            }
            if let Some(m) = mux_path {
                write_sysfs(&m, "1")?;
            }
        }
        "ultimate" => {
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() == Some("1") {
                    write_sysfs(&d, "0")?;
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
    Ok(enabled)
}
