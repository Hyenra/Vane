use super::{read_trimmed, write_sysfs, write_sysfs_batch};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

const ARMOURY_ATTRS: &str = "/sys/class/firmware-attributes/asus-armoury/attributes";
const CPU_BOOST_PATH: &str = "/sys/devices/system/cpu/cpufreq/boost";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NumericAttr {
    pub current: u32,
    pub min: u32,
    pub max: u32,
    pub default_val: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PowerLimitsState {
    pub pl1_spl: Option<NumericAttr>,
    pub pl2_sppt: Option<NumericAttr>,
    pub pl3_fppt: Option<NumericAttr>,
    pub nv_dynamic_boost: Option<NumericAttr>,
    pub nv_temp_target: Option<NumericAttr>,
    pub cpu_boost_supported: bool,
    pub cpu_boost: bool,
    pub boot_sound_supported: bool,
    pub boot_sound: bool,
}

fn read_armoury_numeric(name: &str) -> Option<NumericAttr> {
    let dir = Path::new(ARMOURY_ATTRS).join(name);
    let cur = read_trimmed(&dir.join("current_value"))?.parse::<u32>().ok()?;
    let min = read_trimmed(&dir.join("min_value"))
        .and_then(|s| s.parse::<u32>().ok())
        .unwrap_or(5);
    let max = read_trimmed(&dir.join("max_value"))
        .and_then(|s| s.parse::<u32>().ok())
        .unwrap_or(100);
    let default_val = read_trimmed(&dir.join("default_value"))
        .and_then(|s| s.parse::<u32>().ok())
        .unwrap_or(cur);
    Some(NumericAttr {
        current: cur,
        min,
        max,
        default_val,
    })
}

pub fn read_power_limits() -> PowerLimitsState {
    let boost_p = Path::new(CPU_BOOST_PATH);
    let cpu_boost_supported = boost_p.exists();
    let cpu_boost = read_trimmed(boost_p).as_deref() == Some("1");

    let boot_p = Path::new(ARMOURY_ATTRS).join("boot_sound/current_value");
    let boot_sound_supported = boot_p.exists();
    let boot_sound = read_trimmed(&boot_p).as_deref() == Some("1");

    PowerLimitsState {
        pl1_spl: read_armoury_numeric("ppt_pl1_spl"),
        pl2_sppt: read_armoury_numeric("ppt_pl2_sppt"),
        pl3_fppt: read_armoury_numeric("ppt_pl3_fppt"),
        nv_dynamic_boost: read_armoury_numeric("nv_dynamic_boost"),
        nv_temp_target: read_armoury_numeric("nv_temp_target"),
        cpu_boost_supported,
        cpu_boost,
        boot_sound_supported,
        boot_sound,
    }
}

pub fn apply_power_limits(
    pl1_spl: Option<u32>,
    pl2_sppt: Option<u32>,
    pl3_fppt: Option<u32>,
    nv_dynamic_boost: Option<u32>,
    nv_temp_target: Option<u32>,
) -> Result<PowerLimitsState, String> {
    let cur = read_power_limits();
    let mut writes: Vec<(PathBuf, String)> = Vec::new();

    let mut queue = |name: &str, attr: &Option<NumericAttr>, val: Option<u32>| {
        if let (Some(a), Some(v)) = (attr, val) {
            let clamped = v.clamp(a.min, a.max);
            writes.push((
                Path::new(ARMOURY_ATTRS).join(name).join("current_value"),
                clamped.to_string(),
            ));
        }
    };

    queue("ppt_pl1_spl", &cur.pl1_spl, pl1_spl);
    queue("ppt_pl2_sppt", &cur.pl2_sppt, pl2_sppt);
    queue("ppt_pl3_fppt", &cur.pl3_fppt, pl3_fppt);
    queue("nv_dynamic_boost", &cur.nv_dynamic_boost, nv_dynamic_boost);
    queue("nv_temp_target", &cur.nv_temp_target, nv_temp_target);

    write_sysfs_batch(&writes)?;
    Ok(read_power_limits())
}

pub fn reset_power_limits_to_defaults() -> Result<PowerLimitsState, String> {
    let cur = read_power_limits();
    let mut writes: Vec<(PathBuf, String)> = Vec::new();

    for (name, attr) in [
        ("ppt_pl1_spl", &cur.pl1_spl),
        ("ppt_pl2_sppt", &cur.pl2_sppt),
        ("ppt_pl3_fppt", &cur.pl3_fppt),
        ("nv_dynamic_boost", &cur.nv_dynamic_boost),
        ("nv_temp_target", &cur.nv_temp_target),
    ] {
        if let Some(a) = attr {
            let safe_def = a.default_val.clamp(a.min, a.max);
            writes.push((
                Path::new(ARMOURY_ATTRS).join(name).join("current_value"),
                safe_def.to_string(),
            ));
        }
    }

    write_sysfs_batch(&writes)?;
    Ok(read_power_limits())
}

pub fn set_cpu_boost(enabled: bool) -> Result<bool, String> {
    let p = Path::new(CPU_BOOST_PATH);
    if !p.exists() {
        return Err("CPU Turbo Boost sysfs control not available on this kernel".into());
    }
    write_sysfs(p, if enabled { "1" } else { "0" })?;
    Ok(read_trimmed(p).as_deref() == Some("1"))
}

pub fn set_boot_sound(enabled: bool) -> Result<bool, String> {
    let p = Path::new(ARMOURY_ATTRS).join("boot_sound/current_value");
    if !p.exists() {
        return Err("Boot Sound is not supported on this laptop".into());
    }
    write_sysfs(&p, if enabled { "1" } else { "0" })?;
    Ok(read_trimmed(&p).as_deref() == Some("1"))
}
