use std::fs::{self, Permissions};
use std::io::{BufRead, BufReader, Write};
use std::os::unix::fs::PermissionsExt;
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::Path;
use std::process::Command;
use std::sync::{Arc, Mutex};

use vane_lib::hardware::battery::{get_charge_limit, set_charge_limit};
use vane_lib::hardware::dmi::read_device_info;
use vane_lib::hardware::fan_curve::{
    apply_fan_curves, read_fan_curves, reset_fan_curves_to_factory,
};
use vane_lib::hardware::gpu::{
    apply_boot_gpu_mode_on_startup, cancel_pending_gpu_mode, read_gpu_state, set_gpu_mode,
    set_panel_overdrive,
};
use vane_lib::hardware::hotkeys::{
    probe_hotkey_status, spawn_daemon_hotkey_listeners, HotkeyListenerStatus,
};
use vane_lib::hardware::keyboard::{
    read_keyboard_state, set_brightness, set_rgb_mode, set_rgb_state,
};
use vane_lib::hardware::power_limits::{
    apply_power_limits, read_power_limits, reset_power_limits_to_defaults, set_boot_sound,
    set_cpu_boost,
};
use vane_lib::hardware::profiles::{get_active_profile, set_active_profile};
use vane_lib::hardware::sensors::read_telemetry;
use vane_lib::hardware::system_info::read_system_info;
use vane_lib::hardware::detect_capabilities;
use vane_lib::ipc::{DaemonEvent, DaemonRequest, DaemonResponse, HardwareSnapshot, SOCKET_PATH};

type Subscribers = Arc<Mutex<Vec<UnixStream>>>;

fn broadcast_event(subs: &Subscribers, evt: DaemonEvent) {
    let Ok(mut payload) = serde_json::to_string(&evt) else {
        return;
    };
    payload.push('\n');
    let bytes = payload.as_bytes();

    if let Ok(mut list) = subs.lock() {
        list.retain_mut(|stream| stream.write_all(bytes).and_then(|_| stream.flush()).is_ok());
    }
}

fn handle_request(
    req: DaemonRequest,
    hk_status: &Arc<Mutex<HotkeyListenerStatus>>,
    gpu_lock: &Arc<Mutex<()>>,
) -> DaemonResponse {
    match req {
        DaemonRequest::Ping => DaemonResponse::Pong,
        DaemonRequest::Subscribe => DaemonResponse::Ok,
        DaemonRequest::GetHardwareSnapshot {
            gpu_optimized,
            kbd_mode,
            kbd_speed,
            kbd_rgb,
            kbd_state,
        } => {
            let snap = HardwareSnapshot {
                device: read_device_info(),
                capabilities: detect_capabilities(),
                hotkey_listener: hk_status.lock().unwrap().clone(),
                profile: get_active_profile(),
                battery_limit: get_charge_limit(),
                keyboard: read_keyboard_state(kbd_mode, kbd_speed, kbd_rgb, kbd_state),
                gpu: read_gpu_state(gpu_optimized),
                fan_curves: read_fan_curves(),
                power_limits: read_power_limits(),
                telemetry: read_telemetry(),
            };
            DaemonResponse::HardwareSnapshot(snap)
        }
        DaemonRequest::GetTelemetry => DaemonResponse::Telemetry(read_telemetry()),
        DaemonRequest::GetGpuState => DaemonResponse::Gpu {
            state: read_gpu_state(false),
            optimized: false,
        },
        DaemonRequest::GetSystemInfo => DaemonResponse::SystemInfo(read_system_info()),
        DaemonRequest::GetPowerLimits => DaemonResponse::PowerLimits(read_power_limits()),
        DaemonRequest::GetHotkeyStatus => {
            DaemonResponse::HotkeyStatus(hk_status.lock().unwrap().clone())
        }
        DaemonRequest::SetProfile { profile } => match set_active_profile(&profile) {
            Ok(p) => DaemonResponse::Profile(p),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetGpuMode { mode } => {
            let _guard = gpu_lock.lock().unwrap();
            match set_gpu_mode(&mode) {
                Ok((state, optimized)) => DaemonResponse::Gpu { state, optimized },
                Err(e) => DaemonResponse::Error(e),
            }
        }
        DaemonRequest::CancelPendingGpu { gpu_optimized } => {
            let _guard = gpu_lock.lock().unwrap();
            match cancel_pending_gpu_mode(gpu_optimized) {
                Ok(state) => DaemonResponse::Gpu {
                    state,
                    optimized: gpu_optimized,
                },
                Err(e) => DaemonResponse::Error(e),
            }
        }
        DaemonRequest::SetBatteryLimit { limit } => match set_charge_limit(limit) {
            Ok(val) => DaemonResponse::BatteryLimit(val),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::ApplyFanCurve {
            profile,
            cpu_points,
            gpu_points,
            mid_points,
        } => {
            let hw_target = if profile == "manual" {
                "performance"
            } else {
                profile.as_str()
            };
            if get_active_profile() != hw_target {
                if let Err(e) = set_active_profile(hw_target) {
                    return DaemonResponse::Error(e);
                }
            }
            match apply_fan_curves(
                cpu_points.as_deref(),
                gpu_points.as_deref(),
                mid_points.as_deref(),
            ) {
                Ok(fc) => DaemonResponse::FanCurve(fc),
                Err(e) => DaemonResponse::Error(e),
            }
        }
        DaemonRequest::ResetFanCurve => match reset_fan_curves_to_factory() {
            Ok(fc) => DaemonResponse::FanCurve(fc),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetPowerLimits {
            pl1_spl,
            pl2_sppt,
            pl3_fppt,
            nv_dynamic_boost,
            nv_temp_target,
        } => match apply_power_limits(pl1_spl, pl2_sppt, pl3_fppt, nv_dynamic_boost, nv_temp_target)
        {
            Ok(st) => DaemonResponse::PowerLimits(st),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::ResetPowerLimits => match reset_power_limits_to_defaults() {
            Ok(st) => DaemonResponse::PowerLimits(st),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetKeyboardBrightness { level } => match set_brightness(level) {
            Ok(val) => DaemonResponse::Brightness(val),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetKeyboardRgb {
            mode,
            red,
            green,
            blue,
            speed,
        } => match set_rgb_mode(mode, red, green, blue, speed) {
            Ok(()) => DaemonResponse::Ok,
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetKeyboardState {
            boot,
            awake,
            sleep,
            shutdown,
        } => match set_rgb_state(boot, awake, sleep, shutdown) {
            Ok(()) => DaemonResponse::Ok,
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetPanelOverdrive { enabled } => match set_panel_overdrive(enabled) {
            Ok(val) => DaemonResponse::BoolVal(val),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetCpuBoost { enabled } => match set_cpu_boost(enabled) {
            Ok(val) => DaemonResponse::BoolVal(val),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::SetBootSound { enabled } => match set_boot_sound(enabled) {
            Ok(val) => DaemonResponse::BoolVal(val),
            Err(e) => DaemonResponse::Error(e),
        },
        DaemonRequest::RebootSystem => match Command::new("systemctl").arg("reboot").spawn() {
            Ok(_) => DaemonResponse::Ok,
            Err(e) => DaemonResponse::Error(format!("Failed to trigger reboot: {e}")),
        },
    }
}

fn handle_client(
    stream: UnixStream,
    subs: Subscribers,
    hk_status: Arc<Mutex<HotkeyListenerStatus>>,
    gpu_lock: Arc<Mutex<()>>,
) {
    let Ok(write_stream) = stream.try_clone() else {
        return;
    };
    let mut reader = BufReader::new(stream);
    let mut line = String::new();

    if reader.read_line(&mut line).is_err() || line.trim().is_empty() {
        return;
    }

    let req: DaemonRequest = match serde_json::from_str(&line) {
        Ok(r) => r,
        Err(e) => {
            let mut ws = write_stream;
            let resp = DaemonResponse::Error(format!("Invalid request: {e}"));
            if let Ok(mut s) = serde_json::to_string(&resp) {
                s.push('\n');
                let _ = ws.write_all(s.as_bytes());
            }
            return;
        }
    };

    if matches!(req, DaemonRequest::Subscribe) {
        if let Ok(mut list) = subs.lock() {
            list.push(write_stream);
        }
        return;
    }

    let resp = handle_request(req, &hk_status, &gpu_lock);
    let mut ws = write_stream;
    if let Ok(mut s) = serde_json::to_string(&resp) {
        s.push('\n');
        let _ = ws.write_all(s.as_bytes());
        let _ = ws.flush();
    }
}

fn main() {
    // Apply any queued boot-time GPU mode (Eco/Standard) before display-manager starts
    apply_boot_gpu_mode_on_startup();

    let sock_path = Path::new(SOCKET_PATH);
    if sock_path.exists() {
        let _ = fs::remove_file(sock_path);
    }

    let listener = UnixListener::bind(sock_path).unwrap_or_else(|e| {
        eprintln!("vaned: failed to bind {}: {}", SOCKET_PATH, e);
        std::process::exit(1);
    });

    // Allow local desktop users to connect to the strict whitelisted RPC socket
    if let Err(e) = fs::set_permissions(sock_path, Permissions::from_mode(0o666)) {
        eprintln!("vaned: failed to chmod {}: {}", SOCKET_PATH, e);
    }

    let subscribers: Subscribers = Arc::new(Mutex::new(Vec::new()));
    let hk_status = Arc::new(Mutex::new(probe_hotkey_status()));
    let gpu_lock = Arc::new(Mutex::new(()));

    let subs_for_hk = Arc::clone(&subscribers);
    let broadcast_fn = Arc::new(move |evt: DaemonEvent| {
        broadcast_event(&subs_for_hk, evt);
    });

    spawn_daemon_hotkey_listeners(Arc::clone(&hk_status), broadcast_fn);

    eprintln!("vaned: listening on {}", SOCKET_PATH);

    for incoming in listener.incoming() {
        match incoming {
            Ok(stream) => {
                let subs_clone = Arc::clone(&subscribers);
                let hk_clone = Arc::clone(&hk_status);
                let gpu_clone = Arc::clone(&gpu_lock);
                std::thread::spawn(move || handle_client(stream, subs_clone, hk_clone, gpu_clone));
            }
            Err(e) => {
                eprintln!("vaned: accept error: {e}");
            }
        }
    }
}
