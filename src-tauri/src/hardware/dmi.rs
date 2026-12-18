use super::read_trimmed;
use super::system_info::{read_cpu_short_name, read_gpu_names_and_drivers};
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct DeviceInfo {
    pub product_name: String,
    pub display_name: String,
    pub board_name: String,
    pub sys_vendor: String,
    pub bios_version: String,
    pub bios_date: String,
    pub series: String,
    pub cpu_short_name: String,
    pub igpu_short_name: Option<String>,
    pub dgpu_short_name: Option<String>,
}

pub fn read_device_info() -> DeviceInfo {
    let base = Path::new("/sys/class/dmi/id");
    let product_name = read_trimmed(&base.join("product_name")).unwrap_or_else(|| "ASUS Laptop".into());
    let board_name = read_trimmed(&base.join("board_name")).unwrap_or_else(|| "Unknown".into());
    let sys_vendor = read_trimmed(&base.join("sys_vendor")).unwrap_or_else(|| "ASUSTeK".into());
    let bios_version = read_trimmed(&base.join("bios_version")).unwrap_or_default();
    let bios_date = read_trimmed(&base.join("bios_date")).unwrap_or_default();

    let combined = format!("{} {}", product_name, board_name).to_lowercase();
    let series = if combined.contains("tuf") || combined.contains("fa50") || combined.contains("fx50") {
        "tuf"
    } else if combined.contains("rog") || combined.contains("zephyrus") || combined.contains("strix") || combined.contains("flow") {
        "rog"
    } else if combined.contains("zenbook") || combined.contains("vivobook") || combined.contains("proart") {
        "zenbook"
    } else {
        "generic"
    }
    .to_string();

    let mut display_name = product_name.clone();
    if !board_name.is_empty() && board_name != "Unknown" {
        let dup = format!("{}_{}", board_name, board_name);
        display_name = display_name.replace(&dup, "").replace(&board_name, "").trim().to_string();
    }
    if display_name.is_empty() {
        display_name = product_name.clone();
    }

    let cpu_short_name = read_cpu_short_name();
    let (igpu_short_name, dgpu_short_name, _, _) = read_gpu_names_and_drivers();

    DeviceInfo {
        product_name,
        display_name,
        board_name,
        sys_vendor,
        bios_version,
        bios_date,
        series,
        cpu_short_name,
        igpu_short_name,
        dgpu_short_name,
    }
}
