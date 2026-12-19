use super::{find_hwmon_by_name, read_trimmed};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::Path;
use std::process::Command;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TelemetrySnapshot {
    pub cpu_temp: Option<f32>,
    pub gpu_temp: Option<f32>,
    pub gpu_source: String, // "dgpu" | "igpu" | "sleeping" | "disabled"
    pub cpu_fan_rpm: u32,
    pub gpu_fan_rpm: u32,
    #[serde(default)]
    pub mid_fan_rpm: Option<u32>,
    pub battery_percent: Option<u8>,
    pub battery_status: String,
    pub battery_health: Option<f32>,
    pub battery_voltage_v: Option<f32>,
    pub on_ac: bool,
    pub power_watts: Option<f32>,
}

fn read_temp_c(path: &Path) -> Option<f32> {
    let raw: f32 = read_trimmed(path)?.parse().ok()?;
    Some((raw / 1000.0 * 10.0).round() / 10.0)
}

fn read_cpu_temp() -> Option<f32> {
    for drv in ["k10temp", "zenpower", "coretemp", "acpitz"] {
        if let Some(hw) = find_hwmon_by_name(drv) {
            if let Some(t) = read_temp_c(&hw.join("temp1_input")) {
                return Some(t);
            }
        }
    }
    None
}

fn read_igpu_temp() -> Option<f32> {
    for drv in ["amdgpu", "i915", "xe"] {
        if let Some(hw) = find_hwmon_by_name(drv) {
            if let Some(t) = read_temp_c(&hw.join("temp1_input")) {
                return Some(t);
            }
        }
    }
    None
}

/// Checks whether an NVIDIA PCI GPU is currently awake (D0) so we never wake a D3cold GPU on battery.
fn is_nvidia_dgpu_awake() -> Option<bool> {
    let entries = fs::read_dir("/sys/bus/pci/devices").ok()?;
    for entry in entries.flatten() {
        let p = entry.path();
        let vendor = read_trimmed(&p.join("vendor")).unwrap_or_default();
        let class = read_trimmed(&p.join("class")).unwrap_or_default();
        if vendor == "0x10de" && (class.starts_with("0x0300") || class.starts_with("0x0302")) {
            let status = read_trimmed(&p.join("power/runtime_status")).unwrap_or_else(|| "active".into());
            return Some(status == "active");
        }
    }
    None
}

fn read_gpu_temp() -> (Option<f32>, String) {
    match is_nvidia_dgpu_awake() {
        Some(true) => {
            if let Ok(out) = Command::new("nvidia-smi")
                .args(["--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"])
                .output()
            {
                if out.status.success() {
                    let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
                    if let Ok(val) = s.lines().next().unwrap_or("").trim().parse::<f32>() {
                        return (Some(val), "dgpu".into());
                    }
                }
            }
            (read_igpu_temp(), "igpu".into())
        }
        Some(false) => (read_igpu_temp(), "sleeping".into()),
        None => {
            if let Some(igpu) = read_igpu_temp() {
                (Some(igpu), "igpu".into())
            } else {
                (None, "disabled".into())
            }
        }
    }
}

fn read_fan_rpms() -> (u32, u32, Option<u32>) {
    if let Some(hw) = find_hwmon_by_name("asus") {
        let cpu_rpm = read_trimmed(&hw.join("fan1_input"))
            .and_then(|s| s.parse::<u32>().ok())
            .unwrap_or(0);
        let gpu_rpm = read_trimmed(&hw.join("fan2_input"))
            .and_then(|s| s.parse::<u32>().ok())
            .unwrap_or(0);
        let mid_path = hw.join("fan3_input");
        let mid_rpm = if mid_path.exists() {
            read_trimmed(&mid_path).and_then(|s| s.parse::<u32>().ok())
        } else {
            None
        };
        return (cpu_rpm, gpu_rpm, mid_rpm);
    }
    (0, 0, None)
}

pub fn is_on_ac() -> bool {
    if let Ok(entries) = fs::read_dir("/sys/class/power_supply") {
        for entry in entries.flatten() {
            let p = entry.path();
            if read_trimmed(&p.join("type")).as_deref() == Some("Mains") {
                if read_trimmed(&p.join("online")).as_deref() == Some("1") {
                    return true;
                }
            }
        }
    }
    false
}

fn read_power_info() -> (Option<u8>, String, Option<f32>, Option<f32>, bool, Option<f32>) {
    let mut on_ac = false;
    let mut bat_pct: Option<u8> = None;
    let mut bat_status = String::from("Unknown");
    let mut health: Option<f32> = None;
    let mut voltage_v: Option<f32> = None;
    let mut watts: Option<f32> = None;

    if let Ok(entries) = fs::read_dir("/sys/class/power_supply") {
        for entry in entries.flatten() {
            let p = entry.path();
            let ptype = read_trimmed(&p.join("type")).unwrap_or_default();
            if ptype == "Mains" {
                if read_trimmed(&p.join("online")).as_deref() == Some("1") {
                    on_ac = true;
                }
            } else if ptype == "Battery" && bat_pct.is_none() {
                bat_pct = read_trimmed(&p.join("capacity")).and_then(|s| s.parse::<u8>().ok());
                bat_status = read_trimmed(&p.join("status")).unwrap_or_else(|| "Unknown".into());

                if let Some(v_uv) = read_trimmed(&p.join("voltage_now")).and_then(|s| s.parse::<f64>().ok()) {
                    voltage_v = Some(((v_uv / 1_000_000.0) * 100.0).round() as f32 / 100.0);
                }

                // Health % via energy_full/design or charge_full/design
                let full_pair = (
                    read_trimmed(&p.join("energy_full")).and_then(|s| s.parse::<f64>().ok()),
                    read_trimmed(&p.join("energy_full_design")).and_then(|s| s.parse::<f64>().ok()),
                );
                let charge_pair = (
                    read_trimmed(&p.join("charge_full")).and_then(|s| s.parse::<f64>().ok()),
                    read_trimmed(&p.join("charge_full_design")).and_then(|s| s.parse::<f64>().ok()),
                );
                if let (Some(f), Some(d)) = full_pair {
                    if d > 0.0 {
                        health = Some((((f / d) * 100.0).clamp(0.0, 100.0) * 10.0).round() as f32 / 10.0);
                    }
                } else if let (Some(f), Some(d)) = charge_pair {
                    if d > 0.0 {
                        health = Some((((f / d) * 100.0).clamp(0.0, 100.0) * 10.0).round() as f32 / 10.0);
                    }
                }

                if let Some(pw) = read_trimmed(&p.join("power_now")).and_then(|s| s.parse::<f64>().ok()) {
                    watts = Some(((pw / 1_000_000.0) * 10.0).round() as f32 / 10.0);
                } else if let (Some(curr), Some(volt)) = (
                    read_trimmed(&p.join("current_now")).and_then(|s| s.parse::<f64>().ok()),
                    read_trimmed(&p.join("voltage_now")).and_then(|s| s.parse::<f64>().ok()),
                ) {
                    let w = (curr * volt) / 1_000_000_000_000.0;
                    watts = Some((w * 10.0).round() as f32 / 10.0);
                }
            }
        }
    }

    (bat_pct, bat_status, health, voltage_v, on_ac, watts)
}

pub fn read_telemetry() -> TelemetrySnapshot {
    let cpu_temp = read_cpu_temp();
    let (gpu_temp, gpu_source) = read_gpu_temp();
    let (cpu_fan_rpm, gpu_fan_rpm, mid_fan_rpm) = read_fan_rpms();
    let (battery_percent, battery_status, battery_health, battery_voltage_v, on_ac, power_watts) =
        read_power_info();

    TelemetrySnapshot {
        cpu_temp,
        gpu_temp,
        gpu_source,
        cpu_fan_rpm,
        gpu_fan_rpm,
        mid_fan_rpm,
        battery_percent,
        battery_status,
        battery_health,
        battery_voltage_v,
        on_ac,
        power_watts,
    }
}
