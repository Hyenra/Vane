use crate::hardware::fan_curve::{default_curves_for_profile, FanPoint};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ProfileFanCurveRecord {
    pub enabled: bool,
    #[serde(default)]
    pub label: Option<String>,
    pub cpu: Vec<FanPoint>,
    pub gpu: Vec<FanPoint>,
    #[serde(default)]
    pub mid: Vec<FanPoint>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct WindowState {
    pub width: u32,
    pub height: u32,
    pub x: i32,
    pub y: i32,
    pub maximized: bool,
}

fn default_osd_mode() -> String {
    "vane_osd".into()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AppConfig {
    pub theme: String,        // "auto" | "tuf" | "rog" | "cosmic" | "obsidian" | "daylight"
    pub bg_style: String,     // "solid" | "ambient" | "translucent"
    pub language: String,     // "auto" | "tr" | "en"
    #[serde(default = "default_osd_mode")]
    pub osd_mode: String,     // "vane_osd" | "native" | "off"
    #[serde(default)]
    pub osd_kbd_brightness: bool,
    pub close_to_tray: bool,
    #[serde(default)]
    pub window_state: Option<WindowState>,
    pub manual_mode: bool,
    // AC / BAT Smart Automation
    pub ac_bat_auto: bool,
    pub ac_profile: String,
    pub bat_profile: String,
    pub ac_kbd_brightness: u8,
    pub bat_kbd_brightness: u8,
    pub gpu_optimized: bool,
    #[serde(default)]
    pub pending_gpu_mode: Option<String>,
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
            let (cpu, gpu) = default_curves_for_profile(p);
            saved_fan_curves.insert(
                p.to_string(),
                ProfileFanCurveRecord {
                    enabled: false,
                    label: None,
                    cpu: cpu.clone(),
                    gpu,
                    mid: cpu,
                },
            );
        }

        Self {
            theme: "tuf".into(),
            bg_style: "ambient".into(),
            language: "auto".into(),
            osd_mode: "vane_osd".into(),
            osd_kbd_brightness: false,
            close_to_tray: true,
            window_state: None,
            manual_mode: false,
            ac_bat_auto: false,
            ac_profile: "performance".into(),
            bat_profile: "quiet".into(),
            ac_kbd_brightness: 2,
            bat_kbd_brightness: 0,
            gpu_optimized: false,
            pending_gpu_mode: None,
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
    base.join("vane").join("config.json")
}

fn legacy_config_path() -> PathBuf {
    let base = dirs::config_dir().unwrap_or_else(|| PathBuf::from("/tmp"));
    base.join("asus-tuf-control").join("config.json")
}

fn curves_equal(a: &[FanPoint], b: &[FanPoint]) -> bool {
    a.len() == b.len() && a.iter().zip(b.iter()).all(|(x, y)| x.temp == y.temp && x.pct == y.pct)
}

pub fn load_config() -> AppConfig {
    let path = config_path();
    let raw_opt = fs::read_to_string(&path).ok().or_else(|| {
        let legacy = legacy_config_path();
        fs::read_to_string(&legacy).ok()
    });
    if let Some(raw) = raw_opt {
        if let Ok(mut cfg) = serde_json::from_str::<AppConfig>(&raw) {
            for p in ["quiet", "balanced", "performance", "manual"] {
                let (def_cpu, def_gpu) = default_curves_for_profile(p);
                cfg.saved_fan_curves.entry(p.to_string()).or_insert_with(|| {
                    ProfileFanCurveRecord {
                        enabled: false,
                        label: None,
                        cpu: def_cpu.clone(),
                        gpu: def_gpu,
                        mid: def_cpu,
                    }
                });
            }

            // Migrate legacy configs where quiet/balanced/performance all had identical disabled curves
            let all_disabled_identical = match (
                cfg.saved_fan_curves.get("quiet"),
                cfg.saved_fan_curves.get("balanced"),
                cfg.saved_fan_curves.get("performance"),
            ) {
                (Some(q), Some(b), Some(p)) => {
                    !q.enabled
                        && !b.enabled
                        && !p.enabled
                        && curves_equal(&q.cpu, &b.cpu)
                        && curves_equal(&b.cpu, &p.cpu)
                }
                _ => false,
            };

            if all_disabled_identical {
                for p in ["quiet", "balanced", "performance", "manual"] {
                    let (def_cpu, def_gpu) = default_curves_for_profile(p);
                    if let Some(rec) = cfg.saved_fan_curves.get_mut(p) {
                        rec.cpu = def_cpu;
                        rec.gpu = def_gpu;
                    }
                }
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
