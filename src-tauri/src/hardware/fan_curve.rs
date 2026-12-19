use super::{find_hwmon_by_name, read_trimmed, write_sysfs_batch};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FanPoint {
    pub temp: u8, // 30..=98 °C (ASUS EC max safe temp node)
    pub pct: u8,  // 0..=100 %
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FanCurveState {
    pub supported_cpu: bool,
    pub supported_gpu: bool,
    #[serde(default)]
    pub supported_mid: bool,
    pub cpu_enabled: bool,
    pub gpu_enabled: bool,
    #[serde(default)]
    pub mid_enabled: bool,
    pub cpu_points: Vec<FanPoint>,
    pub gpu_points: Vec<FanPoint>,
    #[serde(default)]
    pub mid_points: Vec<FanPoint>,
}

pub fn pct_to_pwm(pct: u8) -> u8 {
    let clamped = pct.min(100) as f32;
    ((clamped * 255.0) / 100.0).round().clamp(0.0, 255.0) as u8
}

pub fn pwm_to_pct(pwm: u8) -> u8 {
    ((pwm as f32 * 100.0) / 255.0).round().clamp(0.0, 100.0) as u8
}

/// Dynamically detects how many fan curve channels (1, 2, or 3) the kernel exposes:
/// (pwm1 = CPU, pwm2 = GPU, pwm3 = Mid/System on 3-fan ROG Strix/Scar laptops).
pub fn detect_fan_curve_support() -> (bool, bool, bool) {
    if let Some(hw) = find_hwmon_by_name("asus_custom_fan_curve") {
        let cpu = hw.join("pwm1_auto_point1_temp").exists() && hw.join("pwm1_enable").exists();
        let gpu = hw.join("pwm2_auto_point1_temp").exists() && hw.join("pwm2_enable").exists();
        let mid = hw.join("pwm3_auto_point1_temp").exists() && hw.join("pwm3_enable").exists();
        return (cpu, gpu, mid);
    }
    (false, false, false)
}

pub fn default_curve() -> Vec<FanPoint> {
    default_curves_for_profile("balanced").0
}

pub fn default_curves_for_profile(profile: &str) -> (Vec<FanPoint>, Vec<FanPoint>) {
    match profile {
        "quiet" => (
            vec![
                FanPoint { temp: 45, pct: 0 },
                FanPoint { temp: 55, pct: 8 },
                FanPoint { temp: 62, pct: 16 },
                FanPoint { temp: 70, pct: 26 },
                FanPoint { temp: 76, pct: 38 },
                FanPoint { temp: 82, pct: 48 },
                FanPoint { temp: 88, pct: 64 },
                FanPoint { temp: 94, pct: 82 },
            ],
            vec![
                FanPoint { temp: 45, pct: 0 },
                FanPoint { temp: 55, pct: 10 },
                FanPoint { temp: 62, pct: 18 },
                FanPoint { temp: 68, pct: 28 },
                FanPoint { temp: 74, pct: 40 },
                FanPoint { temp: 80, pct: 52 },
                FanPoint { temp: 86, pct: 68 },
                FanPoint { temp: 92, pct: 85 },
            ],
        ),
        "performance" | "manual" => (
            vec![
                FanPoint { temp: 35, pct: 18 },
                FanPoint { temp: 45, pct: 32 },
                FanPoint { temp: 55, pct: 48 },
                FanPoint { temp: 64, pct: 62 },
                FanPoint { temp: 72, pct: 76 },
                FanPoint { temp: 78, pct: 88 },
                FanPoint { temp: 85, pct: 96 },
                FanPoint { temp: 90, pct: 100 },
            ],
            vec![
                FanPoint { temp: 35, pct: 20 },
                FanPoint { temp: 45, pct: 36 },
                FanPoint { temp: 55, pct: 52 },
                FanPoint { temp: 64, pct: 66 },
                FanPoint { temp: 72, pct: 80 },
                FanPoint { temp: 78, pct: 90 },
                FanPoint { temp: 85, pct: 98 },
                FanPoint { temp: 90, pct: 100 },
            ],
        ),
        _ => (
            // balanced
            vec![
                FanPoint { temp: 40, pct: 0 },
                FanPoint { temp: 50, pct: 16 },
                FanPoint { temp: 58, pct: 28 },
                FanPoint { temp: 66, pct: 42 },
                FanPoint { temp: 72, pct: 56 },
                FanPoint { temp: 78, pct: 70 },
                FanPoint { temp: 85, pct: 82 },
                FanPoint { temp: 92, pct: 95 },
            ],
            vec![
                FanPoint { temp: 40, pct: 0 },
                FanPoint { temp: 50, pct: 18 },
                FanPoint { temp: 58, pct: 32 },
                FanPoint { temp: 66, pct: 46 },
                FanPoint { temp: 72, pct: 60 },
                FanPoint { temp: 78, pct: 74 },
                FanPoint { temp: 85, pct: 86 },
                FanPoint { temp: 92, pct: 98 },
            ],
        ),
    }
}

/// Enforce monotonic non-decreasing temps & percentages + >=85°C thermal safety (>=50%).
/// Clamps temp to 30..=98°C so ASUS EC firmware never rejects point8 with EINVAL.
pub fn sanitize_points(points: &[FanPoint]) -> Result<Vec<FanPoint>, String> {
    if points.len() != 8 {
        return Err(format!("Fan curve must have exactly 8 points, got {}", points.len()));
    }

    let mut out: Vec<FanPoint> = Vec::with_capacity(8);
    for (idx, pt) in points.iter().enumerate() {
        let mut temp = pt.temp.clamp(30, 98);
        let mut pct = pt.pct.min(100);

        if idx > 0 {
            let prev = &out[idx - 1];
            if temp < prev.temp {
                temp = prev.temp;
            }
            if pct < prev.pct {
                pct = prev.pct;
            }
        }

        if temp >= 85 && pct < 50 {
            pct = 50;
        }

        out.push(FanPoint { temp, pct });
    }
    Ok(out)
}

fn read_channel_points(hw: &PathBuf, pwm_idx: u8) -> Vec<FanPoint> {
    let mut pts = Vec::with_capacity(8);
    let mut valid_count = 0usize;
    let mut any_nonzero_pwm = false;
    for i in 1..=8 {
        let t_opt = read_trimmed(&hw.join(format!("pwm{pwm_idx}_auto_point{i}_temp")))
            .and_then(|s| s.parse::<u8>().ok());
        let p_opt = read_trimmed(&hw.join(format!("pwm{pwm_idx}_auto_point{i}_pwm")))
            .and_then(|s| s.parse::<u8>().ok());
        if let (Some(t), Some(raw_pwm)) = (t_opt, p_opt) {
            if t >= 25 && t <= 105 {
                valid_count += 1;
            }
            if raw_pwm > 0 {
                any_nonzero_pwm = true;
            }
            pts.push(FanPoint {
                temp: t.clamp(30, 98),
                pct: pwm_to_pct(raw_pwm),
            });
        } else {
            pts.push(FanPoint {
                temp: (35 + (i * 7)).clamp(30, 98),
                pct: 0,
            });
        }
    }
    if valid_count == 8 && any_nonzero_pwm {
        pts
    } else {
        default_curve()
    }
}

pub fn read_fan_curves() -> FanCurveState {
    let (supported_cpu, supported_gpu, supported_mid) = detect_fan_curve_support();
    if let Some(hw) = find_hwmon_by_name("asus_custom_fan_curve") {
        let cpu_enabled = read_trimmed(&hw.join("pwm1_enable")).as_deref() == Some("1");
        let gpu_enabled = read_trimmed(&hw.join("pwm2_enable")).as_deref() == Some("1");
        let mid_enabled = read_trimmed(&hw.join("pwm3_enable")).as_deref() == Some("1");
        let cpu_points = if supported_cpu {
            read_channel_points(&hw, 1)
        } else {
            default_curve()
        };
        let gpu_points = if supported_gpu {
            read_channel_points(&hw, 2)
        } else {
            default_curve()
        };
        let mid_points = if supported_mid {
            read_channel_points(&hw, 3)
        } else {
            default_curve()
        };
        return FanCurveState {
            supported_cpu,
            supported_gpu,
            supported_mid,
            cpu_enabled,
            gpu_enabled,
            mid_enabled,
            cpu_points,
            gpu_points,
            mid_points,
        };
    }

    FanCurveState {
        supported_cpu: false,
        supported_gpu: false,
        supported_mid: false,
        cpu_enabled: false,
        gpu_enabled: false,
        mid_enabled: false,
        cpu_points: default_curve(),
        gpu_points: default_curve(),
        mid_points: default_curve(),
    }
}

pub fn apply_fan_curves(
    cpu_points: Option<&[FanPoint]>,
    gpu_points: Option<&[FanPoint]>,
    mid_points: Option<&[FanPoint]>,
) -> Result<FanCurveState, String> {
    let hw = find_hwmon_by_name("asus_custom_fan_curve")
        .ok_or_else(|| "asus_custom_fan_curve hwmon interface not found on this laptop".to_string())?;

    let mut writes: Vec<(PathBuf, String)> = Vec::new();

    if let Some(asus_hw) = find_hwmon_by_name("asus") {
        for ch in ["pwm1_enable", "pwm2_enable", "pwm3_enable"] {
            let p = asus_hw.join(ch);
            if p.exists() && read_trimmed(&p).as_deref() == Some("0") {
                writes.push((p, "2".into()));
            }
        }
    }

    for (pwm_idx, pts_opt) in [(1u8, cpu_points), (2u8, gpu_points), (3u8, mid_points)] {
        if let Some(pts) = pts_opt {
            let en_path = hw.join(format!("pwm{pwm_idx}_enable"));
            if en_path.exists() {
                let safe = sanitize_points(pts)?;
                for (idx, pt) in safe.iter().enumerate() {
                    let n = idx + 1;
                    writes.push((
                        hw.join(format!("pwm{pwm_idx}_auto_point{n}_temp")),
                        pt.temp.to_string(),
                    ));
                    writes.push((
                        hw.join(format!("pwm{pwm_idx}_auto_point{n}_pwm")),
                        pct_to_pwm(pt.pct).to_string(),
                    ));
                }
                writes.push((en_path, "1".into()));
            }
        }
    }

    write_sysfs_batch(&writes)?;
    Ok(read_fan_curves())
}

pub fn reset_fan_curves_to_factory() -> Result<FanCurveState, String> {
    let hw = find_hwmon_by_name("asus_custom_fan_curve")
        .ok_or_else(|| "asus_custom_fan_curve hwmon interface not found".to_string())?;

    let mut writes: Vec<(PathBuf, String)> = Vec::new();
    for ch in ["pwm1_enable", "pwm2_enable", "pwm3_enable"] {
        let p = hw.join(ch);
        if p.exists() {
            writes.push((p, "2".into()));
        }
    }
    write_sysfs_batch(&writes)?;
    Ok(read_fan_curves())
}
