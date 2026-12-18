use crate::config::save_config;
use crate::hardware::keyboard::{read_keyboard_state, set_rgb_mode};
use crate::hardware::profiles::{cycle_profile, get_active_profile};
use crate::AppState;
use serde::Serialize;
use std::collections::HashSet;
use std::fs::{self, File};
use std::io::{ErrorKind, Read};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager};

const EV_KEY: u16 = 1;
const KEY_PROG1: u16 = 148;
const KEY_PROG2: u16 = 149;
const KEY_PROG3: u16 = 202; // Armoury Crate on TUF
const KEY_PROG4: u16 = 203; // Aura cycle on TUF/ROG
const KEY_KBDILLUMDOWN: u16 = 229;
const KEY_KBDILLUMUP: u16 = 230;
const KEY_FN_F5: u16 = 470; // Fan / Performance profile on TUF/ROG
const KEY_FN_F: u16 = 482;  // Fan profile on Zenbook

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyDeviceInfo {
    pub name: String,
    pub path: String,
    pub active: bool,
    pub permission_needed: bool,
}

#[derive(Debug, Clone, Serialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyListenerStatus {
    pub active: bool,
    pub permission_needed: bool,
    pub devices: Vec<HotkeyDeviceInfo>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyEventPayload {
    pub device_name: String,
    pub key_name: String,
    pub key_code: u16,
}

fn key_code_label(code: u16) -> String {
    match code {
        KEY_PROG1 => "KEY_PROG1 (ROG / M4)".into(),
        KEY_PROG2 => "KEY_PROG2".into(),
        KEY_PROG3 => "KEY_PROG3 (Armoury Crate)".into(),
        KEY_PROG4 => "KEY_PROG4 (Aura)".into(),
        KEY_KBDILLUMDOWN => "KEY_KBDILLUMDOWN (Fn+↓)".into(),
        KEY_KBDILLUMUP => "KEY_KBDILLUMUP (Fn+↑)".into(),
        KEY_FN_F5 => "KEY_FN_F5 (Fn+F5)".into(),
        KEY_FN_F => "KEY_FN_F (Fn+F)".into(),
        other => format!("KEY_{other}"),
    }
}

/// Dynamically scans /proc/bus/input/devices for ALL ASUS WMI / N-KEY / ITE5570 input devices.
pub fn find_all_asus_input_devices() -> Vec<(String, String)> {
    let mut found = Vec::new();
    let Ok(raw) = fs::read_to_string("/proc/bus/input/devices") else {
        return found;
    };

    for block in raw.split("\n\n") {
        let mut name = String::new();
        let mut event_handler: Option<String> = None;

        for line in block.lines() {
            if let Some(rest) = line.strip_prefix("N: Name=") {
                name = rest.trim_matches('"').to_string();
            } else if let Some(rest) = line.strip_prefix("H: Handlers=") {
                for tok in rest.split_whitespace() {
                    if tok.starts_with("event") {
                        event_handler = Some(format!("/dev/input/{tok}"));
                    }
                }
            }
        }

        let lower = name.to_lowercase();
        let is_asus_hotkey_dev = lower.contains("asus wmi hotkeys")
            || lower.contains("asus-nb-wmi")
            || lower.contains("n-key device")
            || lower.contains("ite5570")
            || lower.contains("asus keyboard");

        if is_asus_hotkey_dev {
            if let Some(ev) = event_handler {
                found.push((ev, name));
            }
        }
    }
    found
}

pub fn probe_hotkey_status() -> HotkeyListenerStatus {
    let devs = find_all_asus_input_devices();
    let mut infos = Vec::with_capacity(devs.len());
    let mut any_active = false;
    let mut any_perm_needed = false;

    for (path, name) in devs {
        match File::open(&path) {
            Ok(_) => {
                any_active = true;
                infos.push(HotkeyDeviceInfo {
                    name,
                    path,
                    active: true,
                    permission_needed: false,
                });
            }
            Err(e) if e.kind() == ErrorKind::PermissionDenied => {
                any_perm_needed = true;
                infos.push(HotkeyDeviceInfo {
                    name,
                    path,
                    active: false,
                    permission_needed: true,
                });
            }
            Err(_) => {
                infos.push(HotkeyDeviceInfo {
                    name,
                    path,
                    active: false,
                    permission_needed: false,
                });
            }
        }
    }

    HotkeyListenerStatus {
        active: any_active,
        permission_needed: any_perm_needed,
        devices: infos,
    }
}

fn spawn_single_device_reader(
    dev_path: String,
    dev_name: String,
    app: AppHandle,
    active_paths: Arc<Mutex<HashSet<String>>>,
    apply_curve_fn: fn(&crate::config::AppConfig, &str),
    toggle_win_fn: fn(&AppHandle),
) {
    std::thread::spawn(move || {
        let mut buf = [0u8; 24]; // 64-bit Linux struct input_event
        if let Ok(mut file) = File::open(&dev_path) {
            loop {
                if file.read_exact(&mut buf).is_err() {
                    break;
                }
                let ev_type = u16::from_ne_bytes([buf[16], buf[17]]);
                let ev_code = u16::from_ne_bytes([buf[18], buf[19]]);
                let ev_val = i32::from_ne_bytes([buf[20], buf[21], buf[22], buf[23]]);

                if ev_type != EV_KEY || ev_val != 1 {
                    continue;
                }

                // Emit live key press event for Settings "Last Detected Key" tester
                let _ = app.emit(
                    "hotkey-pressed",
                    HotkeyEventPayload {
                        device_name: dev_name.clone(),
                        key_name: key_code_label(ev_code),
                        key_code: ev_code,
                    },
                );

                match ev_code {
                    KEY_PROG1 | KEY_PROG2 | KEY_PROG3 => {
                        toggle_win_fn(&app);
                    }
                    KEY_FN_F5 | KEY_FN_F => {
                        let before = get_active_profile();
                        std::thread::sleep(Duration::from_millis(90));
                        let after = get_active_profile();
                        let final_prof = if after != before {
                            after
                        } else {
                            cycle_profile().unwrap_or(after)
                        };

                        if let Some(st) = app.try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.manual_mode = false;
                            let _ = save_config(&cfg);
                            apply_curve_fn(&cfg, &final_prof);
                        }
                        let _ = app.emit("profile-changed", &final_prof);
                    }
                    KEY_PROG4 => {
                        if let Some(st) = app.try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            let next_mode = (cfg.kbd_mode + 1) % 4;
                            if set_rgb_mode(
                                next_mode,
                                cfg.kbd_rgb[0],
                                cfg.kbd_rgb[1],
                                cfg.kbd_rgb[2],
                                cfg.kbd_speed,
                            )
                            .is_ok()
                            {
                                cfg.kbd_mode = next_mode;
                                let _ = save_config(&cfg);
                                let kbd = read_keyboard_state(
                                    cfg.kbd_mode,
                                    cfg.kbd_speed,
                                    cfg.kbd_rgb,
                                    cfg.kbd_state,
                                );
                                let _ = app.emit("keyboard-changed", &kbd);
                            }
                        }
                    }
                    KEY_KBDILLUMDOWN | KEY_KBDILLUMUP => {
                        std::thread::sleep(Duration::from_millis(70));
                        if let Some(st) = app.try_state::<AppState>() {
                            let cfg = st.config.lock().unwrap().clone();
                            let kbd = read_keyboard_state(
                                cfg.kbd_mode,
                                cfg.kbd_speed,
                                cfg.kbd_rgb,
                                cfg.kbd_state,
                            );
                            let _ = app.emit("keyboard-changed", &kbd);
                        }
                    }
                    _ => {}
                }
            }
        }
        if let Ok(mut set) = active_paths.lock() {
            set.remove(&dev_path);
        }
    });
}

/// Spawns a lightweight supervisor thread that listens to ALL matching ASUS input devices in parallel.
pub fn spawn_hotkey_listener(
    app: AppHandle,
    status_arc: Arc<Mutex<HotkeyListenerStatus>>,
    apply_curve_fn: fn(&crate::config::AppConfig, &str),
    toggle_win_fn: fn(&AppHandle),
) {
    std::thread::spawn(move || {
        let active_paths: Arc<Mutex<HashSet<String>>> = Arc::new(Mutex::new(HashSet::new()));

        loop {
            let probed = probe_hotkey_status();
            if let Ok(mut st) = status_arc.lock() {
                *st = probed.clone();
            }

            for dev in &probed.devices {
                if !dev.active {
                    continue;
                }
                let already_running = active_paths
                    .lock()
                    .map(|s| s.contains(&dev.path))
                    .unwrap_or(false);
                if !already_running {
                    if let Ok(mut set) = active_paths.lock() {
                        set.insert(dev.path.clone());
                    }
                    spawn_single_device_reader(
                        dev.path.clone(),
                        dev.name.clone(),
                        app.clone(),
                        Arc::clone(&active_paths),
                        apply_curve_fn,
                        toggle_win_fn,
                    );
                }
            }

            std::thread::sleep(Duration::from_secs(4));
        }
    });
}
