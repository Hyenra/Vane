"""Python bridge to the native Wayland Layer-Shell `vane-osd` helper."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from .i18n import i18n
from .models import AURA_MODES

log = logging.getLogger("vane.osd")

PROFILE_STYLE: dict[str, tuple[str, str, str]] = {
    "quiet": ("fan_quiet", "#38BDF8", "profile_quiet"),
    "balanced": ("fan_balanced", "#10B981", "profile_balanced"),
    "performance": ("fan_turbo", "#F97316", "profile_performance"),
}


class OsdBridge:
    """Manages persistent native Wayland Layer-Shell OSD subprocess."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._bin_path = self._locate_binary()

    @staticmethod
    def _locate_binary() -> str | None:
        # 1. Environment override
        env_bin = os.environ.get("VANE_OSD_BIN")
        if env_bin and os.path.isfile(env_bin) and os.access(env_bin, os.X_OK):
            return env_bin

        # 2. Local repo build (`native/osd/vane-osd`)
        repo_root = Path(__file__).resolve().parents[2]
        local_bin = repo_root / "native" / "osd" / "vane-osd"
        if local_bin.is_file() and os.access(local_bin, os.X_OK):
            return str(local_bin)

        # 3. System installation (`/usr/lib/vane/vane-osd` or PATH)
        sys_bin = Path("/usr/lib/vane/vane-osd")
        if sys_bin.is_file() and os.access(sys_bin, os.X_OK):
            return str(sys_bin)

        return shutil.which("vane-osd")

    def _ensure_process(self) -> bool:
        if self._proc is not None and self._proc.poll() is None:
            return True
        if not self._bin_path or not os.environ.get("WAYLAND_DISPLAY"):
            return False
        try:
            self._proc = subprocess.Popen(
                [self._bin_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            return True
        except OSError as exc:
            log.warning("Failed to launch native OSD helper: %s", exc)
            self._proc = None
            return False

    def show(
        self,
        icon: str,
        hex_color: str,
        title: str,
        subtitle: str,
        level: int = -1,
    ) -> None:
        safe_title = title.replace("|", "/").replace("\n", " ")
        safe_sub = subtitle.replace("|", "/").replace("\n", " ")
        cmd = f"SHOW|{icon}|{hex_color}|{safe_title}|{safe_sub}|{level}\n"
        with self._lock:
            if self._ensure_process() and self._proc and self._proc.stdin:
                try:
                    self._proc.stdin.write(cmd)
                    self._proc.stdin.flush()
                except OSError:
                    self._proc = None

    def show_from_event(self, ev: dict[str, Any]) -> None:
        kind = ev.get("kind", "")
        if kind == "profile":
            if ev.get("full_fan"):
                self.show(
                    "fan_turbo",
                    "#EF4444",
                    i18n.t("osd_profile_title").upper(),
                    i18n.t("osd_full_fan"),
                    -1,
                )
                return
            prof = ev.get("profile", "balanced")
            icon, color, key = PROFILE_STYLE.get(prof, PROFILE_STYLE["balanced"])
            label = i18n.t(key)
            if ev.get("custom_curve"):
                label = f"{label}  •  {i18n.t('fan_custom_active')}"
            self.show(icon, color, i18n.t("osd_profile_title").upper(), label, -1)

        elif kind == "aura":
            aura = ev.get("aura") or {}
            mode_idx = int(aura.get("mode", 0))
            mode_key = dict(AURA_MODES).get(mode_idx, "aura_static")
            r = int(aura.get("red", 235))
            g = int(aura.get("green", 240))
            b = int(aura.get("blue", 255))
            hex_col = "#A855F7" if mode_idx == 2 else f"#{r:02X}{g:02X}{b:02X}"
            self.show("aura", hex_col, i18n.t("osd_aura_title").upper(), i18n.t(mode_key), -1)

        elif kind == "brightness":
            b_lvl = max(0, min(3, int(ev.get("brightness", 0))))
            label = i18n.t(f"bright_{b_lvl}")
            pct = int(round(b_lvl * 100 / 3))
            self.show(
                "brightness",
                "#EBF0FF" if b_lvl > 0 else "#64748B",
                i18n.t("osd_brightness_title").upper(),
                f"{label} ({pct}%)",
                pct,
            )

        elif kind == "gpu":
            mode = ev.get("mode", "hybrid")
            color_map = {"eco": "#10B981", "hybrid": "#38BDF8", "ultimate": "#F59E0B"}
            key_map = {"eco": "gpu_eco", "hybrid": "gpu_hybrid", "ultimate": "gpu_ultimate"}
            self.show(
                "gpu",
                color_map.get(mode, "#38BDF8"),
                i18n.t("osd_gpu_title").upper(),
                i18n.t(key_map.get(mode, "gpu_hybrid")),
                -1,
            )

        elif kind == "touchpad":
            self.show("status", "#38BDF8", "VANE", i18n.t("osd_touchpad_on"), -1)

        elif kind == "mic_mute":
            self.show("status", "#F43F5E", "VANE", i18n.t("osd_mic_muted"), -1)

    def stop(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    if self._proc.stdin:
                        self._proc.stdin.write("QUIT\n")
                        self._proc.stdin.flush()
                    self._proc.terminate()
                except OSError:
                    pass
            self._proc = None
