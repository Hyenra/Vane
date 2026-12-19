use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ShortcutEntry {
    pub action_key: String, // i18n key
    pub keys: String,
    pub keycode: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ShortcutProfile {
    pub series: String,
    pub profile_name: String,
    pub shortcuts: Vec<ShortcutEntry>,
    pub cli_toggle_cmd: String,
    pub cli_cycle_profile_cmd: String,
}

pub fn get_shortcut_profile(series: &str, executable_path: &str) -> ShortcutProfile {
    let exe = if executable_path.is_empty() {
        "vane"
    } else {
        executable_path
    };

    let (profile_name, shortcuts) = match series {
        "tuf" => (
            "ASUS TUF Gaming",
            vec![
                ShortcutEntry {
                    action_key: "shortcut.openApp".into(),
                    keys: "Armoury Crate / M4".into(),
                    keycode: "XF86Launch1 / KEY_PROG3".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.fanProfile".into(),
                    keys: "Fn + F5".into(),
                    keycode: "KEY_FN_F5".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.kbdBrightness".into(),
                    keys: "Fn + ↑ / ↓".into(),
                    keycode: "XF86KbdBrightnessUp/Down".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.auraMode".into(),
                    keys: "Fn + ← / →  (Fn + F4)".into(),
                    keycode: "KEY_PROG4".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.touchpad".into(),
                    keys: "Fn + F10".into(),
                    keycode: "XF86TouchpadToggle".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.micMute".into(),
                    keys: "M3 / Mic Key".into(),
                    keycode: "KEY_MICMUTE / KEY_F20".into(),
                },
            ],
        ),
        "rog" => (
            "ASUS ROG (Strix / Scar / Zephyrus / Flow)",
            vec![
                ShortcutEntry {
                    action_key: "shortcut.openApp".into(),
                    keys: "ROG Key (M4)".into(),
                    keycode: "XF86Launch1 / KEY_PROG1".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.fanProfile".into(),
                    keys: "Fn + F5".into(),
                    keycode: "KEY_FN_F5".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.kbdBrightness".into(),
                    keys: "Fn + F2 / F3".into(),
                    keycode: "XF86KbdBrightnessUp/Down".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.auraMode".into(),
                    keys: "Fn + F4".into(),
                    keycode: "KEY_PROG4".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.touchpad".into(),
                    keys: "Fn + F10".into(),
                    keycode: "XF86TouchpadToggle".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.micMute".into(),
                    keys: "M3 / Mic Key".into(),
                    keycode: "KEY_MICMUTE / KEY_F20".into(),
                },
            ],
        ),
        "zenbook" | "vivobook" => (
            "ASUS Zenbook / Vivobook",
            vec![
                ShortcutEntry {
                    action_key: "shortcut.openApp".into(),
                    keys: "MyASUS Key".into(),
                    keycode: "XF86Launch1 / KEY_PROG1".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.fanProfile".into(),
                    keys: "Fn + F".into(),
                    keycode: "KEY_FN_F".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.kbdBrightness".into(),
                    keys: "Fn + F7".into(),
                    keycode: "KEY_KBDILLUMTOGGLE".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.touchpad".into(),
                    keys: "Fn + F6".into(),
                    keycode: "XF86TouchpadToggle".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.micMute".into(),
                    keys: "Fn + F9".into(),
                    keycode: "KEY_MICMUTE / KEY_F20".into(),
                },
            ],
        ),
        _ => (
            "ASUS Generic",
            vec![
                ShortcutEntry {
                    action_key: "shortcut.openApp".into(),
                    keys: "Armoury Crate / Launch".into(),
                    keycode: "XF86Launch1".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.fanProfile".into(),
                    keys: "Fn + F5".into(),
                    keycode: "KEY_FN_F5".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.kbdBrightness".into(),
                    keys: "Fn + ↑ / ↓".into(),
                    keycode: "XF86KbdBrightnessUp/Down".into(),
                },
                ShortcutEntry {
                    action_key: "shortcut.touchpad".into(),
                    keys: "Fn + F10".into(),
                    keycode: "XF86TouchpadToggle".into(),
                },
            ],
        ),
    };

    ShortcutProfile {
        series: series.to_string(),
        profile_name: profile_name.to_string(),
        shortcuts,
        cli_toggle_cmd: format!("{exe} --toggle"),
        cli_cycle_profile_cmd: format!("{exe} --cycle-profile"),
    }
}
