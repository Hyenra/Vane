use super::{read_trimmed, write_sysfs};
use std::fs;
use std::path::PathBuf;

pub fn find_threshold_path() -> Option<PathBuf> {
    let entries = fs::read_dir("/sys/class/power_supply").ok()?;
    for entry in entries.flatten() {
        let p = entry.path();
        if read_trimmed(&p.join("type")).as_deref() == Some("Battery") {
            let th = p.join("charge_control_end_threshold");
            if th.exists() {
                return Some(th);
            }
        }
    }
    None
}

pub fn get_charge_limit() -> Option<u8> {
    let path = find_threshold_path()?;
    read_trimmed(&path)?.parse::<u8>().ok()
}

pub fn set_charge_limit(limit: u8) -> Result<u8, String> {
    let clamped = limit.clamp(60, 100);
    let path = find_threshold_path()
        .ok_or_else(|| "Battery charge threshold is not supported on this hardware".to_string())?;
    write_sysfs(&path, &clamped.to_string())?;
    Ok(get_charge_limit().unwrap_or(clamped))
}
