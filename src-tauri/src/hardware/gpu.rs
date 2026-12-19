use super::{read_trimmed, sensors::is_on_ac, write_sysfs};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeSet, HashSet};
use std::fs;
use std::path::{Path, PathBuf};

const PENDING_GPU_FILE: &str = "/run/vaned-gpu-pending.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct PendingGpuRecord {
    pending_mode: String,
}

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

fn read_pending_file() -> Option<String> {
    let raw = fs::read_to_string(PENDING_GPU_FILE).ok()?;
    let rec: PendingGpuRecord = serde_json::from_str(&raw).ok()?;
    Some(rec.pending_mode)
}

fn write_pending_file(mode: Option<&str>) {
    match mode {
        Some(m) => {
            if let Ok(json) = serde_json::to_string(&PendingGpuRecord {
                pending_mode: m.to_string(),
            }) {
                let _ = fs::write(PENDING_GPU_FILE, json);
            }
        }
        None => {
            if Path::new(PENDING_GPU_FILE).exists() {
                let _ = fs::remove_file(PENDING_GPU_FILE);
            }
        }
    }
}

/// Reads /sys/class/drm/card*/device/vendor to determine true booted hardware GPU routing:
/// returns (has_igpu [AMD 0x1002 or Intel 0x8086], has_nvidia [0x10de]).
fn inspect_drm_vendors() -> (bool, bool) {
    let mut has_igpu = false;
    let mut has_nvidia = false;

    if let Ok(entries) = fs::read_dir("/sys/class/drm") {
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().to_string();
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

    // Determine pending reboot target from /run/vaned-gpu-pending.json (tmpfs) OR written_mux != booted
    let file_pending = read_pending_file();
    let (pending_reboot, pending_mode) = if let Some(pm) = file_pending {
        if pm != current_mode {
            (true, Some(pm))
        } else {
            write_pending_file(None);
            (false, None)
        }
    } else {
        match (booted_ultimate, written_mux.as_deref()) {
            (false, Some("0")) => (true, Some("ultimate".to_string())),
            (true, Some("1")) => (true, Some("hybrid".to_string())),
            _ => (false, None),
        }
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

/// Discovers `/dev/dri/card*` and `/dev/dri/renderD*` nodes belonging to an NVIDIA dGPU (0x10de).
fn discover_nvidia_dri_paths() -> HashSet<String> {
    let mut paths = HashSet::new();
    if let Ok(entries) = fs::read_dir("/sys/class/drm") {
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().to_string();
            let is_card = name.starts_with("card") && !name.contains('-');
            let is_render = name.starts_with("renderD");
            if !is_card && !is_render {
                continue;
            }
            if let Some(vendor) = read_trimmed(&entry.path().join("device/vendor")) {
                if vendor.eq_ignore_ascii_case("0x10de") {
                    paths.insert(format!("/dev/dri/{name}"));
                }
            }
        }
    }
    paths
}

/// Scans `/proc/[0-9]*/fd/*` for any active process holding `/dev/nvidia*` or the dGPU's
/// `/dev/dri/{card*,renderD*}` nodes open. Must be checked BEFORE writing `dgpu_disable=1`
/// to prevent `NVRM: Attempting to remove device ... with non-zero usage count!` kernel lockups.
pub fn find_dgpu_holder_processes() -> Vec<String> {
    let nvidia_dri = discover_nvidia_dri_paths();
    let self_pid = std::process::id();
    let mut holders = BTreeSet::new();

    let Ok(proc_entries) = fs::read_dir("/proc") else {
        return Vec::new();
    };

    for entry in proc_entries.flatten() {
        let name = entry.file_name();
        let Some(pid_str) = name.to_str() else {
            continue;
        };
        if !pid_str.bytes().all(|b| b.is_ascii_digit()) {
            continue;
        }
        if pid_str.parse::<u32>().ok() == Some(self_pid) {
            continue;
        }

        let fd_dir = entry.path().join("fd");
        let Ok(fds) = fs::read_dir(&fd_dir) else {
            continue;
        };

        let mut uses_dgpu = false;
        for fd in fds.flatten() {
            if let Ok(target) = fs::read_link(fd.path()) {
                let raw = target.to_string_lossy();
                let clean = raw.strip_suffix(" (deleted)").unwrap_or(&raw);
                if clean.starts_with("/dev/nvidia") || nvidia_dri.contains(clean) {
                    uses_dgpu = true;
                    break;
                }
            }
        }

        if uses_dgpu {
            let comm = read_trimmed(&entry.path().join("comm"))
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| format!("pid:{pid_str}"));
            holders.insert(comm);
        }
    }

    holders.into_iter().collect()
}

/// Hard safety gate before PCI hot-remove (`dgpu_disable=1`).
/// Refuses to write if any process still has an open handle on the NVIDIA dGPU.
fn ensure_dgpu_idle_for_eco() -> Result<(), String> {
    let holders = find_dgpu_holder_processes();
    if !holders.is_empty() {
        return Err(format!("ERR_GPU_BUSY:{}", holders.join(", ")));
    }
    Ok(())
}

fn is_nvidia_pci_active() -> bool {
    if let Ok(entries) = fs::read_dir("/sys/bus/pci/devices") {
        for entry in entries.flatten() {
            let p = entry.path();
            let vendor = read_trimmed(&p.join("vendor")).unwrap_or_default();
            let class = read_trimmed(&p.join("class")).unwrap_or_default();
            if vendor == "0x10de" && (class.starts_with("0x0300") || class.starts_with("0x0302")) {
                return read_trimmed(&p.join("power/runtime_status")).as_deref() == Some("active");
            }
        }
    }
    false
}

fn map_dgpu_write_error(err: String) -> String {
    let low = err.to_lowercase();
    if low.contains("os error 5")
        || low.contains("input/output error")
        || low.contains("os error 16")
        || low.contains("busy")
        || is_nvidia_pci_active()
    {
        "ERR_GPU_BUSY".into()
    } else {
        err
    }
}

/// Cancels any pending MUX reboot switch by writing booted MUX back and deleting /run/vaned-gpu-pending.json.
pub fn cancel_pending_gpu_mode(optimized_enabled: bool) -> Result<GpuState, String> {
    if let Some(mux_path) = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode") {
        let booted_mux = if is_booted_ultimate() { "0" } else { "1" };
        write_sysfs(&mux_path, booted_mux)?;
    }
    write_pending_file(None);
    Ok(read_gpu_state(optimized_enabled))
}

pub fn set_gpu_mode(mode: &str) -> Result<(GpuState, bool), String> {
    let mux_path = find_armoury_or_wmi("gpu_mux_mode", "gpu_mux_mode");
    let dgpu_path = find_armoury_or_wmi("dgpu_disable", "dgpu_disable");
    let booted_ultimate = is_booted_ultimate();

    let mut optimized_flag = false;

    match mode {
        "eco" => {
            if let Some(m) = &mux_path {
                write_sysfs(m, "1")?;
            }
            if booted_ultimate {
                write_pending_file(Some("eco"));
                return Ok((read_gpu_state(false), false));
            }
            write_pending_file(None);
            if let Some(d) = dgpu_path {
                if read_trimmed(&d).as_deref() != Some("1") {
                    ensure_dgpu_idle_for_eco()?;
                    write_sysfs(&d, "1").map_err(map_dgpu_write_error)?;
                }
                if read_trimmed(&d).as_deref() != Some("1") {
                    return Err("ERR_GPU_BUSY".into());
                }
            } else {
                return Err("Eco mode (dgpu_disable) is not supported on this laptop".into());
            }
        }
        "optimized" => {
            optimized_flag = true;
            if let Some(m) = &mux_path {
                write_sysfs(m, "1")?;
            }
            if booted_ultimate {
                write_pending_file(Some("optimized"));
                return Ok((read_gpu_state(true), true));
            }
            write_pending_file(None);
            if let Some(d) = dgpu_path {
                let target = if is_on_ac() { "0" } else { "1" };
                if read_trimmed(&d).as_deref() != Some(target) {
                    if target == "1" {
                        ensure_dgpu_idle_for_eco()?;
                    }
                    write_sysfs(&d, target).map_err(map_dgpu_write_error)?;
                }
            } else {
                return Err("Optimized GPU mode requires dgpu_disable support".into());
            }
        }
        "hybrid" => {
            if let Some(m) = &mux_path {
                write_sysfs(m, "1")?;
            }
            if booted_ultimate {
                write_pending_file(Some("hybrid"));
                return Ok((read_gpu_state(false), false));
            }
            write_pending_file(None);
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
                if !booted_ultimate {
                    write_pending_file(Some("ultimate"));
                } else {
                    write_pending_file(None);
                }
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dgpu_hot_remove_safety_lock_detects_holders() {
        let holders = find_dgpu_holder_processes();
        println!("DGPU_HOLDERS={:?}", holders);
        let res = ensure_dgpu_idle_for_eco();
        println!("ECO_GATE_RESULT={:?}", res);
        if !holders.is_empty() {
            assert!(res.is_err());
            let err = res.unwrap_err();
            assert!(err.starts_with("ERR_GPU_BUSY:"));
        }
    }
}
