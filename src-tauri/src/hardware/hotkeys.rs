use crate::hardware::profiles::{cycle_profile, get_active_profile};
use crate::hardware::read_trimmed;
use crate::ipc::DaemonEvent;
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::fs::{self, File};
use std::io::{ErrorKind, Read};
use std::path::Path;
use std::sync::{Arc, Mutex};
use std::time::Duration;

const EV_KEY: u16 = 1;
// Linux asus-wmi.c & hid-asus.c standard keycodes across TUF, ROG, Zephyrus, Flow, Zenbook, Vivobook
const KEY_PROG1: u16 = 148;          // ROG / MyASUS / M4
const KEY_PROG2: u16 = 149;          // ASUS Secondary Launch
const KEY_BOOKMARKS: u16 = 156;      // XF86Launch1
const KEY_F20: u16 = 190;            // Mic Mute (standard Linux keycode)
const KEY_PROG3: u16 = 202;          // Armoury Crate on TUF / ROG
const KEY_PROG4: u16 = 203;          // Aura cycle on TUF / ROG
const KEY_KBDILLUMTOGGLE: u16 = 228; // Keyboard backlight toggle (Zenbook / Vivobook)
const KEY_KBDILLUMDOWN: u16 = 229;   // Keyboard brightness down
const KEY_KBDILLUMUP: u16 = 230;     // Keyboard brightness up
const KEY_MICMUTE: u16 = 248;        // Mic Mute (hid-asus / newer kernels)
const KEY_FN_F5: u16 = 470;          // Fan / Performance profile on TUF / ROG
const KEY_FN_F: u16 = 482;           // Fan profile on Zenbook / Vivobook
const KEY_TOUCHPAD_TOGGLE: u16 = 530;// Touchpad toggle (Fn+F10 / Fn+F6)

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyDeviceInfo {
    pub name: String,
    pub path: String,
    pub active: bool,
    pub permission_needed: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyListenerStatus {
    pub active: bool,
    pub permission_needed: bool,
    pub devices: Vec<HotkeyDeviceInfo>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct HotkeyEventPayload {
    pub device_name: String,
    pub key_name: String,
    pub key_code: u16,
}

fn key_code_label(code: u16) -> String {
    match code {
        KEY_PROG1 => "KEY_PROG1 (ROG / MyASUS / M4)".into(),
        KEY_PROG2 => "KEY_PROG2 (Launch)".into(),
        KEY_BOOKMARKS => "XF86Launch1".into(),
        KEY_F20 | KEY_MICMUTE => "KEY_MICMUTE (Mic Mute)".into(),
        KEY_PROG3 => "KEY_PROG3 (Armoury Crate)".into(),
        KEY_PROG4 => "KEY_PROG4 (Aura)".into(),
        KEY_KBDILLUMTOGGLE => "KEY_KBDILLUMTOGGLE (Kbd Light)".into(),
        KEY_KBDILLUMDOWN => "KEY_KBDILLUMDOWN (Kbd -)".into(),
        KEY_KBDILLUMUP => "KEY_KBDILLUMUP (Kbd +)".into(),
        KEY_FN_F5 => "KEY_FN_F5 (Fn+F5)".into(),
        KEY_FN_F => "KEY_FN_F (Fn+F)".into(),
        KEY_TOUCHPAD_TOGGLE => "KEY_TOUCHPAD_TOGGLE".into(),
        other => format!("KEY_{other}"),
    }
}

/// Dynamically scans /proc/bus/input/devices for ALL ASUS WMI / N-KEY / ITE5570 + built-in keyboard EV_KEY nodes.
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
        let is_target_dev = lower.contains("asus wmi hotkeys")
            || lower.contains("asus-nb-wmi")
            || lower.contains("n-key device")
            || lower.contains("ite5570")
            || lower.contains("hid-asus")
            || lower.contains("asus keyboard")
            || lower.contains("asus rog")
            || lower.contains("at translated set 2 keyboard");

        if is_target_dev {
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
    active_paths: Arc<Mutex<HashSet<String>>>,
    broadcast: Arc<dyn Fn(DaemonEvent) + Send + Sync>,
) {
    let is_regular_kbd = dev_name.to_lowercase().contains("at translated set 2 keyboard");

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

                if !is_regular_kbd || ev_code >= 120 {
                    broadcast(DaemonEvent::HotkeyPressed(HotkeyEventPayload {
                        device_name: dev_name.clone(),
                        key_name: key_code_label(ev_code),
                        key_code: ev_code,
                    }));
                }

                match ev_code {
                    KEY_PROG1 | KEY_PROG2 | KEY_PROG3 | KEY_BOOKMARKS => {
                        broadcast(DaemonEvent::ToggleWindow);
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
                        broadcast(DaemonEvent::ProfileChanged(final_prof));
                    }
                    KEY_PROG4 => {
                        broadcast(DaemonEvent::AuraModeCycleRequested);
                    }
                    KEY_KBDILLUMDOWN | KEY_KBDILLUMUP | KEY_KBDILLUMTOGGLE => {
                        std::thread::sleep(Duration::from_millis(70));
                        if let Some(b) =
                            read_trimmed(Path::new("/sys/class/leds/asus::kbd_backlight/brightness"))
                                .and_then(|s| s.parse::<u8>().ok())
                        {
                            broadcast(DaemonEvent::KeyboardBrightnessChanged(b));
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

fn spawn_sysfs_watcher(broadcast: Arc<dyn Fn(DaemonEvent) + Send + Sync>) {
    std::thread::spawn(move || {
        let mut last_profile = get_active_profile();
        let kbd_path = Path::new("/sys/class/leds/asus::kbd_backlight/brightness");
        let mut last_bright = read_trimmed(kbd_path);
        let mut last_ac = crate::hardware::sensors::is_on_ac();

        loop {
            std::thread::sleep(Duration::from_millis(350));

            let now_profile = get_active_profile();
            if now_profile != last_profile {
                last_profile = now_profile.clone();
                broadcast(DaemonEvent::ProfileChanged(now_profile));
            }

            let now_bright = read_trimmed(kbd_path);
            if now_bright != last_bright {
                last_bright = now_bright.clone();
                if let Some(val) = now_bright.and_then(|s| s.parse::<u8>().ok()) {
                    broadcast(DaemonEvent::KeyboardBrightnessChanged(val));
                }
            }

            let now_ac = crate::hardware::sensors::is_on_ac();
            if now_ac != last_ac {
                last_ac = now_ac;
                broadcast(DaemonEvent::AcStateChanged(now_ac));
            }
        }
    });
}

/// Spawns parallel root evdev readers + sysfs watcher inside `vaned`.
pub fn spawn_daemon_hotkey_listeners(
    status_arc: Arc<Mutex<HotkeyListenerStatus>>,
    broadcast: Arc<dyn Fn(DaemonEvent) + Send + Sync>,
) {
    spawn_sysfs_watcher(Arc::clone(&broadcast));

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
                let already = active_paths
                    .lock()
                    .map(|s| s.contains(&dev.path))
                    .unwrap_or(false);
                if !already {
                    if let Ok(mut set) = active_paths.lock() {
                        set.insert(dev.path.clone());
                    }
                    spawn_single_device_reader(
                        dev.path.clone(),
                        dev.name.clone(),
                        Arc::clone(&active_paths),
                        Arc::clone(&broadcast),
                    );
                }
            }

            std::thread::sleep(Duration::from_secs(5));
        }
    });
}
