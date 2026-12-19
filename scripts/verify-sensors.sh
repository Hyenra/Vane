#!/usr/bin/env bash
set -euo pipefail

# Vane Sensor & Hardware Cross-Verification Script
# Compares live `vaned` (/run/vaned.sock) data side-by-side against raw Linux sources.

python3 - <<'PY'
import glob
import json
import os
import re
import socket
import subprocess
import sys

SOCK = "/run/vaned.sock"

def rpc(cmd, args=None):
    payload = {"cmd": cmd}
    if args is not None:
        payload["args"] = args
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(12.0)
        s.connect(SOCK)
        s.sendall((json.dumps(payload) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(8192)
            if not chunk:
                break
            buf += chunk
    return json.loads(buf.decode())

def read_str(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read().strip()
    except OSError:
        return None

def run_cmd(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""

if not os.path.exists(SOCK):
    print(f"ERROR: {SOCK} not found. Is vaned.service running?")
    sys.exit(1)

# 1. Fetch telemetry & raw hwmon back-to-back (<2ms apart) to avoid Ryzen Tctl spike drift
tel_resp = rpc("getTelemetry")
raw_cpu_temp = None
raw_gpu_temp = None
raw_cpu_fan = None
raw_gpu_fan = None
for hm in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
    name = read_str(f"{hm}/name") or ""
    if name in ("k10temp", "coretemp", "zenpower"):
        v = read_str(f"{hm}/temp1_input")
        if v and v.isdigit():
            raw_cpu_temp = int(v) / 1000.0
    elif name == "amdgpu":
        v = read_str(f"{hm}/temp1_input")
        if v and v.isdigit() and raw_gpu_temp is None:
            raw_gpu_temp = int(v) / 1000.0
    elif name == "asus":
        f1 = read_str(f"{hm}/fan1_input")
        f2 = read_str(f"{hm}/fan2_input")
        if f1 and f1.isdigit():
            raw_cpu_fan = int(f1)
        if f2 and f2.isdigit():
            raw_gpu_fan = int(f2)

for pci in sorted(glob.glob("/sys/bus/pci/devices/*")):
    if read_str(f"{pci}/vendor") == "0x10de" and (read_str(f"{pci}/class") or "").startswith(("0x0300", "0x0302")):
        if read_str(f"{pci}/power/runtime_status") == "active":
            smi = run_cmd(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"]).strip()
            if smi.splitlines() and smi.splitlines()[0].strip().isdigit():
                raw_gpu_temp = float(smi.splitlines()[0].strip())

snap_resp = rpc("getHardwareSnapshot", {
    "gpu_optimized": False,
    "kbd_mode": 0,
    "kbd_speed": 1,
    "kbd_rgb": [229, 142, 38],
    "kbd_state": [True, True, False, False],
})
gpu_resp = rpc("getGpuState")
sys_resp = rpc("getSystemInfo")
pwr_resp = rpc("getPowerLimits")

tel = tel_resp.get("data", {})
snap = snap_resp.get("data", {})
gpu = gpu_resp.get("data", {}).get("state") if gpu_resp.get("status") == "gpu" else snap.get("gpu", {})
pwr = pwr_resp.get("data") if pwr_resp.get("status") == "powerLimits" else snap.get("powerLimits", {})
sysinfo = sys_resp.get("data") if sys_resp.get("status") == "systemInfo" else None

# --- Raw Linux Sources ---

# 2) CPU info (lscpu + /proc/cpuinfo)
raw_cpu_model = None
raw_threads = 0
raw_cores = set()
mhz_vals = []
for line in (read_str("/proc/cpuinfo") or "").splitlines():
    if ":" not in line:
        continue
    k, v = [x.strip() for x in line.split(":", 1)]
    if k == "model name" and not raw_cpu_model:
        raw_cpu_model = v
    elif k == "processor":
        raw_threads += 1
    elif k == "core id":
        raw_cores.add(v)
    elif k == "cpu MHz":
        try:
            mhz_vals.append(float(v))
        except ValueError:
            pass
raw_core_cnt = len(raw_cores) if raw_cores else max(1, raw_threads // 2)
raw_avg_mhz = round(sum(mhz_vals) / len(mhz_vals)) if mhz_vals else 0
max_khz = read_str("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq")
raw_max_mhz = int(max_khz) // 1000 if (max_khz and max_khz.isdigit()) else raw_avg_mhz

# 3) Battery (sysfs + upower)
bat_dirs = sorted(glob.glob("/sys/class/power_supply/BAT*"))
bat_dir = bat_dirs[0] if bat_dirs else None
raw_bat_pct = int(read_str(f"{bat_dir}/capacity")) if (bat_dir and read_str(f"{bat_dir}/capacity")) else None
raw_bat_limit = int(read_str(f"{bat_dir}/charge_control_end_threshold")) if (bat_dir and read_str(f"{bat_dir}/charge_control_end_threshold")) else None
raw_bat_volt = int(read_str(f"{bat_dir}/voltage_now")) / 1_000_000.0 if (bat_dir and read_str(f"{bat_dir}/voltage_now")) else None
raw_bat_watt = None
if bat_dir:
    pn = read_str(f"{bat_dir}/power_now")
    cn = read_str(f"{bat_dir}/current_now")
    vn = read_str(f"{bat_dir}/voltage_now")
    if pn and pn.isdigit():
        raw_bat_watt = int(pn) / 1_000_000.0
    elif cn and vn and cn.isdigit() and vn.isdigit():
        raw_bat_watt = (int(cn) * int(vn)) / 1e12
raw_bat_health = None
if bat_dir:
    ef = read_str(f"{bat_dir}/energy_full") or read_str(f"{bat_dir}/charge_full")
    ed = read_str(f"{bat_dir}/energy_full_design") or read_str(f"{bat_dir}/charge_full_design")
    if ef and ed and int(ed) > 0:
        raw_bat_health = round(int(ef) / int(ed) * 100.0, 1)

upower_bat = ""
for line in run_cmd(["upower", "-e"]).splitlines():
    if "BAT" in line:
        upower_bat = line.strip()
        break
upower_pct = None
if upower_bat:
    for line in run_cmd(["upower", "-i", upower_bat]).splitlines():
        if "percentage:" in line:
            m = re.search(r"(\d+)", line)
            if m:
                upower_pct = int(m.group(1))

# 4) RAM / Swap / Root Disk (free -m & df -B1 /)
free_out = run_cmd(["free", "-m"]).splitlines()
raw_ram_tot = raw_ram_used = raw_swap_tot = raw_swap_used = None
for line in free_out:
    parts = line.split()
    if parts and parts[0].startswith("Mem:"):
        raw_ram_tot = round(int(parts[1]) / 1024.0, 1)
        raw_ram_used = round((int(parts[1]) - int(parts[6])) / 1024.0, 1)
    elif parts and parts[0].startswith("Swap:"):
        raw_swap_tot = round(int(parts[1]) / 1024.0, 1)
        raw_swap_used = round(int(parts[2]) / 1024.0, 1)

df_out = run_cmd(["df", "-B1", "/"]).splitlines()
raw_disk_tot = raw_disk_used = None
if len(df_out) >= 2:
    parts = df_out[1].split()
    if len(parts) >= 4:
        raw_disk_tot = round(int(parts[1]) / (1024**3), 1)
        raw_disk_used = round(int(parts[2]) / (1024**3), 1)

# 5) Display mode (cosmic-randr / wlr-randr / xrandr)
raw_display = None
for cmd, marker in [(["cosmic-randr", "list"], "(current)"), (["wlr-randr"], "current"), (["xrandr", "--current"], "*")]:
    out = run_cmd(cmd)
    for line in out.splitlines():
        if marker in line:
            m_res = re.search(r"(\d+x\d+)", line)
            m_hz = re.search(r"(\d+(?:\.\d+)?)\s*Hz", line, re.I) or re.search(r"(\d+(?:\.\d+)?)\*", line)
            if m_res and m_hz:
                raw_display = f"{m_res.group(1)} @ {round(float(m_hz.group(1)))}Hz"
                break
    if raw_display:
        break

# 6) Profile, Power Limits & GPU MUX from sysfs
raw_profile = read_str("/sys/firmware/acpi/platform_profile")
if not raw_profile:
    for p in glob.glob("/sys/devices/platform/asus-nb-wmi/platform-profile/platform-profile-*/profile"):
        raw_profile = read_str(p)
        if raw_profile:
            break

def read_armoury(attr):
    v = read_str(f"/sys/class/firmware-attributes/asus-armoury/attributes/{attr}/current_value")
    return int(v) if (v is not None and v.lstrip("-").isdigit()) else None

raw_pl1 = read_armoury("ppt_pl1_spl")
raw_pl2 = read_armoury("ppt_pl2_sppt")
raw_pl3 = read_armoury("ppt_pl3_fppt") or read_armoury("ppt_fppt")
raw_nv_boost = read_armoury("nv_dynamic_boost")
raw_nv_temp = read_armoury("nv_temp_target")
raw_mux = read_armoury("gpu_mux_mode")
raw_dgpu_dis = read_armoury("dgpu_disable")

# --- Comparison Table ---
rows = []
mismatches = 0

def add_row(label, vane_val, raw_val, ok):
    global mismatches
    if not ok:
        mismatches += 1
    rows.append((label, str(vane_val), str(raw_val), "OK" if ok else "MISMATCH"))

def near(a, b, tol):
    if a is None or b is None:
        return a == b
    return abs(float(a) - float(b)) <= tol

# 1. Temps & Fans
add_row("CPU Temp (°C)", f"{tel.get('cpuTemp'):.1f}" if tel.get("cpuTemp") is not None else "None",
        f"{raw_cpu_temp:.1f}" if raw_cpu_temp is not None else "None",
        near(tel.get("cpuTemp"), raw_cpu_temp, 3.0))
add_row("GPU Temp (°C)", f"{tel.get('gpuTemp'):.1f}" if tel.get("gpuTemp") is not None else "None",
        f"{raw_gpu_temp:.1f}" if raw_gpu_temp is not None else "None",
        near(tel.get("gpuTemp"), raw_gpu_temp, 3.0))
add_row("CPU Fan (RPM)", tel.get("cpuFanRpm"), raw_cpu_fan, near(tel.get("cpuFanRpm"), raw_cpu_fan, 250))
add_row("GPU Fan (RPM)", tel.get("gpuFanRpm"), raw_gpu_fan, near(tel.get("gpuFanRpm"), raw_gpu_fan, 250))

# 2. CPU Details
if sysinfo:
    add_row("CPU Model", sysinfo.get("cpuFullName"), raw_cpu_model, sysinfo.get("cpuFullName") == raw_cpu_model)
    add_row("CPU Cores/Threads", f"{sysinfo.get('cpuCores')}/{sysinfo.get('cpuThreads')}",
            f"{raw_core_cnt}/{raw_threads}",
            sysinfo.get("cpuCores") == raw_core_cnt and sysinfo.get("cpuThreads") == raw_threads)
    add_row("CPU Avg Clock (MHz)", sysinfo.get("cpuFreqMhz"), raw_avg_mhz, near(sysinfo.get("cpuFreqMhz"), raw_avg_mhz, 800))
    add_row("CPU Max Clock (MHz)", sysinfo.get("cpuMaxFreqMhz"), raw_max_mhz, sysinfo.get("cpuMaxFreqMhz") == raw_max_mhz)
else:
    add_row("GetSystemInfo RPC", "unsupported (restart vaned)", "expected", False)

# 3. Battery
add_row("Battery (%)", tel.get("batteryPercent"), f"{raw_bat_pct}% (upower:{upower_pct}%)",
        tel.get("batteryPercent") == raw_bat_pct)
add_row("Battery Health (%)", f"{tel.get('batteryHealth'):.1f}" if tel.get("batteryHealth") is not None else "None",
        f"{raw_bat_health:.1f}" if raw_bat_health is not None else "None",
        near(tel.get("batteryHealth"), raw_bat_health, 0.5))
add_row("Battery Power (W)", f"{tel.get('powerWatts'):.2f}" if tel.get("powerWatts") is not None else "None",
        f"{raw_bat_watt:.2f}" if raw_bat_watt is not None else "None",
        near(tel.get("powerWatts"), raw_bat_watt, 2.0))
add_row("Battery Voltage (V)", f"{tel.get('batteryVoltageV'):.2f}" if tel.get("batteryVoltageV") is not None else "None",
        f"{raw_bat_volt:.2f}" if raw_bat_volt is not None else "None",
        near(tel.get("batteryVoltageV"), raw_bat_volt, 0.15))
add_row("Charge Limit (%)", snap.get("batteryLimit"), raw_bat_limit, snap.get("batteryLimit") == raw_bat_limit)

# 4. RAM / Swap / Disk
if sysinfo:
    add_row("RAM Total (GB)", sysinfo.get("ramTotalGb"), raw_ram_tot, near(sysinfo.get("ramTotalGb"), raw_ram_tot, 0.2))
    add_row("RAM Used (GB)", sysinfo.get("ramUsedGb"), raw_ram_used, near(sysinfo.get("ramUsedGb"), raw_ram_used, 0.5))
    add_row("Swap Total (GB)", sysinfo.get("swapTotalGb"), raw_swap_tot, near(sysinfo.get("swapTotalGb"), raw_swap_tot, 0.2))
    add_row("Root Disk Total (GB)", sysinfo.get("rootDiskTotalGb"), raw_disk_tot, near(sysinfo.get("rootDiskTotalGb"), raw_disk_tot, 0.5))
    add_row("Root Disk Used (GB)", sysinfo.get("rootDiskUsedGb"), raw_disk_used, near(sysinfo.get("rootDiskUsedGb"), raw_disk_used, 0.5))

# 5. Display Mode (Note: root vaned has no WAYLAND_DISPLAY, so it returns resolution only while user session has Hz)
if sysinfo:
    v_disp = sysinfo.get("displayResolution") or "None"
    disp_ok = (v_disp == raw_display) or (raw_display is not None and raw_display.startswith(v_disp))
    add_row("Display Mode", v_disp, raw_display, disp_ok)

# 6. Profile, Power Limits & GPU MUX
add_row("Platform Profile", snap.get("profile"), raw_profile, snap.get("profile") == raw_profile)
if raw_pl1 is not None:
    add_row("CPU SPL / PL1 (W)", (pwr.get("pl1Spl") or {}).get("current"), raw_pl1, (pwr.get("pl1Spl") or {}).get("current") == raw_pl1)
if raw_pl2 is not None:
    add_row("CPU sPPT / PL2 (W)", (pwr.get("pl2Sppt") or {}).get("current"), raw_pl2, (pwr.get("pl2Sppt") or {}).get("current") == raw_pl2)
if raw_pl3 is not None:
    add_row("CPU fPPT / PL3 (W)", (pwr.get("pl3Fppt") or {}).get("current"), raw_pl3, (pwr.get("pl3Fppt") or {}).get("current") == raw_pl3)
if raw_nv_boost is not None:
    add_row("NV Dynamic Boost (W)", (pwr.get("nvDynamicBoost") or {}).get("current"), raw_nv_boost, (pwr.get("nvDynamicBoost") or {}).get("current") == raw_nv_boost)
if raw_nv_temp is not None:
    add_row("NV Temp Target (°C)", (pwr.get("nvTempTarget") or {}).get("current"), raw_nv_temp, (pwr.get("nvTempTarget") or {}).get("current") == raw_nv_temp)

expected_gpu_mode = "eco" if raw_dgpu_dis == 1 else "hybrid"
add_row("GPU Mode (dgpu/mux)", f"{gpu.get('currentMode')} (pend:{gpu.get('pendingMode')})",
        f"dgpu_dis={raw_dgpu_dis}, mux={raw_mux}",
        gpu.get("currentMode") in (expected_gpu_mode, "optimized", "ultimate"))

# Print Table
w1, w2, w3 = 24, 34, 34
print(f"{'METRIC':<{w1}} | {'VANE (vaned)':<{w2}} | {'RAW LINUX':<{w3}} | STATUS")
print("-" * (w1 + w2 + w3 + 18))
for label, v_val, r_val, status in rows:
    print(f"{label:<{w1}} | {v_val[:w2]:<{w2}} | {r_val[:w3]:<{w3}} | {status}")

print("-" * (w1 + w2 + w3 + 18))
print(f"TOTAL: {len(rows)} checks, {len(rows) - mismatches} OK, {mismatches} MISMATCH")

# 7. dGPU Hot-Remove Safety Audit
nvidia_dri = set()
for p in glob.glob("/sys/class/drm/card*") + glob.glob("/sys/class/drm/renderD*"):
    base = os.path.basename(p)
    if "-" in base:
        continue
    if (read_str(f"{p}/device/vendor") or "").lower() == "0x10de":
        nvidia_dri.add(f"/dev/dri/{base}")

holders = set()
for pid_dir in glob.glob("/proc/[0-9]*"):
    for fd in glob.glob(f"{pid_dir}/fd/*"):
        try:
            tgt = os.readlink(fd).removesuffix(" (deleted)")
            if tgt.startswith("/dev/nvidia") or tgt in nvidia_dri:
                comm = read_str(f"{pid_dir}/comm") or os.path.basename(pid_dir)
                holders.add(comm)
                break
        except OSError:
            pass

if holders:
    print(f"dGPU SAFETY LOCK: ACTIVE HOLDERS DETECTED -> {', '.join(sorted(holders))} (Eco hot-remove WILL BE BLOCKED)")
else:
    print("dGPU SAFETY LOCK: dGPU idle (0 holders visible to current user; root vaned checks all PIDs)")

sys.exit(1 if mismatches > 0 else 0)
PY
