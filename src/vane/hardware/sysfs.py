"""Linux sysfs & firmware-attributes hardware backend for ASUS TUF & ROG laptops.

Supports both modern Linux 6.14+/7.x `asus-armoury` firmware-attributes and
legacy `asus-nb-wmi` sysfs interfaces, dynamic `hwmon` discovery, 8-point
`asus_custom_fan_curve`, `asus::kbd_backlight` RGB/Aura control, battery
charge threshold, and D3cold-safe NVIDIA dGPU state & telemetry.
"""

from __future__ import annotations

import glob
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from ..models import AuraConfig, PROFILES, sanitize_curve

THERMAL_POLICY_TO_PROFILE = {0: "balanced", 1: "performance", 2: "quiet"}
PROFILE_TO_THERMAL_POLICY = {"balanced": 0, "performance": 1, "quiet": 2}


def _read_str(path: str | Path, default: str = "") -> str:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return default


def _read_int(path: str | Path, default: int = 0) -> int:
    raw = _read_str(path, "")
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _write_str(path: str | Path, value: str) -> None:
    Path(path).write_text(f"{value}\n", encoding="utf-8")


class AsusHardware:
    """Direct kernel sysfs controller for ASUS TUF / ROG laptops."""

    def __init__(self) -> None:
        self.wmi_dir = Path("/sys/devices/platform/asus-nb-wmi")
        self.armoury_dir = Path("/sys/class/firmware-attributes/asus-armoury/attributes")
        self.kbd_dir = Path("/sys/class/leds/asus::kbd_backlight")
        self.platform_profile_dir = self._find_platform_profile()
        self.hwmon_asus = self._find_hwmon("asus")
        self.hwmon_curve = self._find_hwmon("asus_custom_fan_curve")
        self.hwmon_cpu_temp = self._find_hwmon_any(("k10temp", "coretemp", "zenpower"))
        self.hwmon_igpu_temp = self._find_hwmon_any(("amdgpu",))
        self.battery_threshold_path = self._find_battery_threshold()
        self.battery_dir = (
            self.battery_threshold_path.parent if self.battery_threshold_path else None
        )
        self.nvidia_pci_dir = self._find_nvidia_pci()
        self._nv_cache: tuple[float, float | None, float | None] = (0.0, None, None)
        self._nv_inflight = False
        self._cpu_full_override = (
            self.hwmon_asus is not None
            and _read_int(self.hwmon_asus / "pwm1_enable", 2) == 0
        )
        self._gpu_full_override = False

    # ------------------------------------------------------------------
    # Discovery helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _find_platform_profile() -> Path | None:
        candidates = sorted(glob.glob("/sys/class/platform-profile/platform-profile-*"))
        for c in candidates:
            p = Path(c)
            if "asus" in _read_str(p / "name").lower():
                return p
        return Path(candidates[0]) if candidates else None

    @staticmethod
    def _find_hwmon(target_name: str) -> Path | None:
        for c in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            p = Path(c)
            if _read_str(p / "name") == target_name:
                return p
        return None

    @staticmethod
    def _find_hwmon_any(names: tuple[str, ...]) -> Path | None:
        for c in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            p = Path(c)
            if _read_str(p / "name") in names:
                return p
        return None

    @staticmethod
    def _find_battery_threshold() -> Path | None:
        for c in sorted(glob.glob("/sys/class/power_supply/BAT*/charge_control_end_threshold")):
            return Path(c)
        return None

    @staticmethod
    def _find_nvidia_pci() -> Path | None:
        for c in sorted(glob.glob("/sys/bus/pci/devices/*")):
            p = Path(c)
            if _read_str(p / "vendor") == "0x10de":
                cls = _read_str(p / "class")
                if cls.startswith("0x03"):
                    return p
        return None

    def refresh_paths(self) -> None:
        """Re-scan dynamic sysfs nodes (e.g. after PCI rescan or module reload)."""
        self.platform_profile_dir = self._find_platform_profile()
        self.hwmon_asus = self._find_hwmon("asus")
        self.hwmon_curve = self._find_hwmon("asus_custom_fan_curve")
        self.nvidia_pci_dir = self._find_nvidia_pci()

    # ------------------------------------------------------------------
    # Device identity & capability matrix
    # ------------------------------------------------------------------
    def get_device_info(self) -> dict[str, Any]:
        prod = _read_str("/sys/class/dmi/id/product_name", "ASUS Laptop")
        board = _read_str("/sys/class/dmi/id/board_name", "")
        if board and prod.endswith(f"_{board}"):
            prod = prod[: -(len(board) + 1)]
        bios = _read_str("/sys/class/dmi/id/bios_version", "")
        cpu_model = "AMD Ryzen / Intel Core"
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("model name"):
                        cpu_model = line.split(":", 1)[1].strip()
                        break
        except OSError:
            pass

        return {
            "product_name": prod,
            "board_name": board,
            "bios_version": bios,
            "cpu_model": cpu_model,
            "capabilities": {
                "platform_profile": self.platform_profile_dir is not None
                or (self.wmi_dir / "throttle_thermal_policy").exists(),
                "fan_curves": self.hwmon_curve is not None,
                "kbd_backlight": (self.kbd_dir / "brightness").exists(),
                "kbd_rgb": (self.kbd_dir / "kbd_rgb_mode").exists(),
                "gpu_mux": self._attr_path("gpu_mux_mode", "gpu_mux_mode") is not None,
                "dgpu_eco": self._attr_path("dgpu_disable", "dgpu_disable") is not None,
                "panel_overdrive": self._attr_path("panel_overdrive", "panel_od") is not None,
                "battery_limit": self.battery_threshold_path is not None,
            },
        }

    def _attr_path(self, armoury_name: str, wmi_fallback: str | None = None) -> Path | None:
        arm = self.armoury_dir / armoury_name / "current_value"
        if arm.exists():
            return arm
        if wmi_fallback:
            fb = self.wmi_dir / wmi_fallback
            if fb.exists():
                return fb
        return None

    # ------------------------------------------------------------------
    # Thermal / Performance Profile
    # ------------------------------------------------------------------
    def get_profile(self) -> str:
        if self.platform_profile_dir and (self.platform_profile_dir / "profile").exists():
            prof = _read_str(self.platform_profile_dir / "profile", "balanced")
            if prof in PROFILES:
                return prof
            if prof == "low-power":
                return "quiet"
        pol = _read_int(self.wmi_dir / "throttle_thermal_policy", 0)
        return THERMAL_POLICY_TO_PROFILE.get(pol, "balanced")

    def set_profile(self, profile: str) -> str:
        if profile not in PROFILES:
            raise ValueError(f"Unsupported profile: {profile}")
        if self.is_full_fan_speed():
            self.set_full_fan_speed(False)
        if self.platform_profile_dir and (self.platform_profile_dir / "profile").exists():
            choices = _read_str(self.platform_profile_dir / "choices").split()
            target = profile
            if target == "quiet" and "quiet" not in choices and "low-power" in choices:
                target = "low-power"
            _write_str(self.platform_profile_dir / "profile", target)
        elif (self.wmi_dir / "throttle_thermal_policy").exists():
            _write_str(
                self.wmi_dir / "throttle_thermal_policy",
                str(PROFILE_TO_THERMAL_POLICY[profile]),
            )
        return self.get_profile()

    # ------------------------------------------------------------------
    # Direct EC Full-Speed Fan Override (`hwmon` `asus` pwmX_enable = 0)
    # ------------------------------------------------------------------
    def is_full_fan_speed(self) -> bool:
        if not self.hwmon_asus:
            return False
        hw_cpu_full = _read_int(self.hwmon_asus / "pwm1_enable", 2) == 0
        return bool(self._cpu_full_override or self._gpu_full_override or hw_cpu_full)

    def _set_fan_override_channels(self, cpu_full: bool, gpu_full: bool) -> None:
        if not self.hwmon_asus:
            return
        p1 = self.hwmon_asus / "pwm1_enable"
        p2 = self.hwmon_asus / "pwm2_enable"

        if cpu_full:
            if p1.exists():
                try:
                    _write_str(p1, "0")
                    self._cpu_full_override = True
                except OSError:
                    pass
        elif self._cpu_full_override or (p1.exists() and _read_int(p1, 2) == 0):
            if p1.exists():
                try:
                    _write_str(p1, "2")
                except OSError:
                    pass
            self._cpu_full_override = False

        if gpu_full:
            if p2.exists():
                try:
                    _write_str(p2, "0")
                    self._gpu_full_override = True
                except OSError:
                    pass
        elif self._gpu_full_override:
            if p2.exists():
                try:
                    _write_str(p2, "2")
                except OSError:
                    pass
            self._gpu_full_override = False

    def set_full_fan_speed(self, enabled: bool) -> bool:
        """Engage/disengage direct ASUS WMI EC full-speed fan override (bypasses hysteresis)."""
        self._set_fan_override_channels(enabled, enabled)
        return self.is_full_fan_speed()

    # ------------------------------------------------------------------
    # 8-Point Hardware Fan Curves (`asus_custom_fan_curve`)
    # ------------------------------------------------------------------
    def read_hardware_fan_curves(self) -> dict[str, Any]:
        if not self.hwmon_curve:
            return {
                "supported": False,
                "enabled": False,
                "full_fan": self.is_full_fan_speed(),
                "cpu": [],
                "gpu": [],
            }

        pwm1_en = _read_int(self.hwmon_curve / "pwm1_enable", 2)
        pwm2_en = _read_int(self.hwmon_curve / "pwm2_enable", 2)
        cpu_pts: list[list[int]] = []
        gpu_pts: list[list[int]] = []

        for i in range(1, 9):
            t1 = _read_int(self.hwmon_curve / f"pwm1_auto_point{i}_temp", 20 + i * 9)
            p1 = _read_int(self.hwmon_curve / f"pwm1_auto_point{i}_pwm", 0)
            cpu_pts.append([t1, max(0, min(100, int(round(p1 * 100.0 / 255.0))))])

            t2 = _read_int(self.hwmon_curve / f"pwm2_auto_point{i}_temp", 20 + i * 9)
            p2 = _read_int(self.hwmon_curve / f"pwm2_auto_point{i}_pwm", 0)
            gpu_pts.append([t2, max(0, min(100, int(round(p2 * 100.0 / 255.0))))])

        full_now = self.is_full_fan_speed()
        return {
            "supported": True,
            "enabled": bool(pwm1_en == 1 or pwm2_en == 1 or full_now),
            "full_fan": full_now,
            "cpu": sanitize_curve(cpu_pts),
            "gpu": sanitize_curve(gpu_pts),
        }

    def apply_fan_curves(
        self,
        enabled: bool,
        cpu_points: list[list[int] | tuple[int, int]],
        gpu_points: list[list[int] | tuple[int, int]],
    ) -> dict[str, Any]:
        if not self.hwmon_curve:
            return {"supported": False, "enabled": False, "cpu": [], "gpu": []}

        if not enabled:
            self._set_fan_override_channels(False, False)
            _write_str(self.hwmon_curve / "pwm1_enable", "2")
            _write_str(self.hwmon_curve / "pwm2_enable", "2")
            return self.read_hardware_fan_curves()

        cpu_clean = sanitize_curve(cpu_points)
        gpu_clean = sanitize_curve(gpu_points)
        cpu_maxed = all(pct >= 98 for _, pct in cpu_clean)
        gpu_maxed = all(pct >= 98 for _, pct in gpu_clean)

        # IMPORTANT: Restore any previously active hwmon_asus full-speed override BEFORE
        # writing hwmon_curve/pwmX_enable = 1, because kernel pwm1_enable_store clears
        # custom_fan_curves[*].enabled when touched.
        if not cpu_maxed and (
            self._cpu_full_override
            or (self.hwmon_asus and _read_int(self.hwmon_asus / "pwm1_enable", 2) == 0)
        ):
            self._set_fan_override_channels(False, self._gpu_full_override and gpu_maxed)
        if not gpu_maxed and self._gpu_full_override:
            self._set_fan_override_channels(self._cpu_full_override and cpu_maxed, False)

        for idx in range(8):
            pt_num = idx + 1
            c_temp, c_pct = cpu_clean[idx]
            c_pwm = max(0, min(255, int(round(c_pct * 255.0 / 100.0))))
            _write_str(self.hwmon_curve / f"pwm1_auto_point{pt_num}_temp", str(c_temp))
            _write_str(self.hwmon_curve / f"pwm1_auto_point{pt_num}_pwm", str(c_pwm))

            g_temp, g_pct = gpu_clean[idx]
            g_pwm = max(0, min(255, int(round(g_pct * 255.0 / 100.0))))
            _write_str(self.hwmon_curve / f"pwm2_auto_point{pt_num}_temp", str(g_temp))
            _write_str(self.hwmon_curve / f"pwm2_auto_point{pt_num}_pwm", str(g_pwm))

        if not cpu_maxed:
            _write_str(self.hwmon_curve / "pwm1_enable", "1")
        if not gpu_maxed:
            _write_str(self.hwmon_curve / "pwm2_enable", "1")

        # If user maxed out the curve (>= 98%), directly engage ASUS WMI EC full-speed
        # override so fans accelerate immediately without EC thermal hysteresis lag.
        if cpu_maxed or gpu_maxed:
            self._set_fan_override_channels(cpu_maxed, gpu_maxed)
            # Re-enable non-maxed channel if only one fan was set to 100%
            if not cpu_maxed:
                _write_str(self.hwmon_curve / "pwm1_enable", "1")
            if not gpu_maxed:
                _write_str(self.hwmon_curve / "pwm2_enable", "1")

        return {
            "supported": True,
            "enabled": True,
            "full_fan": bool(cpu_maxed and gpu_maxed),
            "cpu": cpu_clean,
            "gpu": gpu_clean,
        }

    def reset_fan_curves_to_bios(self) -> dict[str, Any]:
        """Ask kernel `asus-wmi` (`pwmX_enable = 3`) to reload factory EC points."""
        self._set_fan_override_channels(False, False)
        if not self.hwmon_curve:
            return {"supported": False, "enabled": False, "cpu": [], "gpu": []}
        _write_str(self.hwmon_curve / "pwm1_enable", "3")
        _write_str(self.hwmon_curve / "pwm2_enable", "3")
        return self.read_hardware_fan_curves()

    # ------------------------------------------------------------------
    # Keyboard Backlight & TUF RGB Aura
    # ------------------------------------------------------------------
    def get_kbd_brightness(self) -> int:
        return _read_int(self.kbd_dir / "brightness", 0)

    def set_kbd_brightness(self, level: int) -> int:
        max_b = _read_int(self.kbd_dir / "max_brightness", 3)
        clamped = max(0, min(max_b, int(level)))
        if (self.kbd_dir / "brightness").exists():
            _write_str(self.kbd_dir / "brightness", str(clamped))
        return self.get_kbd_brightness()

    def apply_aura(self, aura: AuraConfig) -> None:
        self.set_kbd_brightness(aura.brightness)
        rgb_mode_path = self.kbd_dir / "kbd_rgb_mode"
        if rgb_mode_path.exists():
            payload = f"1 {aura.mode} {aura.red} {aura.green} {aura.blue} {aura.speed}"
            _write_str(rgb_mode_path, payload)
        rgb_state_path = self.kbd_dir / "kbd_rgb_state"
        if rgb_state_path.exists():
            b = 1 if aura.boot else 0
            a = 1 if aura.awake else 0
            s = 1 if aura.sleep else 0
            d = 1 if aura.shutdown else 0
            _write_str(rgb_state_path, f"1 {b} {a} {s} {d}")

    # ------------------------------------------------------------------
    # GPU Mode Switching (Eco / Hybrid / Ultimate MUX)
    # ------------------------------------------------------------------
    def get_gpu_status(self) -> dict[str, Any]:
        mux_path = self._attr_path("gpu_mux_mode", "gpu_mux_mode")
        dgpu_path = self._attr_path("dgpu_disable", "dgpu_disable")
        pending_path = self.armoury_dir / "pending_reboot"

        mux_val = _read_int(mux_path, 1) if mux_path else 1
        dgpu_dis = _read_int(dgpu_path, 0) if dgpu_path else 0
        pending_reboot = bool(_read_int(pending_path, 0)) if pending_path.exists() else False

        if mux_val == 0:
            current_mode = "ultimate"
        elif dgpu_dis == 1:
            current_mode = "eco"
        else:
            current_mode = "hybrid"

        if self.nvidia_pci_dir is None or not self.nvidia_pci_dir.exists():
            self.nvidia_pci_dir = self._find_nvidia_pci()
        if dgpu_dis == 1 or self.nvidia_pci_dir is None:
            power_state = "disabled"
        else:
            rt = _read_str(self.nvidia_pci_dir / "power" / "runtime_status", "")
            ps = _read_str(self.nvidia_pci_dir / "power_state", "")
            if rt == "suspended" or ps == "D3cold":
                power_state = "sleeping"
            else:
                power_state = "active"

        return {
            "mode": current_mode,
            "mux_raw": mux_val,
            "dgpu_disable_raw": dgpu_dis,
            "power_state": power_state,
            "pending_reboot": pending_reboot,
        }

    @staticmethod
    def _nvidia_drm_in_use() -> bool:
        try:
            with open("/proc/modules", encoding="utf-8") as f:
                for line in f:
                    parts = line.split()
                    if parts and parts[0] == "nvidia_drm" and int(parts[2]) > 0:
                        return True
        except (OSError, ValueError):
            pass
        return False

    def set_gpu_mode(self, mode: str) -> dict[str, Any]:
        """Switch between Eco, Hybrid (MSHybrid), and Ultimate (MUX) safely."""
        if mode not in ("eco", "hybrid", "ultimate"):
            raise ValueError(f"Invalid GPU mode: {mode}")

        mux_path = self._attr_path("gpu_mux_mode", "gpu_mux_mode")
        dgpu_path = self._attr_path("dgpu_disable", "dgpu_disable")
        status_note = "applied"

        if mode == "ultimate":
            # Ensure dGPU is enabled before switching MUX to discrete (0)
            if dgpu_path and _read_int(dgpu_path, 0) == 1:
                _write_str(dgpu_path, "0")
                if Path("/sys/bus/pci/rescan").exists():
                    _write_str("/sys/bus/pci/rescan", "1")
            if mux_path:
                _write_str(mux_path, "0")
            status_note = "pending_reboot"

        elif mode == "hybrid":
            # Ensure MUX is set to MSHybrid (1) and dGPU is enabled (0)
            if mux_path and _read_int(mux_path, 1) == 0:
                _write_str(mux_path, "1")
                status_note = "pending_reboot"
            if dgpu_path and _read_int(dgpu_path, 0) == 1:
                _write_str(dgpu_path, "0")
                time.sleep(0.3)
                if Path("/sys/bus/pci/rescan").exists():
                    _write_str("/sys/bus/pci/rescan", "1")
                for mod in ("nvidia", "nvidia_modeset", "nvidia_drm", "nvidia_uvm"):
                    subprocess.run(["modprobe", mod], check=False, timeout=5)
                self.refresh_paths()

        elif mode == "eco":
            # Cannot disable dGPU while physical display MUX is routed directly to dGPU
            if mux_path and _read_int(mux_path, 1) == 0:
                _write_str(mux_path, "1")
                status_note = "pending_reboot"
            elif self._nvidia_drm_in_use():
                # Compositor currently holds an open fd on nvidia_drm; defer safely to boot/re-login
                status_note = "deferred_eco"
            else:
                for mod in ("nvidia_uvm", "nvidia_drm", "nvidia_modeset", "nvidia"):
                    subprocess.run(["rmmod", mod], check=False, timeout=4)
                if dgpu_path:
                    _write_str(dgpu_path, "1")
                self.refresh_paths()

        res = self.get_gpu_status()
        res["transition_note"] = status_note
        return res

    # ------------------------------------------------------------------
    # Battery Charge Limit & Panel Overdrive
    # ------------------------------------------------------------------
    def get_charge_limit(self) -> int:
        if self.battery_threshold_path and self.battery_threshold_path.exists():
            return _read_int(self.battery_threshold_path, 100)
        return 100

    def set_charge_limit(self, limit: int) -> int:
        clamped = max(40, min(100, int(limit)))
        if self.battery_threshold_path and self.battery_threshold_path.exists():
            _write_str(self.battery_threshold_path, str(clamped))
        return self.get_charge_limit()

    def get_panel_overdrive(self) -> bool:
        p = self._attr_path("panel_overdrive", "panel_od")
        return bool(_read_int(p, 1)) if p else False

    def set_panel_overdrive(self, enabled: bool) -> bool:
        p = self._attr_path("panel_overdrive", "panel_od")
        if p:
            _write_str(p, "1" if enabled else "0")
        return self.get_panel_overdrive()

    # ------------------------------------------------------------------
    # Live Telemetry (D3cold-aware so it never wakes sleeping dGPU!)
    # ------------------------------------------------------------------
    def get_telemetry(self) -> dict[str, Any]:
        cpu_temp = 0.0
        if self.hwmon_cpu_temp and (self.hwmon_cpu_temp / "temp1_input").exists():
            cpu_temp = round(_read_int(self.hwmon_cpu_temp / "temp1_input", 0) / 1000.0, 1)

        igpu_temp = 0.0
        if self.hwmon_igpu_temp and (self.hwmon_igpu_temp / "temp1_input").exists():
            igpu_temp = round(_read_int(self.hwmon_igpu_temp / "temp1_input", 0) / 1000.0, 1)

        cpu_rpm = 0
        gpu_rpm = 0
        if self.hwmon_asus:
            cpu_rpm = _read_int(self.hwmon_asus / "fan1_input", 0)
            gpu_rpm = _read_int(self.hwmon_asus / "fan2_input", 0)

        if self.nvidia_pci_dir is None or not self.nvidia_pci_dir.exists():
            power_state = "disabled"
        else:
            rt = _read_str(self.nvidia_pci_dir / "power" / "runtime_status", "")
            ps = _read_str(self.nvidia_pci_dir / "power_state", "")
            power_state = "sleeping" if (rt == "suspended" or ps == "D3cold") else "active"

        dgpu_temp: float | None = None
        dgpu_power: float | None = None

        if power_state == "active":
            now = time.monotonic()
            if now - self._nv_cache[0] >= 2.5 and not self._nv_inflight:
                self._nv_inflight = True
                threading.Thread(target=self._refresh_nv_cache_bg, daemon=True).start()
            dgpu_temp, dgpu_power = self._nv_cache[1], self._nv_cache[2]

        bat_pct = _read_int(self.battery_dir / "capacity", 100) if self.battery_dir else 100
        bat_status = (
            _read_str(self.battery_dir / "status", "Unknown") if self.battery_dir else "Unknown"
        )

        return {
            "cpu_temp": cpu_temp,
            "igpu_temp": igpu_temp,
            "dgpu_temp": dgpu_temp,
            "effective_gpu_temp": dgpu_temp if dgpu_temp is not None else igpu_temp,
            "dgpu_power_w": dgpu_power,
            "dgpu_state": power_state,
            "cpu_fan_rpm": cpu_rpm,
            "gpu_fan_rpm": gpu_rpm,
            "full_fan": self.is_full_fan_speed(),
            "battery_percent": bat_pct,
            "battery_status": bat_status,
            "profile": self.get_profile(),
        }

    def _refresh_nv_cache_bg(self) -> None:
        try:
            t_val, p_val = self._query_nvidia_smi()
            self._nv_cache = (time.monotonic(), t_val, p_val)
        finally:
            self._nv_inflight = False

    @staticmethod
    def _query_nvidia_smi() -> tuple[float | None, float | None]:
        try:
            proc = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=temperature.gpu,power.draw",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parts = [x.strip() for x in proc.stdout.splitlines()[0].split(",")]
                t = float(parts[0])
                w = float(parts[1]) if len(parts) > 1 and parts[1] != "[N/A]" else None
                return t, w
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        return None, None
