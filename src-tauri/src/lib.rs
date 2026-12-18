pub mod config;
pub mod hardware;

use config::{load_config, save_config, AppConfig, ProfileFanCurveRecord};
use hardware::battery::{get_charge_limit, set_charge_limit};
use hardware::dmi::{read_device_info, DeviceInfo};
use hardware::fan_curve::{
    apply_fan_curves, read_fan_curves, reset_fan_curves_to_factory, FanCurveState, FanPoint,
};
use hardware::gpu::{read_gpu_state, set_gpu_mode, set_panel_overdrive, GpuState};
use hardware::keyboard::{
    read_keyboard_state, set_brightness, set_rgb_mode, set_rgb_state, KeyboardState,
};
use hardware::power_limits::{
    apply_power_limits, read_power_limits, reset_power_limits_to_defaults, set_boot_sound,
    set_cpu_boost, PowerLimitsState,
};
use hardware::profiles::{cycle_profile, get_active_profile, set_active_profile};
use hardware::sensors::{is_on_ac, read_telemetry, TelemetrySnapshot};
use hardware::shortcuts::{get_shortcut_profile, ShortcutProfile};
use hardware::{check_permissions, detect_capabilities, HardwareCapabilities, PermissionStatus};

use serde::Serialize;
use std::process::Command;
use std::sync::Mutex;
use std::time::Duration;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, State, WindowEvent};

pub struct AppState {
    pub config: Mutex<AppConfig>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SystemBootstrap {
    pub device: DeviceInfo,
    pub capabilities: HardwareCapabilities,
    pub permissions: PermissionStatus,
    pub shortcuts: ShortcutProfile,
    pub config: AppConfig,
    pub system_locale: String,
    pub profile: String,
    pub battery_limit: Option<u8>,
    pub keyboard: KeyboardState,
    pub gpu: GpuState,
    pub fan_curves: FanCurveState,
    pub power_limits: PowerLimitsState,
    pub telemetry: TelemetrySnapshot,
}

fn detect_system_locale() -> String {
    if let Some(loc) = sys_locale::get_locale() {
        if loc.to_lowercase().starts_with("tr") {
            return "tr".into();
        }
    }
    for var in ["LC_ALL", "LC_MESSAGES", "LANG"] {
        if let Ok(val) = std::env::var(var) {
            if val.to_lowercase().starts_with("tr") {
                return "tr".into();
            }
        }
    }
    "en".into()
}

fn current_exe_string() -> String {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.to_str().map(|s| s.to_string()))
        .unwrap_or_else(|| "vane".to_string())
}

fn apply_saved_curve_for_profile(cfg: &AppConfig, profile: &str) {
    if let Some(rec) = cfg.saved_fan_curves.get(profile) {
        if rec.enabled {
            let _ = apply_fan_curves(Some(&rec.cpu), Some(&rec.gpu));
        } else {
            let _ = reset_fan_curves_to_factory();
        }
    }
}

#[tauri::command]
fn get_system_bootstrap(state: State<'_, AppState>) -> SystemBootstrap {
    let cfg = state.config.lock().unwrap().clone();
    let device = read_device_info();
    let capabilities = detect_capabilities();
    let permissions = check_permissions();
    let shortcuts = get_shortcut_profile(&device.series, &current_exe_string());
    let hw_profile = get_active_profile();
    let profile = if cfg.manual_mode {
        "manual".into()
    } else {
        hw_profile
    };
    let battery_limit = get_charge_limit();
    let keyboard = read_keyboard_state(cfg.kbd_mode, cfg.kbd_speed, cfg.kbd_rgb, cfg.kbd_state);
    let gpu = read_gpu_state(cfg.gpu_optimized);
    let fan_curves = read_fan_curves();
    let power_limits = read_power_limits();
    let telemetry = read_telemetry();

    SystemBootstrap {
        device,
        capabilities,
        permissions,
        shortcuts,
        config: cfg,
        system_locale: detect_system_locale(),
        profile,
        battery_limit,
        keyboard,
        gpu,
        fan_curves,
        power_limits,
        telemetry,
    }
}

#[tauri::command]
fn get_telemetry() -> TelemetrySnapshot {
    read_telemetry()
}

#[tauri::command]
fn cmd_check_permissions() -> PermissionStatus {
    check_permissions()
}

#[tauri::command]
fn cmd_set_profile(profile: String, state: State<'_, AppState>, app: AppHandle) -> Result<String, String> {
    let is_manual = profile == "manual";
    let hw_target = if is_manual { "performance" } else { profile.as_str() };
    let applied_hw = set_active_profile(hw_target)?;

    let cfg_clone = {
        let mut cfg = state.config.lock().unwrap();
        cfg.manual_mode = is_manual;
        if cfg.ac_bat_auto {
            if is_on_ac() {
                cfg.ac_profile = profile.clone();
            } else {
                cfg.bat_profile = profile.clone();
            }
        }
        let _ = save_config(&cfg);
        cfg.clone()
    };

    let ui_profile = if is_manual {
        "manual".to_string()
    } else {
        applied_hw
    };
    apply_saved_curve_for_profile(&cfg_clone, &ui_profile);
    let _ = app.emit("profile-changed", &ui_profile);
    Ok(ui_profile)
}

#[tauri::command]
fn cmd_set_battery_limit(limit: u8) -> Result<u8, String> {
    set_charge_limit(limit)
}

#[tauri::command]
fn cmd_set_keyboard_brightness(level: u8, state: State<'_, AppState>) -> Result<u8, String> {
    let applied = set_brightness(level)?;
    let mut cfg = state.config.lock().unwrap();
    if cfg.ac_bat_auto {
        if is_on_ac() {
            cfg.ac_kbd_brightness = applied;
        } else {
            cfg.bat_kbd_brightness = applied;
        }
        let _ = save_config(&cfg);
    }
    Ok(applied)
}

#[tauri::command]
fn cmd_set_keyboard_rgb(
    mode: u8,
    red: u8,
    green: u8,
    blue: u8,
    speed: u8,
    state: State<'_, AppState>,
) -> Result<KeyboardState, String> {
    set_rgb_mode(mode, red, green, blue, speed)?;
    let mut cfg = state.config.lock().unwrap();
    cfg.kbd_mode = mode.min(3);
    cfg.kbd_speed = speed.min(2);
    cfg.kbd_rgb = [red, green, blue];
    let _ = save_config(&cfg);
    Ok(read_keyboard_state(cfg.kbd_mode, cfg.kbd_speed, cfg.kbd_rgb, cfg.kbd_state))
}

#[tauri::command]
fn cmd_set_keyboard_state(
    boot: bool,
    awake: bool,
    sleep: bool,
    shutdown: bool,
    state: State<'_, AppState>,
) -> Result<KeyboardState, String> {
    set_rgb_state(boot, awake, sleep, shutdown)?;
    let mut cfg = state.config.lock().unwrap();
    cfg.kbd_state = [boot, awake, sleep, shutdown];
    let _ = save_config(&cfg);
    Ok(read_keyboard_state(cfg.kbd_mode, cfg.kbd_speed, cfg.kbd_rgb, cfg.kbd_state))
}

#[tauri::command]
fn cmd_set_gpu_mode(mode: String, state: State<'_, AppState>) -> Result<GpuState, String> {
    let (gpu_state, opt_flag) = set_gpu_mode(&mode)?;
    let mut cfg = state.config.lock().unwrap();
    cfg.gpu_optimized = opt_flag;
    let _ = save_config(&cfg);
    Ok(gpu_state)
}

#[tauri::command]
fn cmd_set_panel_overdrive(enabled: bool) -> Result<bool, String> {
    set_panel_overdrive(enabled)
}

#[tauri::command]
fn cmd_apply_power_limits(
    pl1_spl: Option<u32>,
    pl2_sppt: Option<u32>,
    pl3_fppt: Option<u32>,
    nv_dynamic_boost: Option<u32>,
    nv_temp_target: Option<u32>,
) -> Result<PowerLimitsState, String> {
    apply_power_limits(pl1_spl, pl2_sppt, pl3_fppt, nv_dynamic_boost, nv_temp_target)
}

#[tauri::command]
fn cmd_reset_power_limits() -> Result<PowerLimitsState, String> {
    reset_power_limits_to_defaults()
}

#[tauri::command]
fn cmd_set_cpu_boost(enabled: bool) -> Result<bool, String> {
    set_cpu_boost(enabled)
}

#[tauri::command]
fn cmd_set_boot_sound(enabled: bool) -> Result<bool, String> {
    set_boot_sound(enabled)
}

#[tauri::command]
fn cmd_apply_fan_curves(
    profile: String,
    label: Option<String>,
    cpu_points: Option<Vec<FanPoint>>,
    gpu_points: Option<Vec<FanPoint>>,
    state: State<'_, AppState>,
) -> Result<FanCurveState, String> {
    let hw_target = if profile == "manual" { "performance" } else { profile.as_str() };
    let active = get_active_profile();
    if active != hw_target {
        set_active_profile(hw_target)?;
    }
    let result = apply_fan_curves(cpu_points.as_deref(), gpu_points.as_deref())?;

    let mut cfg = state.config.lock().unwrap();
    cfg.manual_mode = profile == "manual";
    cfg.saved_fan_curves.insert(
        profile,
        ProfileFanCurveRecord {
            enabled: true,
            label,
            cpu: result.cpu_points.clone(),
            gpu: result.gpu_points.clone(),
        },
    );
    let _ = save_config(&cfg);
    Ok(result)
}

#[tauri::command]
fn cmd_reset_fan_curves(
    profile: String,
    state: State<'_, AppState>,
) -> Result<FanCurveState, String> {
    let result = reset_fan_curves_to_factory()?;
    let mut cfg = state.config.lock().unwrap();
    if let Some(rec) = cfg.saved_fan_curves.get_mut(&profile) {
        rec.enabled = false;
        rec.label = None;
    }
    if profile == "manual" {
        cfg.manual_mode = false;
    }
    let _ = save_config(&cfg);
    Ok(result)
}

#[tauri::command]
fn cmd_update_config(
    theme: Option<String>,
    bg_style: Option<String>,
    language: Option<String>,
    close_to_tray: Option<bool>,
    ac_bat_auto: Option<bool>,
    ac_profile: Option<String>,
    bat_profile: Option<String>,
    state: State<'_, AppState>,
) -> Result<AppConfig, String> {
    let mut cfg = state.config.lock().unwrap();
    if let Some(t) = theme {
        cfg.theme = t;
    }
    if let Some(b) = bg_style {
        cfg.bg_style = b;
    }
    if let Some(l) = language {
        cfg.language = l;
    }
    if let Some(c) = close_to_tray {
        cfg.close_to_tray = c;
    }
    if let Some(auto) = ac_bat_auto {
        cfg.ac_bat_auto = auto;
    }
    if let Some(ap) = ac_profile {
        cfg.ac_profile = ap;
    }
    if let Some(bp) = bat_profile {
        cfg.bat_profile = bp;
    }
    save_config(&cfg)?;
    Ok(cfg.clone())
}

const UDEV_RULE_CONTENT: &str = r#"# Vane — ASUS Linux Control Center udev permissions (wheel group + uaccess)
ACTION=="add|change", SUBSYSTEM=="platform", KERNEL=="asus-nb-wmi", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy /sys/devices/platform/asus-nb-wmi/gpu_mux_mode /sys/devices/platform/asus-nb-wmi/dgpu_disable /sys/devices/platform/asus-nb-wmi/panel_od /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile /sys/firmware/acpi/platform_profile 2>/dev/null || true; chmod 664 /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy /sys/devices/platform/asus-nb-wmi/gpu_mux_mode /sys/devices/platform/asus-nb-wmi/dgpu_disable /sys/devices/platform/asus-nb-wmi/panel_od /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile /sys/firmware/acpi/platform_profile 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="firmware-attributes", KERNEL=="asus-armoury", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value 2>/dev/null || true; chmod 664 /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="hwmon", ATTR{name}=="asus_custom_fan_curve", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/pwm* 2>/dev/null || true; chmod 664 /sys%p/pwm* 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="hwmon", ATTR{name}=="asus", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/pwm*_enable 2>/dev/null || true; chmod 664 /sys%p/pwm*_enable 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="power_supply", KERNEL=="BAT*", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/charge_control_end_threshold 2>/dev/null || true; chmod 664 /sys%p/charge_control_end_threshold 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="leds", KERNEL=="asus::kbd_backlight", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/brightness /sys%p/kbd_rgb_mode /sys%p/kbd_rgb_state 2>/dev/null || true; chmod 664 /sys%p/brightness /sys%p/kbd_rgb_mode /sys%p/kbd_rgb_state 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="cpu", KERNEL=="cpu0", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || true; chmod 664 /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || true'"
"#;

#[tauri::command]
fn cmd_install_udev_rules() -> Result<PermissionStatus, String> {
    let escaped = UDEV_RULE_CONTENT.replace('\'', "'\\''");
    let script = format!(
        "set -e\n\
        if systemctl is-active --quiet vaned.service 2>/dev/null; then systemctl disable --now vaned.service 2>/dev/null || true; fi\n\
        printf '%s' '{}' > /etc/udev/rules.d/90-vane-asus.rules\n\
        udevadm control --reload-rules\n\
        udevadm trigger --subsystem-match=platform --subsystem-match=hwmon --subsystem-match=power_supply --subsystem-match=leds --subsystem-match=firmware-attributes --subsystem-match=cpu\n\
        chgrp wheel /sys/firmware/acpi/platform_profile /sys/devices/system/cpu/cpufreq/boost /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value /sys/class/power_supply/BAT*/charge_control_end_threshold /sys/class/leds/asus::kbd_backlight/brightness /sys/class/leds/asus::kbd_backlight/kbd_rgb_mode /sys/class/leds/asus::kbd_backlight/kbd_rgb_state 2>/dev/null || true\n\
        chmod 664 /sys/firmware/acpi/platform_profile /sys/devices/system/cpu/cpufreq/boost /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value /sys/class/power_supply/BAT*/charge_control_end_threshold /sys/class/leds/asus::kbd_backlight/brightness /sys/class/leds/asus::kbd_backlight/kbd_rgb_mode /sys/class/leds/asus::kbd_backlight/kbd_rgb_state 2>/dev/null || true\n",
        escaped
    );

    let out = Command::new("pkexec")
        .arg("sh")
        .arg("-c")
        .arg(&script)
        .output()
        .map_err(|e| format!("Failed to launch pkexec: {e}"))?;

    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() {
            "Failed to install udev rules".into()
        } else {
            err
        });
    }

    Ok(check_permissions())
}

fn toggle_main_window(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("main") {
        let visible = win.is_visible().unwrap_or(false);
        if visible {
            let _ = win.hide();
        } else {
            let _ = win.show();
            let _ = win.unminimize();
            let _ = win.set_focus();
        }
    }
}

fn spawn_ac_watcher(app: AppHandle) {
    std::thread::spawn(move || {
        let mut last_ac = is_on_ac();
        loop {
            std::thread::sleep(Duration::from_secs(2));
            let now_ac = is_on_ac();
            if now_ac == last_ac {
                continue;
            }
            last_ac = now_ac;

            if let Some(st) = app.try_state::<AppState>() {
                let cfg = st.config.lock().unwrap().clone();
                if cfg.ac_bat_auto {
                    let target_prof = if now_ac { &cfg.ac_profile } else { &cfg.bat_profile };
                    let hw_prof = if target_prof == "manual" { "performance" } else { target_prof.as_str() };
                    if set_active_profile(hw_prof).is_ok() {
                        apply_saved_curve_for_profile(&cfg, target_prof);
                        let _ = app.emit("profile-changed", target_prof);
                    }
                    let target_kbd = if now_ac { cfg.ac_kbd_brightness } else { cfg.bat_kbd_brightness };
                    let _ = set_brightness(target_kbd);
                }
                if cfg.gpu_optimized {
                    let _ = set_gpu_mode("optimized");
                }
                let _ = app.emit("ac-state-changed", now_ac);
            }
        }
    });
}

fn setup_tray(app: &AppHandle) -> tauri::Result<()> {
    let show_i = MenuItem::with_id(app, "tray_toggle", "Show / Hide Vane", true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;
    let silent_i = MenuItem::with_id(app, "tray_quiet", "Silent", true, None::<&str>)?;
    let bal_i = MenuItem::with_id(app, "tray_balanced", "Balanced", true, None::<&str>)?;
    let turbo_i = MenuItem::with_id(app, "tray_performance", "Turbo", true, None::<&str>)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let quit_i = MenuItem::with_id(app, "tray_quit", "Quit", true, None::<&str>)?;

    let menu = Menu::with_items(
        app,
        &[&show_i, &sep1, &silent_i, &bal_i, &turbo_i, &sep2, &quit_i],
    )?;

    let mut builder = TrayIconBuilder::with_id("vane-tray")
        .menu(&menu)
        .tooltip("Vane — ASUS Control Center")
        .on_menu_event(|app, event| match event.id.as_ref() {
            "tray_toggle" => toggle_main_window(app),
            "tray_quiet" | "tray_balanced" | "tray_performance" => {
                let target = event.id.as_ref().trim_start_matches("tray_");
                if let Ok(applied) = set_active_profile(target) {
                    if let Some(st) = app.try_state::<AppState>() {
                        let mut cfg = st.config.lock().unwrap();
                        cfg.manual_mode = false;
                        let _ = save_config(&cfg);
                        apply_saved_curve_for_profile(&cfg, &applied);
                    }
                    let _ = app.emit("profile-changed", &applied);
                }
            }
            "tray_quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                toggle_main_window(tray.app_handle());
            }
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }

    let _ = builder.build(app)?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let args: Vec<String> = std::env::args().collect();

    if args.iter().any(|a| a == "--cycle-profile-once") {
        let _ = cycle_profile();
        return;
    }

    let initial_config = load_config();

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            if argv.iter().any(|a| a == "--cycle-profile") {
                if let Ok(next) = cycle_profile() {
                    if let Some(st) = app.try_state::<AppState>() {
                        let mut cfg = st.config.lock().unwrap();
                        cfg.manual_mode = false;
                        let _ = save_config(&cfg);
                        apply_saved_curve_for_profile(&cfg, &next);
                    }
                    let _ = app.emit("profile-changed", &next);
                }
                return;
            }
            if argv.iter().any(|a| a == "--toggle") {
                toggle_main_window(app);
                return;
            }
            if let Some(win) = app.get_webview_window("main") {
                let _ = win.show();
                let _ = win.unminimize();
                let _ = win.set_focus();
            }
        }))
        .manage(AppState {
            config: Mutex::new(initial_config),
        })
        .setup(|app| {
            if let Err(err) = setup_tray(app.handle()) {
                eprintln!("Tray icon setup warning: {err}");
            }
            spawn_ac_watcher(app.handle().clone());
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let close_to_tray = window
                    .app_handle()
                    .try_state::<AppState>()
                    .map(|st| st.config.lock().unwrap().close_to_tray)
                    .unwrap_or(true);
                if close_to_tray {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            get_system_bootstrap,
            get_telemetry,
            cmd_check_permissions,
            cmd_set_profile,
            cmd_set_battery_limit,
            cmd_set_keyboard_brightness,
            cmd_set_keyboard_rgb,
            cmd_set_keyboard_state,
            cmd_set_gpu_mode,
            cmd_set_panel_overdrive,
            cmd_apply_power_limits,
            cmd_reset_power_limits,
            cmd_set_cpu_boost,
            cmd_set_boot_sound,
            cmd_apply_fan_curves,
            cmd_reset_fan_curves,
            cmd_update_config,
            cmd_install_udev_rules,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Vane");
}
