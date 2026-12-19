pub mod config;
pub mod daemon_client;
pub mod hardware;
pub mod ipc;
pub mod osd;

use config::{load_config, save_config, AppConfig, ProfileFanCurveRecord, WindowState};
use daemon_client::{send_request, spawn_event_subscriber};
use hardware::battery::get_charge_limit;
use hardware::dmi::{read_device_info, DeviceInfo};
use hardware::fan_curve::{default_curves_for_profile, read_fan_curves, FanCurveState, FanPoint};
use hardware::gpu::{read_gpu_state, GpuState};
use hardware::hotkeys::HotkeyListenerStatus;
use hardware::keyboard::{read_keyboard_state, KeyboardState};
use hardware::power_limits::{read_power_limits, PowerLimitsState};
use hardware::profiles::get_active_profile;
use hardware::sensors::{is_on_ac, read_telemetry, TelemetrySnapshot};
use hardware::shortcuts::{get_shortcut_profile, ShortcutProfile};
use hardware::system_info::{read_system_info, SystemInfoSnapshot};
use hardware::{detect_capabilities, HardwareCapabilities};
use ipc::{DaemonEvent, DaemonRequest, DaemonResponse};

use serde::Serialize;
use std::fs;
use std::path::PathBuf;
use std::sync::Mutex;
use tauri::async_runtime::spawn_blocking;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, PhysicalSize, State, WindowEvent};

pub struct AppState {
    pub config: Mutex<AppConfig>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SystemBootstrap {
    pub daemon_online: bool,
    pub device: DeviceInfo,
    pub capabilities: HardwareCapabilities,
    pub hotkey_listener: HotkeyListenerStatus,
    pub shortcuts: ShortcutProfile,
    pub config: AppConfig,
    pub autostart_enabled: bool,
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
        .unwrap_or_else(|| "/usr/local/bin/vane".to_string())
}

fn autostart_file_path() -> PathBuf {
    dirs::config_dir()
        .unwrap_or_else(|| PathBuf::from("/tmp"))
        .join("autostart")
        .join("vane.desktop")
}

fn is_autostart_enabled() -> bool {
    autostart_file_path().exists()
}

fn set_autostart_file(enabled: bool) -> Result<bool, String> {
    let path = autostart_file_path();
    if enabled {
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).map_err(|e| format!("Failed to create autostart dir: {e}"))?;
        }
        let exe = current_exe_string();
        let content = format!(
            "[Desktop Entry]\n\
             Type=Application\n\
             Name=Vane\n\
             Comment=ASUS Linux Hardware Control Center (Background Tray & Hotkeys)\n\
             Exec={exe} --minimized\n\
             Icon=vane\n\
             Terminal=false\n\
             X-GNOME-Autostart-enabled=true\n\
             StartupWMClass=vane\n"
        );
        fs::write(&path, content).map_err(|e| format!("Failed to write autostart file: {e}"))?;
        Ok(true)
    } else {
        if path.exists() {
            fs::remove_file(&path).map_err(|e| format!("Failed to remove autostart file: {e}"))?;
        }
        Ok(false)
    }
}

fn apply_saved_curve_via_daemon(cfg: &AppConfig, profile: &str) {
    if let Some(rec) = cfg.saved_fan_curves.get(profile) {
        if rec.enabled {
            let _ = send_request(&DaemonRequest::ApplyFanCurve {
                profile: profile.to_string(),
                cpu_points: Some(rec.cpu.clone()),
                gpu_points: Some(rec.gpu.clone()),
                mid_points: if rec.mid.len() == 8 {
                    Some(rec.mid.clone())
                } else {
                    None
                },
            });
        } else {
            let _ = send_request(&DaemonRequest::ResetFanCurve);
        }
    }
}

#[tauri::command]
async fn get_system_bootstrap(state: State<'_, AppState>) -> Result<SystemBootstrap, String> {
    let cfg = state.config.lock().unwrap().clone();

    spawn_blocking(move || {
        let autostart_enabled = is_autostart_enabled();
        let sys_locale = detect_system_locale();

        let daemon_req = DaemonRequest::GetHardwareSnapshot {
            gpu_optimized: cfg.gpu_optimized,
            kbd_mode: cfg.kbd_mode,
            kbd_speed: cfg.kbd_speed,
            kbd_rgb: cfg.kbd_rgb,
            kbd_state: cfg.kbd_state,
        };

        if let Ok(DaemonResponse::HardwareSnapshot(snap)) = send_request(&daemon_req) {
            let shortcuts = get_shortcut_profile(&snap.device.series, &current_exe_string());
            let profile = if cfg.manual_mode {
                "manual".into()
            } else {
                snap.profile
            };
            return SystemBootstrap {
                daemon_online: true,
                device: snap.device,
                capabilities: snap.capabilities,
                hotkey_listener: snap.hotkey_listener,
                shortcuts,
                config: cfg,
                autostart_enabled,
                system_locale: sys_locale,
                profile,
                battery_limit: snap.battery_limit,
                keyboard: snap.keyboard,
                gpu: snap.gpu,
                fan_curves: snap.fan_curves,
                power_limits: snap.power_limits,
                telemetry: snap.telemetry,
            };
        }

        // Read-only fallback when `vaned` service is offline
        let device = read_device_info();
        let capabilities = detect_capabilities();
        let shortcuts = get_shortcut_profile(&device.series, &current_exe_string());
        let hw_profile = get_active_profile();
        let profile = if cfg.manual_mode {
            "manual".into()
        } else {
            hw_profile
        };

        SystemBootstrap {
            daemon_online: false,
            device,
            capabilities,
            hotkey_listener: HotkeyListenerStatus::default(),
            shortcuts,
            config: cfg.clone(),
            autostart_enabled,
            system_locale: sys_locale,
            profile,
            battery_limit: get_charge_limit(),
            keyboard: read_keyboard_state(cfg.kbd_mode, cfg.kbd_speed, cfg.kbd_rgb, cfg.kbd_state),
            gpu: read_gpu_state(cfg.gpu_optimized),
            fan_curves: read_fan_curves(),
            power_limits: read_power_limits(),
            telemetry: read_telemetry(),
        }
    })
    .await
    .map_err(|e| format!("Bootstrap task failed: {e}"))
}

#[tauri::command]
async fn get_telemetry() -> Result<TelemetrySnapshot, String> {
    spawn_blocking(|| match send_request(&DaemonRequest::GetTelemetry) {
        Ok(DaemonResponse::Telemetry(t)) => t,
        _ => read_telemetry(),
    })
    .await
    .map_err(|e| format!("Telemetry task failed: {e}"))
}

#[tauri::command]
async fn cmd_get_system_info() -> Result<SystemInfoSnapshot, String> {
    spawn_blocking(read_system_info)
        .await
        .map_err(|e| format!("System info task failed: {e}"))
}

#[tauri::command]
async fn cmd_set_profile(
    profile: String,
    state: State<'_, AppState>,
    app: AppHandle,
) -> Result<String, String> {
    let is_manual = profile == "manual";
    let hw_target = if is_manual {
        "performance".to_string()
    } else {
        profile.clone()
    };

    let applied_hw = spawn_blocking(move || match send_request(&DaemonRequest::SetProfile { profile: hw_target }) {
        Ok(DaemonResponse::Profile(p)) => Ok(p),
        Ok(_) => Err("Unexpected daemon response".into()),
        Err(e) => Err(e),
    })
    .await
    .map_err(|e| format!("Profile task failed: {e}"))??;

    let on_ac_now = spawn_blocking(is_on_ac).await.unwrap_or(true);

    let cfg_clone = {
        let mut cfg = state.config.lock().unwrap();
        cfg.manual_mode = is_manual;
        if cfg.ac_bat_auto {
            if on_ac_now {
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
    let ui_for_curve = ui_profile.clone();
    let _ = spawn_blocking(move || apply_saved_curve_via_daemon(&cfg_clone, &ui_for_curve)).await;
    let _ = app.emit("profile-changed", &ui_profile);
    Ok(ui_profile)
}

#[tauri::command]
async fn cmd_set_battery_limit(limit: u8) -> Result<u8, String> {
    spawn_blocking(move || match send_request(&DaemonRequest::SetBatteryLimit { limit }) {
        Ok(DaemonResponse::BatteryLimit(val)) => Ok(val),
        Ok(_) => Err("Unexpected daemon response".into()),
        Err(e) => Err(e),
    })
    .await
    .map_err(|e| format!("Battery limit task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_keyboard_brightness(
    level: u8,
    state: State<'_, AppState>,
) -> Result<u8, String> {
    let (applied, on_ac_now) = spawn_blocking(move || {
        let a = match send_request(&DaemonRequest::SetKeyboardBrightness { level }) {
            Ok(DaemonResponse::Brightness(val)) => Ok(val),
            Ok(_) => Err("Unexpected daemon response".to_string()),
            Err(e) => Err(e),
        }?;
        Ok::<(u8, bool), String>((a, is_on_ac()))
    })
    .await
    .map_err(|e| format!("Brightness task failed: {e}"))??;

    let mut cfg = state.config.lock().unwrap();
    if cfg.ac_bat_auto {
        if on_ac_now {
            cfg.ac_kbd_brightness = applied;
        } else {
            cfg.bat_kbd_brightness = applied;
        }
        let _ = save_config(&cfg);
    }
    Ok(applied)
}

#[tauri::command]
async fn cmd_set_keyboard_rgb(
    mode: u8,
    red: u8,
    green: u8,
    blue: u8,
    speed: u8,
    state: State<'_, AppState>,
) -> Result<KeyboardState, String> {
    spawn_blocking(move || {
        send_request(&DaemonRequest::SetKeyboardRgb {
            mode,
            red,
            green,
            blue,
            speed,
        })
        .map(|_| ())
    })
    .await
    .map_err(|e| format!("RGB task failed: {e}"))??;

    let (m, sp, rgb, st_arr) = {
        let mut cfg = state.config.lock().unwrap();
        cfg.kbd_mode = mode.min(3);
        cfg.kbd_speed = speed.min(2);
        cfg.kbd_rgb = [red, green, blue];
        let _ = save_config(&cfg);
        (cfg.kbd_mode, cfg.kbd_speed, cfg.kbd_rgb, cfg.kbd_state)
    };

    spawn_blocking(move || read_keyboard_state(m, sp, rgb, st_arr))
        .await
        .map_err(|e| format!("Keyboard read failed: {e}"))
}

#[tauri::command]
async fn cmd_set_keyboard_state(
    boot: bool,
    awake: bool,
    sleep: bool,
    shutdown: bool,
    state: State<'_, AppState>,
) -> Result<KeyboardState, String> {
    spawn_blocking(move || {
        send_request(&DaemonRequest::SetKeyboardState {
            boot,
            awake,
            sleep,
            shutdown,
        })
        .map(|_| ())
    })
    .await
    .map_err(|e| format!("Keyboard state task failed: {e}"))??;

    let (m, sp, rgb, st_arr) = {
        let mut cfg = state.config.lock().unwrap();
        cfg.kbd_state = [boot, awake, sleep, shutdown];
        let _ = save_config(&cfg);
        (cfg.kbd_mode, cfg.kbd_speed, cfg.kbd_rgb, cfg.kbd_state)
    };

    spawn_blocking(move || read_keyboard_state(m, sp, rgb, st_arr))
        .await
        .map_err(|e| format!("Keyboard read failed: {e}"))
}

#[tauri::command]
async fn cmd_set_gpu_mode(mode: String, state: State<'_, AppState>) -> Result<GpuState, String> {
    let (gpu_state, opt_flag) = spawn_blocking(move || {
        match send_request(&DaemonRequest::SetGpuMode { mode }) {
            Ok(DaemonResponse::Gpu { state, optimized }) => Ok((state, optimized)),
            Ok(_) => Err("Unexpected daemon response".to_string()),
            Err(e) => Err(e),
        }
    })
    .await
    .map_err(|e| format!("GPU mode task failed: {e}"))??;

    let mut cfg = state.config.lock().unwrap();
    cfg.gpu_optimized = opt_flag;
    let _ = save_config(&cfg);
    Ok(gpu_state)
}

#[tauri::command]
async fn cmd_cancel_pending_gpu(state: State<'_, AppState>) -> Result<GpuState, String> {
    let opt_cur = state.config.lock().unwrap().gpu_optimized;
    let gpu_state = spawn_blocking(move || {
        match send_request(&DaemonRequest::CancelPendingGpu {
            gpu_optimized: opt_cur,
        }) {
            Ok(DaemonResponse::Gpu { state, .. }) => Ok(state),
            Ok(_) => Err("Unexpected daemon response".to_string()),
            Err(e) => Err(e),
        }
    })
    .await
    .map_err(|e| format!("GPU cancel task failed: {e}"))??;

    if gpu_state.current_mode == "ultimate" {
        let mut cfg = state.config.lock().unwrap();
        if cfg.gpu_optimized {
            cfg.gpu_optimized = false;
            let _ = save_config(&cfg);
        }
    }
    Ok(gpu_state)
}

#[tauri::command]
async fn cmd_reboot_system() -> Result<(), String> {
    spawn_blocking(|| send_request(&DaemonRequest::RebootSystem).map(|_| ()))
        .await
        .map_err(|e| format!("Reboot task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_panel_overdrive(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || {
        match send_request(&DaemonRequest::SetPanelOverdrive { enabled }) {
            Ok(DaemonResponse::BoolVal(v)) => Ok(v),
            Ok(_) => Err("Unexpected daemon response".to_string()),
            Err(e) => Err(e),
        }
    })
    .await
    .map_err(|e| format!("Panel overdrive task failed: {e}"))?
}

#[tauri::command]
async fn cmd_apply_power_limits(
    pl1_spl: Option<u32>,
    pl2_sppt: Option<u32>,
    pl3_fppt: Option<u32>,
    nv_dynamic_boost: Option<u32>,
    nv_temp_target: Option<u32>,
) -> Result<PowerLimitsState, String> {
    spawn_blocking(move || {
        match send_request(&DaemonRequest::SetPowerLimits {
            pl1_spl,
            pl2_sppt,
            pl3_fppt,
            nv_dynamic_boost,
            nv_temp_target,
        }) {
            Ok(DaemonResponse::PowerLimits(st)) => Ok(st),
            Ok(_) => Err("Unexpected daemon response".to_string()),
            Err(e) => Err(e),
        }
    })
    .await
    .map_err(|e| format!("Power limits task failed: {e}"))?
}

#[tauri::command]
async fn cmd_reset_power_limits() -> Result<PowerLimitsState, String> {
    spawn_blocking(|| match send_request(&DaemonRequest::ResetPowerLimits) {
        Ok(DaemonResponse::PowerLimits(st)) => Ok(st),
        Ok(_) => Err("Unexpected daemon response".to_string()),
        Err(e) => Err(e),
    })
    .await
    .map_err(|e| format!("Power reset task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_cpu_boost(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || match send_request(&DaemonRequest::SetCpuBoost { enabled }) {
        Ok(DaemonResponse::BoolVal(v)) => Ok(v),
        Ok(_) => Err("Unexpected daemon response".to_string()),
        Err(e) => Err(e),
    })
    .await
    .map_err(|e| format!("CPU boost task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_boot_sound(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || match send_request(&DaemonRequest::SetBootSound { enabled }) {
        Ok(DaemonResponse::BoolVal(v)) => Ok(v),
        Ok(_) => Err("Unexpected daemon response".to_string()),
        Err(e) => Err(e),
    })
    .await
    .map_err(|e| format!("Boot sound task failed: {e}"))?
}

#[tauri::command]
async fn cmd_apply_fan_curves(
    profile: String,
    label: Option<String>,
    cpu_points: Option<Vec<FanPoint>>,
    gpu_points: Option<Vec<FanPoint>>,
    mid_points: Option<Vec<FanPoint>>,
    state: State<'_, AppState>,
) -> Result<FanCurveState, String> {
    let prof_req = profile.clone();
    let result = spawn_blocking(move || {
        match send_request(&DaemonRequest::ApplyFanCurve {
            profile: prof_req,
            cpu_points,
            gpu_points,
            mid_points,
        }) {
            Ok(DaemonResponse::FanCurve(fc)) => Ok(fc),
            Ok(_) => Err("Unexpected daemon response".to_string()),
            Err(e) => Err(e),
        }
    })
    .await
    .map_err(|e| format!("Fan curve task failed: {e}"))??;

    let mut cfg = state.config.lock().unwrap();
    cfg.manual_mode = profile == "manual";
    cfg.saved_fan_curves.insert(
        profile,
        ProfileFanCurveRecord {
            enabled: true,
            label,
            cpu: result.cpu_points.clone(),
            gpu: result.gpu_points.clone(),
            mid: result.mid_points.clone(),
        },
    );
    let _ = save_config(&cfg);
    Ok(result)
}

#[tauri::command]
async fn cmd_reset_fan_curves(
    profile: String,
    state: State<'_, AppState>,
) -> Result<FanCurveState, String> {
    let result = spawn_blocking(|| match send_request(&DaemonRequest::ResetFanCurve) {
        Ok(DaemonResponse::FanCurve(fc)) => Ok(fc),
        Ok(_) => Err("Unexpected daemon response".to_string()),
        Err(e) => Err(e),
    })
    .await
    .map_err(|e| format!("Fan reset task failed: {e}"))??;

    let (def_cpu, def_gpu) = default_curves_for_profile(&profile);
    let mut cfg = state.config.lock().unwrap();
    cfg.saved_fan_curves.insert(
        profile.clone(),
        ProfileFanCurveRecord {
            enabled: false,
            label: None,
            cpu: def_cpu.clone(),
            gpu: def_gpu,
            mid: def_cpu,
        },
    );
    if profile == "manual" {
        cfg.manual_mode = false;
    }
    let _ = save_config(&cfg);
    Ok(result)
}

#[tauri::command]
async fn cmd_update_config(
    theme: Option<String>,
    bg_style: Option<String>,
    language: Option<String>,
    osd_mode: Option<String>,
    osd_kbd_brightness: Option<bool>,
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
    if let Some(om) = osd_mode {
        cfg.osd_mode = om;
    }
    if let Some(okb) = osd_kbd_brightness {
        cfg.osd_kbd_brightness = okb;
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

#[tauri::command]
async fn cmd_test_osd(state: State<'_, AppState>) -> Result<(), String> {
    let cfg = state.config.lock().unwrap().clone();
    spawn_blocking(move || {
        let lang = if cfg.language == "auto" {
            detect_system_locale()
        } else {
            cfg.language.clone()
        };
        let prof = get_active_profile();
        let (title, val) = osd::localized_profile_osd(&lang, &prof);
        osd::show_osd(&cfg, title, val, &prof, None);
    })
    .await
    .map_err(|e| format!("OSD test failed: {e}"))
}

#[tauri::command]
async fn cmd_set_autostart(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || set_autostart_file(enabled))
        .await
        .map_err(|e| format!("Autostart task failed: {e}"))?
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
                let target = event.id.as_ref().trim_start_matches("tray_").to_string();
                let app_h = app.clone();
                std::thread::spawn(move || {
                    if let Ok(DaemonResponse::Profile(applied)) =
                        send_request(&DaemonRequest::SetProfile { profile: target })
                    {
                        if let Some(st) = app_h.try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.manual_mode = false;
                            let _ = save_config(&cfg);
                            apply_saved_curve_via_daemon(&cfg, &applied);
                        }
                        let _ = app_h.emit("profile-changed", &applied);
                    }
                });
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

fn cycle_profile_via_daemon() -> Option<String> {
    let next = match get_active_profile().as_str() {
        "quiet" => "balanced",
        "balanced" => "performance",
        _ => "quiet",
    };
    if let Ok(DaemonResponse::Profile(applied)) = send_request(&DaemonRequest::SetProfile {
        profile: next.to_string(),
    }) {
        Some(applied)
    } else {
        None
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let args: Vec<String> = std::env::args().collect();

    if args.iter().any(|a| a == "--cycle-profile-once") {
        let _ = cycle_profile_via_daemon();
        return;
    }

    let initial_config = load_config();
    let initial_win_state = initial_config.window_state.clone();

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            if argv.iter().any(|a| a == "--cycle-profile") {
                let app_h = app.clone();
                std::thread::spawn(move || {
                    if let Some(next) = cycle_profile_via_daemon() {
                        if let Some(st) = app_h.try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.manual_mode = false;
                            let _ = save_config(&cfg);
                            apply_saved_curve_via_daemon(&cfg, &next);
                        }
                        let _ = app_h.emit("profile-changed", &next);
                    }
                });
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
        .setup(move |app| {
            let start_minimized = std::env::args().any(|a| a == "--minimized" || a == "--tray");
            if let Some(win) = app.get_webview_window("main") {
                if start_minimized {
                    let _ = win.hide();
                } else if let Some(ws) = &initial_win_state {
                    if ws.width >= 960 && ws.height >= 620 {
                        let _ = win.set_size(PhysicalSize::new(ws.width, ws.height));
                    }
                    let _ = win.set_position(PhysicalPosition::new(ws.x, ws.y));
                    if ws.maximized {
                        let _ = win.maximize();
                    }
                } else {
                    let _ = win.maximize();
                }
            }

            if let Err(err) = setup_tray(app.handle()) {
                eprintln!("Tray icon setup warning: {err}");
            }

            // Subscribe to real-time hardware hotkey & AC events pushed by root `vaned`
            let app_handle = app.handle().clone();
            spawn_event_subscriber(move |evt| match evt {
                DaemonEvent::ToggleWindow => toggle_main_window(&app_handle),
                DaemonEvent::ProfileChanged(prof) => {
                    if let Some(st) = app_handle.try_state::<AppState>() {
                        let cfg_clone = {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.manual_mode = false;
                            let _ = save_config(&cfg);
                            cfg.clone()
                        };
                        apply_saved_curve_via_daemon(&cfg_clone, &prof);
                        let lang = if cfg_clone.language == "auto" {
                            detect_system_locale()
                        } else {
                            cfg_clone.language.clone()
                        };
                        let (title, val) = osd::localized_profile_osd(&lang, &prof);
                        osd::show_osd(&cfg_clone, title, val, &prof, None);
                    }
                    let _ = app_handle.emit("profile-changed", &prof);
                }
                DaemonEvent::KeyboardBrightnessChanged(lvl) => {
                    if let Some(st) = app_handle.try_state::<AppState>() {
                        let cfg = st.config.lock().unwrap().clone();
                        let kbd = read_keyboard_state(
                            cfg.kbd_mode,
                            cfg.kbd_speed,
                            cfg.kbd_rgb,
                            cfg.kbd_state,
                        );
                        // Avoid overlapping COSMIC/GNOME/KDE native keyboard OSD unless user opts in
                        if cfg.osd_kbd_brightness {
                            let lang = if cfg.language == "auto" {
                                detect_system_locale()
                            } else {
                                cfg.language.clone()
                            };
                            let (title, val) = osd::localized_kbd_osd(&lang, lvl);
                            osd::show_osd(&cfg, title, &val, "kbd", Some(lvl));
                        }
                        let _ = app_handle.emit("keyboard-changed", &kbd);
                    }
                }
                DaemonEvent::AuraModeCycleRequested => {
                    if let Some(st) = app_handle.try_state::<AppState>() {
                        let mut cfg = st.config.lock().unwrap();
                        let next_mode = (cfg.kbd_mode + 1) % 4;
                        if send_request(&DaemonRequest::SetKeyboardRgb {
                            mode: next_mode,
                            red: cfg.kbd_rgb[0],
                            green: cfg.kbd_rgb[1],
                            blue: cfg.kbd_rgb[2],
                            speed: cfg.kbd_speed,
                        })
                        .is_ok()
                        {
                            cfg.kbd_mode = next_mode;
                            let _ = save_config(&cfg);
                            let cfg_clone = cfg.clone();
                            drop(cfg);
                            let kbd = read_keyboard_state(
                                cfg_clone.kbd_mode,
                                cfg_clone.kbd_speed,
                                cfg_clone.kbd_rgb,
                                cfg_clone.kbd_state,
                            );
                            let lang = if cfg_clone.language == "auto" {
                                detect_system_locale()
                            } else {
                                cfg_clone.language.clone()
                            };
                            let (title, val) = osd::localized_aura_osd(&lang, next_mode);
                            osd::show_osd(&cfg_clone, title, val, "aura", None);
                            let _ = app_handle.emit("keyboard-changed", &kbd);
                        }
                    }
                }
                DaemonEvent::HotkeyPressed(payload) => {
                    let _ = app_handle.emit("hotkey-pressed", &payload);
                }
                DaemonEvent::AcStateChanged(now_ac) => {
                    if let Some(st) = app_handle.try_state::<AppState>() {
                        let cfg = st.config.lock().unwrap().clone();
                        if cfg.ac_bat_auto {
                            let target_prof = if now_ac {
                                &cfg.ac_profile
                            } else {
                                &cfg.bat_profile
                            };
                            let hw_prof = if target_prof == "manual" {
                                "performance"
                            } else {
                                target_prof.as_str()
                            };
                            if send_request(&DaemonRequest::SetProfile {
                                profile: hw_prof.to_string(),
                            })
                            .is_ok()
                            {
                                apply_saved_curve_via_daemon(&cfg, target_prof);
                                let _ = app_handle.emit("profile-changed", target_prof);
                            }
                            let target_kbd = if now_ac {
                                cfg.ac_kbd_brightness
                            } else {
                                cfg.bat_kbd_brightness
                            };
                            let _ = send_request(&DaemonRequest::SetKeyboardBrightness {
                                level: target_kbd,
                            });
                        }
                        if cfg.gpu_optimized {
                            if let Err(err) = send_request(&DaemonRequest::SetGpuMode {
                                mode: "optimized".into(),
                            }) {
                                if err.contains("ERR_GPU_BUSY") {
                                    let _ = app_handle.emit("gpu-busy-on-battery", true);
                                }
                            }
                        }
                    }
                    let _ = app_handle.emit("ac-state-changed", now_ac);
                }
                DaemonEvent::GpuBusyOnBattery => {
                    let _ = app_handle.emit("gpu-busy-on-battery", true);
                }
            });

            Ok(())
        })
        .on_window_event(|window, event| match event {
            WindowEvent::Resized(_) | WindowEvent::Moved(_) => {
                if let (Ok(size), Ok(pos), Ok(is_max)) = (
                    window.outer_size(),
                    window.outer_position(),
                    window.is_maximized(),
                ) {
                    if size.width >= 900 && size.height >= 580 {
                        if let Some(st) = window.app_handle().try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.window_state = Some(WindowState {
                                width: size.width,
                                height: size.height,
                                x: pos.x,
                                y: pos.y,
                                maximized: is_max,
                            });
                            let _ = save_config(&cfg);
                        }
                    }
                }
            }
            WindowEvent::CloseRequested { api, .. } => {
                if let (Ok(size), Ok(pos), Ok(is_max)) = (
                    window.outer_size(),
                    window.outer_position(),
                    window.is_maximized(),
                ) {
                    if size.width >= 900 && size.height >= 580 {
                        if let Some(st) = window.app_handle().try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.window_state = Some(WindowState {
                                width: size.width,
                                height: size.height,
                                x: pos.x,
                                y: pos.y,
                                maximized: is_max,
                            });
                            let _ = save_config(&cfg);
                        }
                    }
                }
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
            _ => {}
        })
        .invoke_handler(tauri::generate_handler![
            get_system_bootstrap,
            get_telemetry,
            cmd_get_system_info,
            cmd_set_profile,
            cmd_set_battery_limit,
            cmd_set_keyboard_brightness,
            cmd_set_keyboard_rgb,
            cmd_set_keyboard_state,
            cmd_set_gpu_mode,
            cmd_cancel_pending_gpu,
            cmd_reboot_system,
            cmd_set_panel_overdrive,
            cmd_apply_power_limits,
            cmd_reset_power_limits,
            cmd_set_cpu_boost,
            cmd_set_boot_sound,
            cmd_apply_fan_curves,
            cmd_reset_fan_curves,
            cmd_update_config,
            cmd_test_osd,
            cmd_set_autostart,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Vane");
}
