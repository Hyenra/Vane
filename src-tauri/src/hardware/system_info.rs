use super::read_trimmed;
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::fs;
use std::path::Path;
use std::process::Command;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SystemInfoSnapshot {
    // Device & BIOS
    pub product_name: String,
    pub board_name: String,
    pub bios_version: String,
    pub bios_date: String,
    // CPU
    pub cpu_full_name: String,
    pub cpu_short_name: String,
    pub cpu_cores: u32,
    pub cpu_threads: u32,
    pub cpu_freq_mhz: u32,
    pub cpu_max_freq_mhz: u32,
    pub cpu_arch: String,
    // GPUs & Display
    pub igpu_name: Option<String>,
    pub dgpu_name: Option<String>,
    pub igpu_driver: Option<String>,
    pub dgpu_driver: Option<String>,
    pub display_resolution: Option<String>,
    // Memory & Storage
    pub ram_total_gb: f32,
    pub ram_used_gb: f32,
    pub swap_total_gb: f32,
    pub swap_used_gb: f32,
    pub root_disk_total_gb: f32,
    pub root_disk_used_gb: f32,
    // Battery
    pub bat_model: Option<String>,
    pub bat_design_wh: Option<f32>,
    pub bat_full_wh: Option<f32>,
    pub bat_health_pct: Option<f32>,
    pub bat_cycles: Option<u32>,
    pub bat_voltage_v: Option<f32>,
    pub bat_status: String,
    // OS
    pub os_name: String,
    pub kernel_version: String,
    pub desktop_env: String,
    pub session_type: String,
    pub uptime_secs: u64,
}

pub fn clean_cpu_name(raw: &str) -> String {
    let mut s = raw.trim().to_string();
    for pat in [
        "AMD ",
        "Intel(R) Core(TM) ",
        "Intel(R) ",
        "(R)",
        "(TM)",
        " w/ Radeon Graphics",
        " with Radeon Graphics",
        " Processor",
        " CPU",
    ] {
        s = s.replace(pat, "");
    }
    if let Some(idx) = s.find(" @ ") {
        s.truncate(idx);
    }
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn extract_bracket_gpu_name(line: &str) -> Option<String> {
    // Example: "... NVIDIA Corporation AD107M [GeForce RTX 4050 Max-Q / Mobile] [10de:28e1]"
    // Example: "... Advanced Micro Devices, Inc. [AMD/ATI] Rembrandt [Radeon 680M] [1002:1681]"
    let mut best: Option<String> = None;
    let mut start = 0usize;
    while let Some(open) = line[start..].find('[') {
        let abs_open = start + open + 1;
        if let Some(close) = line[abs_open..].find(']') {
            let chunk = line[abs_open..abs_open + close].trim();
            let is_pci_id = chunk.len() == 9 && chunk.as_bytes().get(4) == Some(&b':');
            let is_vendor_tag = chunk.eq_ignore_ascii_case("amd/ati") || chunk.len() <= 4;
            if !is_pci_id && !is_vendor_tag {
                best = Some(chunk.to_string());
            }
            start = abs_open + close + 1;
        } else {
            break;
        }
    }
    best.map(|mut s| {
        s = s
            .replace("GeForce ", "")
            .replace("Max-Q / Mobile", "Laptop")
            .replace("Mobile", "Laptop")
            .replace("Laptop GPU", "Laptop");
        s.split_whitespace().collect::<Vec<_>>().join(" ")
    })
}

pub fn read_gpu_names_and_drivers() -> (Option<String>, Option<String>, Option<String>, Option<String>) {
    let mut igpu_name: Option<String> = None;
    let mut dgpu_name: Option<String> = None;
    let mut igpu_driver: Option<String> = None;
    let mut dgpu_driver: Option<String> = None;

    // 1. Read drivers from /sys/bus/pci/devices
    if let Ok(entries) = fs::read_dir("/sys/bus/pci/devices") {
        for entry in entries.flatten() {
            let p = entry.path();
            let vendor = read_trimmed(&p.join("vendor")).unwrap_or_default().to_lowercase();
            let class = read_trimmed(&p.join("class")).unwrap_or_default().to_lowercase();
            if !(class.starts_with("0x0300") || class.starts_with("0x0302")) {
                continue;
            }
            let drv = fs::read_link(p.join("driver"))
                .ok()
                .and_then(|l| l.file_name().map(|n| n.to_string_lossy().to_string()));

            if vendor == "0x10de" {
                dgpu_driver = drv;
            } else if vendor == "0x1002" || vendor == "0x8086" {
                igpu_driver = drv;
            }
        }
    }

    // 2. Parse human-readable GPU models from lspci -nn
    if let Ok(out) = Command::new("lspci").arg("-nn").output() {
        if out.status.success() {
            let text = String::from_utf8_lossy(&out.stdout);
            for line in text.lines() {
                let low = line.to_lowercase();
                if !(low.contains("vga") || low.contains("3d controller") || low.contains("display controller")) {
                    continue;
                }
                if low.contains("[10de:") || low.contains("nvidia") {
                    dgpu_name = extract_bracket_gpu_name(line).or_else(|| Some("NVIDIA GPU".into()));
                } else if low.contains("[1002:") || low.contains("amd") || low.contains("radeon") {
                    let base = extract_bracket_gpu_name(line).unwrap_or_else(|| "AMD Radeon".into());
                    igpu_name = Some(if base.contains("iGPU") {
                        base
                    } else {
                        format!("{base} (iGPU)")
                    });
                } else if low.contains("[8086:") || low.contains("intel") {
                    let base = extract_bracket_gpu_name(line).unwrap_or_else(|| "Intel Graphics".into());
                    igpu_name = Some(format!("{base} (iGPU)"));
                }
            }
        }
    }

    (igpu_name, dgpu_name, igpu_driver, dgpu_driver)
}

pub fn read_cpu_short_name() -> String {
    if let Ok(raw) = fs::read_to_string("/proc/cpuinfo") {
        for line in raw.lines() {
            if let Some(rest) = line.strip_prefix("model name") {
                if let Some((_, val)) = rest.split_once(':') {
                    return clean_cpu_name(val);
                }
            }
        }
    }
    "CPU".into()
}

fn read_cpu_details() -> (String, String, u32, u32, u32, u32) {
    let mut full_name = String::from("Unknown CPU");
    let mut threads = 0u32;
    let mut core_ids = HashSet::new();
    let mut mhz_sum = 0.0f64;
    let mut mhz_cnt = 0u32;

    if let Ok(raw) = fs::read_to_string("/proc/cpuinfo") {
        for line in raw.lines() {
            if let Some((k, v)) = line.split_once(':') {
                let key = k.trim();
                let val = v.trim();
                match key {
                    "processor" => threads += 1,
                    "model name" if full_name == "Unknown CPU" => full_name = val.to_string(),
                    "core id" => {
                        core_ids.insert(val.to_string());
                    }
                    "cpu MHz" => {
                        if let Ok(f) = val.parse::<f64>() {
                            mhz_sum += f;
                            mhz_cnt += 1;
                        }
                    }
                    _ => {}
                }
            }
        }
    }

    let cores = if !core_ids.is_empty() {
        core_ids.len() as u32
    } else {
        (threads / 2).max(1)
    };
    let avg_mhz = if mhz_cnt > 0 {
        (mhz_sum / mhz_cnt as f64).round() as u32
    } else {
        0
    };
    let max_mhz = read_trimmed(Path::new("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq"))
        .and_then(|s| s.parse::<u32>().ok())
        .map(|khz| khz / 1000)
        .unwrap_or(avg_mhz);

    let short = clean_cpu_name(&full_name);
    (full_name, short, cores, threads.max(1), avg_mhz, max_mhz)
}

fn strip_ansi(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut chars = input.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\x1b' && chars.peek() == Some(&'[') {
            chars.next();
            for ch in chars.by_ref() {
                if ch.is_ascii_alphabetic() {
                    break;
                }
            }
        } else {
            out.push(c);
        }
    }
    out
}

fn is_resolution_token(tok: &str) -> bool {
    if let Some((w, h)) = tok.split_once('x') {
        !w.is_empty()
            && !h.is_empty()
            && w.chars().all(|c| c.is_ascii_digit())
            && h.chars().all(|c| c.is_ascii_digit())
    } else {
        false
    }
}

fn format_mode(res: &str, hz: f32) -> Option<String> {
    let rounded = hz.round() as u32;
    if (24..=540).contains(&rounded) {
        Some(format!("{res} @ {rounded}Hz"))
    } else {
        None
    }
}

fn parse_res_and_hz_line(raw_line: &str) -> Option<String> {
    let line = strip_ansi(raw_line);
    let toks: Vec<&str> = line.split_whitespace().collect();

    // Case A: joined "1920x1080@144.063" / "1:1920x1080@144*!" (hyprctl / kscreen-doctor)
    for tok in &toks {
        if let Some((res_part, hz_part)) = tok.split_once('@') {
            let res_after_colon = res_part.rsplit_once(':').map(|(_, r)| r).unwrap_or(res_part);
            let res = res_after_colon.trim_matches(|c: char| !c.is_ascii_alphanumeric());
            if is_resolution_token(res) {
                let hz_clean: String = hz_part
                    .chars()
                    .take_while(|c| c.is_ascii_digit() || *c == '.')
                    .collect();
                if let Ok(hz) = hz_clean.parse::<f32>() {
                    if let Some(m) = format_mode(res, hz) {
                        return Some(m);
                    }
                }
            }
        }
    }

    // Find standalone resolution token (e.g. "1920x1080" or "1920x1080,")
    let res = toks
        .iter()
        .map(|t| t.trim_matches(|c: char| !c.is_ascii_alphanumeric()))
        .find(|t| is_resolution_token(t))?;

    // Case B: "<hz> Hz" or "<hz>Hz" (cosmic-randr / wlr-randr)
    for (i, tok) in toks.iter().enumerate() {
        let low = tok.to_ascii_lowercase();
        if low == "hz" || low == "hz," {
            if i > 0 {
                let prev = toks[i - 1].trim_matches(|c: char| !c.is_ascii_digit() && c != '.');
                if let Ok(hz) = prev.parse::<f32>() {
                    if let Some(m) = format_mode(res, hz) {
                        return Some(m);
                    }
                }
            }
        } else if low.ends_with("hz") || low.ends_with("hz,") {
            let num = low.trim_end_matches(',').trim_end_matches("hz");
            if let Ok(hz) = num.parse::<f32>() {
                if let Some(m) = format_mode(res, hz) {
                    return Some(m);
                }
            }
        }
    }

    // Case C: xrandr "--current" active rate marked with '*' (e.g. "144.06*+")
    for tok in &toks {
        if tok.contains('*') {
            let num: String = tok
                .chars()
                .take_while(|c| c.is_ascii_digit() || *c == '.')
                .collect();
            if let Ok(hz) = num.parse::<f32>() {
                if let Some(m) = format_mode(res, hz) {
                    return Some(m);
                }
            }
        }
    }

    None
}

fn read_display_resolution() -> Option<String> {
    // 1. cosmic-randr list (COSMIC Wayland): "1920x1080 @ 144.063 Hz (current) (preferred)"
    if let Ok(out) = Command::new("cosmic-randr").arg("list").output() {
        if out.status.success() {
            let txt = String::from_utf8_lossy(&out.stdout);
            for line in txt.lines() {
                if line.contains("(current)") {
                    if let Some(mode) = parse_res_and_hz_line(line) {
                        return Some(mode);
                    }
                }
            }
        }
    }

    // 2. wlr-randr (wlroots Wayland): "1920x1080 px, 144.063004 Hz (preferred, current)"
    if let Ok(out) = Command::new("wlr-randr").output() {
        if out.status.success() {
            let txt = String::from_utf8_lossy(&out.stdout);
            for line in txt.lines() {
                if line.contains("current") {
                    if let Some(mode) = parse_res_and_hz_line(line) {
                        return Some(mode);
                    }
                }
            }
        }
    }

    // 3. kscreen-doctor -o (KDE Plasma Wayland): active mode token contains '*'
    if let Ok(out) = Command::new("kscreen-doctor").arg("-o").output() {
        if out.status.success() {
            let txt = String::from_utf8_lossy(&out.stdout);
            for line in txt.lines() {
                if line.contains('*') && line.contains('@') {
                    for tok in strip_ansi(line).split_whitespace() {
                        if tok.contains('*') && tok.contains('@') {
                            if let Some(mode) = parse_res_and_hz_line(tok) {
                                return Some(mode);
                            }
                        }
                    }
                }
            }
        }
    }

    // 4. hyprctl monitors (Hyprland): "1920x1080@144.06300 at 0x0"
    if let Ok(out) = Command::new("hyprctl").arg("monitors").output() {
        if out.status.success() {
            let txt = String::from_utf8_lossy(&out.stdout);
            for line in txt.lines() {
                if line.contains('@') && line.contains(" at ") {
                    if let Some(mode) = parse_res_and_hz_line(line) {
                        return Some(mode);
                    }
                }
            }
        }
    }

    // 5. xrandr --current (X11 / XWayland): active mode marked with '*'
    if let Ok(out) = Command::new("xrandr").arg("--current").output() {
        if out.status.success() {
            let txt = String::from_utf8_lossy(&out.stdout);
            for line in txt.lines() {
                if line.contains('*') {
                    if let Some(mode) = parse_res_and_hz_line(line) {
                        return Some(mode);
                    }
                }
            }
        }
    }

    // 6. Fallback: active connected DRM connector resolution only (never fabricate a wrong Hz)
    let entries = fs::read_dir("/sys/class/drm").ok()?;
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if !name.contains('-') {
            continue;
        }
        let p = entry.path();
        if read_trimmed(&p.join("status")).as_deref() == Some("connected")
            && read_trimmed(&p.join("enabled")).as_deref() != Some("disabled")
        {
            if let Some(mode_str) = fs::read_to_string(p.join("modes"))
                .ok()
                .and_then(|m| m.lines().next().map(|l| l.trim().to_string()))
                .filter(|s| !s.is_empty())
            {
                return Some(mode_str);
            }
        }
    }
    None
}

fn read_memory_info() -> (f32, f32, f32, f32) {
    let mut mem_total_kb = 0.0f64;
    let mut mem_avail_kb = 0.0f64;
    let mut swap_total_kb = 0.0f64;
    let mut swap_free_kb = 0.0f64;

    if let Ok(raw) = fs::read_to_string("/proc/meminfo") {
        for line in raw.lines() {
            let parts: Vec<&str> = line.split_whitespace().collect();
            if parts.len() < 2 {
                continue;
            }
            let val = parts[1].parse::<f64>().unwrap_or(0.0);
            match parts[0] {
                "MemTotal:" => mem_total_kb = val,
                "MemAvailable:" => mem_avail_kb = val,
                "SwapTotal:" => swap_total_kb = val,
                "SwapFree:" => swap_free_kb = val,
                _ => {}
            }
        }
    }

    let kb_to_gb = |kb: f64| ((kb / 1048576.0) * 10.0).round() as f32 / 10.0;
    let ram_total = kb_to_gb(mem_total_kb);
    let ram_used = kb_to_gb((mem_total_kb - mem_avail_kb).max(0.0));
    let swap_total = kb_to_gb(swap_total_kb);
    let swap_used = kb_to_gb((swap_total_kb - swap_free_kb).max(0.0));
    (ram_total, ram_used, swap_total, swap_used)
}

fn read_root_disk_gb() -> (f32, f32) {
    if let Ok(out) = Command::new("df").args(["-B1", "/"]).output() {
        if out.status.success() {
            let txt = String::from_utf8_lossy(&out.stdout);
            if let Some(line) = txt.lines().nth(1) {
                let cols: Vec<&str> = line.split_whitespace().collect();
                if cols.len() >= 4 {
                    let total_b = cols[1].parse::<f64>().unwrap_or(0.0);
                    let used_b = cols[2].parse::<f64>().unwrap_or(0.0);
                    let to_gb = |b: f64| ((b / 1_073_741_824.0) * 10.0).round() as f32 / 10.0;
                    return (to_gb(total_b), to_gb(used_b));
                }
            }
        }
    }
    (0.0, 0.0)
}

fn read_battery_details() -> (Option<String>, Option<f32>, Option<f32>, Option<f32>, Option<u32>, Option<f32>, String) {
    if let Ok(entries) = fs::read_dir("/sys/class/power_supply") {
        for entry in entries.flatten() {
            let p = entry.path();
            if read_trimmed(&p.join("type")).as_deref() != Some("Battery") {
                continue;
            }
            let model = read_trimmed(&p.join("model_name"));
            let status = read_trimmed(&p.join("status")).unwrap_or_else(|| "Unknown".into());
            let cycles = read_trimmed(&p.join("cycle_count")).and_then(|s| s.parse::<u32>().ok());
            let voltage_v = read_trimmed(&p.join("voltage_now"))
                .and_then(|s| s.parse::<f64>().ok())
                .map(|uv| ((uv / 1_000_000.0) * 100.0).round() as f32 / 100.0);

            let v_design_uv = read_trimmed(&p.join("voltage_min_design"))
                .or_else(|| read_trimmed(&p.join("voltage_now")))
                .and_then(|s| s.parse::<f64>().ok())
                .unwrap_or(15_400_000.0);

            let (design_wh, full_wh) = if let (Some(ed), Some(ef)) = (
                read_trimmed(&p.join("energy_full_design")).and_then(|s| s.parse::<f64>().ok()),
                read_trimmed(&p.join("energy_full")).and_then(|s| s.parse::<f64>().ok()),
            ) {
                (
                    Some(((ed / 1_000_000.0) * 10.0).round() as f32 / 10.0),
                    Some(((ef / 1_000_000.0) * 10.0).round() as f32 / 10.0),
                )
            } else if let (Some(cd), Some(cf)) = (
                read_trimmed(&p.join("charge_full_design")).and_then(|s| s.parse::<f64>().ok()),
                read_trimmed(&p.join("charge_full")).and_then(|s| s.parse::<f64>().ok()),
            ) {
                (
                    Some((((cd * v_design_uv) / 1e12) * 10.0).round() as f32 / 10.0),
                    Some((((cf * v_design_uv) / 1e12) * 10.0).round() as f32 / 10.0),
                )
            } else {
                (None, None)
            };

            let health_pct = match (full_wh, design_wh) {
                (Some(f), Some(d)) if d > 0.0 => Some((((f / d) * 100.0).clamp(0.0, 100.0) * 10.0).round() / 10.0),
                _ => None,
            };

            return (model, design_wh, full_wh, health_pct, cycles, voltage_v, status);
        }
    }
    (None, None, None, None, None, None, "Unknown".into())
}

fn read_os_name() -> String {
    if let Ok(raw) = fs::read_to_string("/etc/os-release") {
        for line in raw.lines() {
            if let Some(rest) = line.strip_prefix("PRETTY_NAME=") {
                return rest.trim_matches('"').to_string();
            }
        }
    }
    "Linux".into()
}

pub fn read_system_info() -> SystemInfoSnapshot {
    let dmi = Path::new("/sys/class/dmi/id");
    let raw_product = read_trimmed(&dmi.join("product_name")).unwrap_or_else(|| "ASUS Laptop".into());
    let board_name = read_trimmed(&dmi.join("board_name")).unwrap_or_else(|| "Unknown".into());
    // Deduplicate repeated suffixes like "ASUS TUF Gaming A15 FA507NU_FA507NU" -> "ASUS TUF Gaming A15 FA507NU"
    let product_name = if !board_name.is_empty() && board_name != "Unknown" {
        let dup = format!("{board_name}_{board_name}");
        raw_product.replace(&dup, &board_name)
    } else {
        raw_product
    };
    let bios_version = read_trimmed(&dmi.join("bios_version")).unwrap_or_default();
    let bios_date = read_trimmed(&dmi.join("bios_date")).unwrap_or_default();

    let (cpu_full_name, cpu_short_name, cpu_cores, cpu_threads, cpu_freq_mhz, cpu_max_freq_mhz) =
        read_cpu_details();
    let (igpu_name, dgpu_name, igpu_driver, dgpu_driver) = read_gpu_names_and_drivers();
    let display_resolution = read_display_resolution();
    let (ram_total_gb, ram_used_gb, swap_total_gb, swap_used_gb) = read_memory_info();
    let (root_disk_total_gb, root_disk_used_gb) = read_root_disk_gb();
    let (bat_model, bat_design_wh, bat_full_wh, bat_health_pct, bat_cycles, bat_voltage_v, bat_status) =
        read_battery_details();

    let os_name = read_os_name();
    let kernel_version = read_trimmed(Path::new("/proc/sys/kernel/osrelease")).unwrap_or_default();
    let desktop_env = std::env::var("XDG_CURRENT_DESKTOP").unwrap_or_else(|_| "Linux Desktop".into());
    let session_type = std::env::var("XDG_SESSION_TYPE").unwrap_or_else(|_| "wayland".into());
    let uptime_secs = fs::read_to_string("/proc/uptime")
        .ok()
        .and_then(|s| s.split_whitespace().next()?.parse::<f64>().ok())
        .map(|f| f as u64)
        .unwrap_or(0);

    SystemInfoSnapshot {
        product_name,
        board_name,
        bios_version,
        bios_date,
        cpu_full_name,
        cpu_short_name,
        cpu_cores,
        cpu_threads,
        cpu_freq_mhz,
        cpu_max_freq_mhz,
        cpu_arch: std::env::consts::ARCH.to_string(),
        igpu_name,
        dgpu_name,
        igpu_driver,
        dgpu_driver,
        display_resolution,
        ram_total_gb,
        ram_used_gb,
        swap_total_gb,
        swap_used_gb,
        root_disk_total_gb,
        root_disk_used_gb,
        bat_model,
        bat_design_wh,
        bat_full_wh,
        bat_health_pct,
        bat_cycles,
        bat_voltage_v,
        bat_status,
        os_name,
        kernel_version,
        desktop_env,
        session_type,
        uptime_secs,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_all_display_tool_formats() {
        assert_eq!(
            parse_res_and_hz_line("    1920x1080 @ 144.063 Hz (current) (preferred)").as_deref(),
            Some("1920x1080 @ 144Hz")
        );
        assert_eq!(
            parse_res_and_hz_line("  1920x1080 px, 144.063004 Hz (preferred, current)").as_deref(),
            Some("1920x1080 @ 144Hz")
        );
        assert_eq!(
            parse_res_and_hz_line("\x1b[1;32m1:1920x1080@144*!\x1b[0m").as_deref(),
            Some("1920x1080 @ 144Hz")
        );
        assert_eq!(
            parse_res_and_hz_line("\t1920x1080@144.06300 at 0x0").as_deref(),
            Some("1920x1080 @ 144Hz")
        );
        assert_eq!(
            parse_res_and_hz_line("   1920x1080     144.06*+  60.06").as_deref(),
            Some("1920x1080 @ 144Hz")
        );
    }

    #[test]
    fn live_display_resolution_check() {
        let mode = read_display_resolution();
        println!("LIVE_DISPLAY_MODE={:?}", mode);
        assert!(mode.is_some());
    }
}
