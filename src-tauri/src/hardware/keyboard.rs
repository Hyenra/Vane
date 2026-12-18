use super::{read_trimmed, write_sysfs};
use serde::{Deserialize, Serialize};
use std::path::Path;

const KBD_DIR: &str = "/sys/class/leds/asus::kbd_backlight";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct KeyboardState {
    pub supported: bool,
    pub rgb_supported: bool,
    pub rgb_state_supported: bool,
    pub brightness: u8,
    pub max_brightness: u8,
    pub mode: u8,  // 0=Static, 1=Breathing, 2=Color Cycle, 3=Strobe
    pub speed: u8, // 0=Slow, 1=Medium, 2=Fast
    pub red: u8,
    pub green: u8,
    pub blue: u8,
    pub state_boot: bool,
    pub state_awake: bool,
    pub state_sleep: bool,
    pub state_shutdown: bool,
}

pub fn read_keyboard_state(
    saved_mode: u8,
    saved_speed: u8,
    saved_rgb: [u8; 3],
    saved_state: [bool; 4],
) -> KeyboardState {
    let base = Path::new(KBD_DIR);
    let supported = base.join("brightness").exists();
    let rgb_supported = base.join("kbd_rgb_mode").exists();
    let rgb_state_supported = base.join("kbd_rgb_state").exists();
    let brightness = read_trimmed(&base.join("brightness"))
        .and_then(|s| s.parse::<u8>().ok())
        .unwrap_or(0);
    let max_brightness = read_trimmed(&base.join("max_brightness"))
        .and_then(|s| s.parse::<u8>().ok())
        .unwrap_or(3);

    KeyboardState {
        supported,
        rgb_supported,
        rgb_state_supported,
        brightness,
        max_brightness,
        mode: saved_mode.min(3),
        speed: saved_speed.min(2),
        red: saved_rgb[0],
        green: saved_rgb[1],
        blue: saved_rgb[2],
        state_boot: saved_state[0],
        state_awake: saved_state[1],
        state_sleep: saved_state[2],
        state_shutdown: saved_state[3],
    }
}

pub fn set_brightness(level: u8) -> Result<u8, String> {
    let base = Path::new(KBD_DIR);
    let max_b = read_trimmed(&base.join("max_brightness"))
        .and_then(|s| s.parse::<u8>().ok())
        .unwrap_or(3);
    let clamped = level.min(max_b);
    let bright_path = base.join("brightness");
    write_sysfs(&bright_path, &clamped.to_string())?;
    Ok(read_trimmed(&bright_path)
        .and_then(|s| s.parse::<u8>().ok())
        .unwrap_or(clamped))
}

pub fn set_rgb_mode(mode: u8, red: u8, green: u8, blue: u8, speed: u8) -> Result<(), String> {
    let path = Path::new(KBD_DIR).join("kbd_rgb_mode");
    if !path.exists() {
        return Err("Keyboard Aura RGB is not supported on this hardware".into());
    }
    let m = mode.min(3);
    let s = speed.min(2);
    // kbd_rgb_mode_index: "cmd mode red green blue speed" (cmd=1 saves & applies)
    let payload = format!("1 {m} {red} {green} {blue} {s}");
    write_sysfs(&path, &payload)
}

pub fn set_rgb_state(boot: bool, awake: bool, sleep: bool, shutdown: bool) -> Result<(), String> {
    let path = Path::new(KBD_DIR).join("kbd_rgb_state");
    if !path.exists() {
        return Err("Keyboard power state lighting (kbd_rgb_state) is not supported".into());
    }
    // kbd_rgb_state_index: "cmd boot awake sleep shutdown"
    let payload = format!(
        "1 {} {} {} {}",
        u8::from(boot),
        u8::from(awake),
        u8::from(sleep),
        u8::from(shutdown)
    );
    write_sysfs(&path, &payload)
}
