pub mod config;
pub mod hardware;

use config::{load_config, save_config, AppConfig, ProfileFanCurveRecord};
use hardware::battery::{get_charge_limit, set_charge_limit};
use hardware::dmi::{read_device_info, DeviceInfo};
use hardware::fan_curve::{
    apply_fan_curves, read_fan_curves, reset_fan_curves_to_factory, FanCurveState, FanPoint,
};
use hardware::gpu::{
    cancel_pending_gpu_mode, read_gpu_state, set_gpu_mode, set_panel_overdrive, GpuState,
};
use hardware::hotkeys::{probe_hotkey_status, spawn_hotkey_listener, HotkeyListenerStatus};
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
use std::fs;
use std::path::PathBuf;
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::async_runtime::spawn_blocking;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, State, WindowEvent};

pub struct AppState {
    pub config: Mutex<AppConfig>,
    pub hotkey_status: Arc<Mutex<HotkeyListenerStatus>>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SystemBootstrap {
    pub device: DeviceInfo,
    pub capabilities: HardwareCapabilities,
    pub permissions: PermissionStatus,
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
        .unwrap_or_else(|| "vane".to_string())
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
        let icon = dirs::data_local_dir()
            .map(|d| d.join("icons/hicolor/256x256/apps/vane.png"))
            .filter(|p| p.exists())
            .map(|p| p.to_string_lossy().to_string())
            .unwrap_or_else(|| "vane".into());

        let content = format!(
            "[Desktop Entry]\n\
             Type=Application\n\
             Name=Vane\n\
             Comment=ASUS Linux Hardware Control Center (Background Tray & Hotkeys)\n\
             Exec={exe} --minimized\n\
             Icon={icon}\n\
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
async fn get_system_bootstrap(state: State<'_, AppState>) -> Result<SystemBootstrap, String> {
    let mut cfg = state.config.lock().unwrap().clone();
    let hk_status = state.hotkey_status.lock().unwrap().clone();

    let (boot, clear_pending) = spawn_blocking(move || {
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
        let gpu = read_gpu_state(cfg.gpu_optimized, cfg.pending_gpu_mode.as_deref());
        let clear_pending = !gpu.pending_reboot && cfg.pending_gpu_mode.is_some();
        if clear_pending {
            cfg.pending_gpu_mode = None;
        }
        let fan_curves = read_fan_curves();
        let power_limits = read_power_limits();
        let telemetry = read_telemetry();
        let autostart_enabled = is_autostart_enabled();

        (
            SystemBootstrap {
                device,
                capabilities,
                permissions,
                hotkey_listener: hk_status,
                shortcuts,
                config: cfg,
                autostart_enabled,
                system_locale: detect_system_locale(),
                profile,
                battery_limit,
                keyboard,
                gpu,
                fan_curves,
                power_limits,
                telemetry,
            },
            clear_pending,
        )
    })
    .await
    .map_err(|e| format!("Bootstrap task failed: {e}"))?;

    if clear_pending {
        if let Ok(mut guard) = state.config.lock() {
            guard.pending_gpu_mode = None;
            let _ = save_config(&guard);
        }
    }

    Ok(boot)
}

#[tauri::command]
async fn get_telemetry() -> Result<TelemetrySnapshot, String> {
    spawn_blocking(read_telemetry)
        .await
        .map_err(|e| format!("Telemetry task failed: {e}"))
}

#[tauri::command]
async fn cmd_check_permissions() -> Result<PermissionStatus, String> {
    spawn_blocking(check_permissions)
        .await
        .map_err(|e| format!("Permissions check failed: {e}"))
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

    let applied_hw = spawn_blocking(move || set_active_profile(&hw_target))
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
    let _ = spawn_blocking(move || apply_saved_curve_for_profile(&cfg_clone, &ui_for_curve)).await;
    let _ = app.emit("profile-changed", &ui_profile);
    Ok(ui_profile)
}

#[tauri::command]
async fn cmd_set_battery_limit(limit: u8) -> Result<u8, String> {
    spawn_blocking(move || set_charge_limit(limit))
        .await
        .map_err(|e| format!("Battery limit task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_keyboard_brightness(
    level: u8,
    state: State<'_, AppState>,
) -> Result<u8, String> {
    let (applied, on_ac_now) = spawn_blocking(move || {
        let a = set_brightness(level)?;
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
    spawn_blocking(move || set_rgb_mode(mode, red, green, blue, speed))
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
    spawn_blocking(move || set_rgb_state(boot, awake, sleep, shutdown))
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
    let opt_cur = state.config.lock().unwrap().gpu_optimized;
    let (gpu_state, opt_flag, pending_mode) =
        spawn_blocking(move || set_gpu_mode(&mode, opt_cur))
            .await
            .map_err(|e| format!("GPU mode task failed: {e}"))??;

    let mut cfg = state.config.lock().unwrap();
    cfg.gpu_optimized = opt_flag;
    cfg.pending_gpu_mode = pending_mode;
    let _ = save_config(&cfg);
    Ok(gpu_state)
}

#[tauri::command]
async fn cmd_cancel_pending_gpu(state: State<'_, AppState>) -> Result<GpuState, String> {
    let opt_cur = state.config.lock().unwrap().gpu_optimized;
    let gpu_state = spawn_blocking(move || cancel_pending_gpu_mode(opt_cur))
        .await
        .map_err(|e| format!("GPU cancel task failed: {e}"))??;

    let mut cfg = state.config.lock().unwrap();
    cfg.pending_gpu_mode = None;
    let _ = save_config(&cfg);
    Ok(gpu_state)
}

#[tauri::command]
async fn cmd_reboot_system() -> Result<(), String> {
    spawn_blocking(|| {
        Command::new("systemctl")
            .arg("reboot")
            .spawn()
            .map_err(|e| format!("Failed to trigger system reboot: {e}"))?;
        Ok(())
    })
    .await
    .map_err(|e| format!("Reboot task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_panel_overdrive(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || set_panel_overdrive(enabled))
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
        apply_power_limits(pl1_spl, pl2_sppt, pl3_fppt, nv_dynamic_boost, nv_temp_target)
    })
    .await
    .map_err(|e| format!("Power limits task failed: {e}"))?
}

#[tauri::command]
async fn cmd_reset_power_limits() -> Result<PowerLimitsState, String> {
    spawn_blocking(reset_power_limits_to_defaults)
        .await
        .map_err(|e| format!("Power reset task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_cpu_boost(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || set_cpu_boost(enabled))
        .await
        .map_err(|e| format!("CPU boost task failed: {e}"))?
}

#[tauri::command]
async fn cmd_set_boot_sound(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || set_boot_sound(enabled))
        .await
        .map_err(|e| format!("Boot sound task failed: {e}"))?
}

#[tauri::command]
async fn cmd_apply_fan_curves(
    profile: String,
    label: Option<String>,
    cpu_points: Option<Vec<FanPoint>>,
    gpu_points: Option<Vec<FanPoint>>,
    state: State<'_, AppState>,
) -> Result<FanCurveState, String> {
    let prof_for_hw = profile.clone();
    let result = spawn_blocking(move || {
        let hw_target = if prof_for_hw == "manual" {
            "performance"
        } else {
            prof_for_hw.as_str()
        };
        if get_active_profile() != hw_target {
            set_active_profile(hw_target)?;
        }
        apply_fan_curves(cpu_points.as_deref(), gpu_points.as_deref())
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
    let result = spawn_blocking(reset_fan_curves_to_factory)
        .await
        .map_err(|e| format!("Fan reset task failed: {e}"))??;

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
async fn cmd_update_config(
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

#[tauri::command]
async fn cmd_set_autostart(enabled: bool) -> Result<bool, String> {
    spawn_blocking(move || set_autostart_file(enabled))
        .await
        .map_err(|e| format!("Autostart task failed: {e}"))?
}

#[tauri::command]
async fn cmd_install_udev_rules() -> Result<PermissionStatus, String> {
    spawn_blocking(|| {
        // Locate scripts/install-udev.sh relative to binary or project path
        let script_candidates = [
            std::env::current_exe()
                .ok()
                .and_then(|p| p.parent()?.parent()?.parent()?.parent().map(|r| r.join("scripts/install-udev.sh"))),
            Some(PathBuf::from("/home/hyenra/Projects/Vane/scripts/install-udev.sh")),
        ];

        let script_path = script_candidates
            .into_iter()
            .flatten()
            .find(|p| p.exists())
            .ok_or_else(|| "scripts/install-udev.sh not found".to_string())?;

        let out = Command::new("pkexec")
            .arg("bash")
            .arg(&script_path)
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
    })
    .await
    .map_err(|e| format!("udev install task failed: {e}"))?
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
                    let _ = set_gpu_mode("optimized", true);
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
                let target = event.id.as_ref().trim_start_matches("tray_").to_string();
                let app_h = app.clone();
                std::thread::spawn(move || {
                    if let Ok(applied) = set_active_profile(&target) {
                        if let Some(st) = app_h.try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.manual_mode = false;
                            let _ = save_config(&cfg);
                            apply_saved_curve_for_profile(&cfg, &applied);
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let args: Vec<String> = std::env::args().collect();

    if args.iter().any(|a| a == "--cycle-profile-once") {
        let _ = cycle_profile();
        return;
    }

    let initial_config = load_config();
    let hotkey_status = Arc::new(Mutex::new(probe_hotkey_status()));
    let hotkey_status_for_thread = Arc::clone(&hotkey_status);

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            if argv.iter().any(|a| a == "--cycle-profile") {
                let app_h = app.clone();
                std::thread::spawn(move || {
                    if let Ok(next) = cycle_profile() {
                        if let Some(st) = app_h.try_state::<AppState>() {
                            let mut cfg = st.config.lock().unwrap();
                            cfg.manual_mode = false;
                            let _ = save_config(&cfg);
                            apply_saved_curve_for_profile(&cfg, &next);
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
            hotkey_status,
        })
        .setup(move |app| {
            if std::env::args().any(|a| a == "--minimized" || a == "--tray") {
                if let Some(win) = app.get_webview_window("main") {
                    let _ = win.hide();
                }
            }
            if let Err(err) = setup_tray(app.handle()) {
                eprintln!("Tray icon setup warning: {err}");
            }
            spawn_ac_watcher(app.handle().clone());
            spawn_hotkey_listener(
                app.handle().clone(),
                hotkey_status_for_thread,
                apply_saved_curve_for_profile,
                toggle_main_window,
            );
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
            cmd_set_autostart,
            cmd_install_udev_rules,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Vane");
}
