use super::{read_trimmed, write_sysfs};
use std::fs;
use std::path::{Path, PathBuf};

pub fn find_profile_path() -> Option<PathBuf> {
    let acpi = PathBuf::from("/sys/firmware/acpi/platform_profile");
    if acpi.exists() {
        return Some(acpi);
    }

    let wmi_dir = Path::new("/sys/devices/platform/asus-nb-wmi/platform-profile");
    if let Ok(entries) = fs::read_dir(wmi_dir) {
        for entry in entries.flatten() {
            let candidate = entry.path().join("profile");
            if candidate.exists() {
                return Some(candidate);
            }
        }
    }
    None
}

/// Normalizes kernel profile strings to "quiet" | "balanced" | "performance"
pub fn get_active_profile() -> String {
    if let Some(path) = find_profile_path() {
        if let Some(val) = read_trimmed(&path) {
            return match val.as_str() {
                "quiet" | "low-power" => "quiet".into(),
                "performance" => "performance".into(),
                _ => "balanced".into(),
            };
        }
    }

    let ttp = Path::new("/sys/devices/platform/asus-nb-wmi/throttle_thermal_policy");
    if let Some(val) = read_trimmed(ttp) {
        return match val.as_str() {
            "2" => "quiet".into(),
            "1" => "performance".into(),
            _ => "balanced".into(),
        };
    }

    "balanced".into()
}

pub fn set_active_profile(profile: &str) -> Result<String, String> {
    let normalized = match profile {
        "quiet" | "silent" => "quiet",
        "performance" | "turbo" => "performance",
        _ => "balanced",
    };

    if let Some(path) = find_profile_path() {
        write_sysfs(&path, normalized)?;
        return Ok(normalized.to_string());
    }

    let ttp = Path::new("/sys/devices/platform/asus-nb-wmi/throttle_thermal_policy");
    if ttp.exists() {
        let code = match normalized {
            "quiet" => "2",
            "performance" => "1",
            _ => "0",
        };
        write_sysfs(ttp, code)?;
        return Ok(normalized.to_string());
    }

    Err("No supported ASUS performance profile interface found".into())
}

pub fn cycle_profile() -> Result<String, String> {
    let next = match get_active_profile().as_str() {
        "quiet" => "balanced",
        "balanced" => "performance",
        _ => "quiet",
    };
    set_active_profile(next)
}
