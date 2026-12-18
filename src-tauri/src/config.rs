use crate::hardware::fan_curve::{default_curve, FanPoint};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ProfileFanCurveRecord {
    pub enabled: bool,
    pub cpu: Vec<FanPoint>,
    pub gpu: Vec<FanPoint>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AppConfig {
    pub theme: String,        // "auto" | "tuf" | "rog" | "cosmic" | "obsidian" | "daylight"
    pub bg_style: String,     // "solid" | "ambient" | "translucent"
    pub language: String,     // "auto" | "tr" | "en"
    pub close_to_tray: bool,
    pub manual_mode: bool,
    // G-Helper AC / BAT Smart Automation
    pub ac_bat_auto: bool,
    pub ac_profile: String,
    pub bat_profile: String,
    pub ac_kbd_brightness: u8,
    pub bat_kbd_brightness: u8,
    pub gpu_optimized: bool,
    // Keyboard Aura persistence
    pub kbd_mode: u8,
    pub kbd_speed: u8,
    pub kbd_rgb: [u8; 3],
    pub kbd_state: [bool; 4], // [boot, awake, sleep, shutdown]
    pub saved_fan_curves: HashMap<String, ProfileFanCurveRecord>,
}

impl Default for AppConfig {
    fn default() -> Self {
        let mut saved_fan_curves = HashMap::new();
        for p in ["quiet", "balanced", "performance", "manual"] {
            saved_fan_curves.insert(
                p.to_string(),
                ProfileFanCurveRecord {
                    enabled: false,
                    cpu: default_curve(),
                    gpu: default_curve(),
                },
            );
        }

        Self {
            theme: "tuf".into(),
            bg_style: "ambient".into(),
            language: "auto".into(),
            close_to_tray: true,
            manual_mode: false,
            ac_bat_auto: false,
            ac_profile: "performance".into(),
            bat_profile: "quiet".into(),
            ac_kbd_brightness: 2,
            bat_kbd_brightness: 0,
            gpu_optimized: false,
            kbd_mode: 0,
            kbd_speed: 1,
            kbd_rgb: [229, 142, 38],
            kbd_state: [true, true, false, false],
            saved_fan_curves,
        }
    }
}

pub fn config_path() -> PathBuf {
    let base = dirs::config_dir().unwrap_or_else(|| PathBuf::from("/tmp"));
    base.join("asus-tuf-control").join("config.json")
}

pub fn load_config() -> AppConfig {
    let path = config_path();
    if let Ok(raw) = fs::read_to_string(&path) {
        if let Ok(mut cfg) = serde_json::from_str::<AppConfig>(&raw) {
            for p in ["quiet", "balanced", "performance", "manual"] {
                cfg.saved_fan_curves.entry(p.to_string()).or_insert_with(|| {
                    ProfileFanCurveRecord {
                        enabled: false,
                        cpu: default_curve(),
                        gpu: default_curve(),
                    }
                });
            }
            return cfg;
        }
    }
    AppConfig::default()
}

pub fn save_config(cfg: &AppConfig) -> Result<(), String> {
    let path = config_path();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("Failed to create config dir: {e}"))?;
    }
    let json = serde_json::to_string_pretty(cfg)
        .map_err(|e| format!("Failed to serialize config: {e}"))?;
    fs::write(&path, json).map_err(|e| format!("Failed to write config: {e}"))
}
