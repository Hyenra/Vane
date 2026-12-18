use crate::config::AppConfig;
use std::path::PathBuf;
use std::process::Command;
use std::sync::atomic::{AtomicU32, Ordering};

static LAST_NOTIFY_ID: AtomicU32 = AtomicU32::new(0);

fn theme_palette(theme: &str) -> (&'static str, &'static str, &'static str) {
    // Returns (bg_hex, fg_hex, accent_hex)
    match theme {
        "rog" => ("#171316", "#f6eff1", "#e11d48"),
        "cosmic" => ("#171d22", "#eff4f5", "#14b8a6"),
        "obsidian" => ("#151920", "#eef1f5", "#38bdf8"),
        "daylight" => ("#ffffff", "#14181f", "#c26a0c"),
        _ => ("#181715", "#f4efe9", "#e58e26"), // tuf / auto default
    }
}

fn find_vane_osd_binary() -> Option<PathBuf> {
    let candidates = [
        Some(PathBuf::from("/usr/local/bin/vane-osd")),
        std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(|d| d.join("vane-osd"))),
        std::env::current_exe().ok().and_then(|p| {
            p.parent()?
                .parent()?
                .parent()?
                .parent()
                .map(|root| root.join("native/osd/vane-osd"))
        }),
    ];
    candidates.into_iter().flatten().find(|p| p.exists())
}

fn send_native_notification(title: &str, value: &str) {
    let prev_id = LAST_NOTIFY_ID.load(Ordering::Relaxed);
    let out = Command::new("gdbus")
        .args([
            "call",
            "--session",
            "--dest",
            "org.freedesktop.Notifications",
            "--object-path",
            "/org/freedesktop/Notifications",
            "--method",
            "org.freedesktop.Notifications.Notify",
            "Vane",
            &prev_id.to_string(),
            "vane",
            title,
            value,
            "[]",
            "{'transient': <true>, 'urgency': <byte 1>}",
            "1800",
        ])
        .output();

    if let Ok(o) = out {
        if o.status.success() {
            // Parse "(uint32 42,)" to keep updating the exact same notification
            let txt = String::from_utf8_lossy(&o.stdout);
            if let Some(num) = txt
                .split_whitespace()
                .nth(1)
                .map(|s| s.trim_matches(|c: char| !c.is_ascii_digit()))
                .and_then(|s| s.parse::<u32>().ok())
            {
                LAST_NOTIFY_ID.store(num, Ordering::Relaxed);
            }
        }
    }
}

pub fn show_osd(
    cfg: &AppConfig,
    title: &str,
    value: &str,
    icon: &str,
    steps: Option<u8>,
) {
    match cfg.osd_mode.as_str() {
        "off" => return,
        "native" => {
            let t = title.to_string();
            let v = value.to_string();
            std::thread::spawn(move || send_native_notification(&t, &v));
            return;
        }
        _ => {}
    }

    // Default: "vane_osd" (Wayland Layer-Shell overlay, zero focus steal, zero dock icon)
    if let Some(bin) = find_vane_osd_binary() {
        let (bg, fg, accent) = theme_palette(&cfg.theme);
        let mut cmd = Command::new(bin);
        cmd.args([
            "--title",
            title,
            "--value",
            value,
            "--icon",
            icon,
            "--bg",
            bg,
            "--fg",
            fg,
            "--accent",
            accent,
            "--duration",
            "1600",
        ]);
        if let Some(s) = steps {
            cmd.args(["--steps", &s.min(3).to_string()]);
        }
        if cmd.spawn().is_ok() {
            return;
        }
    }

    // Graceful fallback to single-replace native notification if Wayland layer-shell is unavailable
    let t = title.to_string();
    let v = value.to_string();
    std::thread::spawn(move || send_native_notification(&t, &v));
}

pub fn localized_profile_osd(lang: &str, profile: &str) -> (&'static str, &'static str) {
    let is_tr = lang == "tr";
    let title = if is_tr { "Performans Profili" } else { "Performance Profile" };
    let val = match profile {
        "quiet" => if is_tr { "Sessiz" } else { "Silent" },
        "performance" => "Turbo",
        "manual" => if is_tr { "Manuel" } else { "Manual" },
        _ => if is_tr { "Dengeli" } else { "Balanced" },
    };
    (title, val)
}

pub fn localized_aura_osd(lang: &str, mode: u8) -> (&'static str, &'static str) {
    let is_tr = lang == "tr";
    let title = "Aura RGB";
    let val = match mode {
        1 => if is_tr { "Nefes" } else { "Breathing" },
        2 => if is_tr { "Renk Döngüsü" } else { "Color Cycle" },
        3 => if is_tr { "Flaş" } else { "Strobe" },
        _ => if is_tr { "Sabit" } else { "Static" },
    };
    (title, val)
}

pub fn localized_kbd_osd(lang: &str, level: u8) -> (&'static str, String) {
    let is_tr = lang == "tr";
    let title = if is_tr { "Klavye Parlaklığı" } else { "Keyboard Brightness" };
    let val = if level == 0 {
        if is_tr { "Kapalı".into() } else { "Off".into() }
    } else {
        format!("{}/3", level.min(3))
    };
    (title, val)
}
