"""Model-aware Linux evdev monitor for ASUS laptop hardware hotkeys.

Automatically detects the laptop series (TUF Gaming, ROG Strix/Zephyrus/Flow,
Zenbook/Vivobook/ProArt, or Generic ASUS) from DMI board/product identifiers
and loads the exact physical keymap and UI shortcut labels for that model.
"""

from __future__ import annotations

import asyncio
import glob
import logging
import os
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("vaned.hotkeys")

INPUT_EVENT_STRUCT = struct.Struct("@llHHi")
EV_KEY = 0x01

# Linux kernel `asus-nb-wmi` / `hid-asus` keycodes
KEY_PROG1 = 148   # MyASUS / ProArt control key (wmi 0x86 / 0x8a)
KEY_PROG2 = 149   # Legacy Aura / ROG secondary key (wmi 0xfa / 0xbd)
KEY_PROG3 = 202   # Armoury Crate / ROG dedicated top-left key (wmi 0x38 / 0x8b)
KEY_PROG4 = 203   # Fn + F4 Aura lighting key (wmi 0xb3)
KEY_FN_F5 = 470   # Fn + F5 Fan / Performance mode key (wmi 0xae)
KEY_FN_F = 482    # Zenbook / Vivobook Fn + F Fan mode key (wmi 0x9d)


@dataclass(frozen=True)
class ModelHotkeyProfile:
    id: str
    display_name: str
    keymap: dict[int, str]
    labels: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "display_name": self.display_name,
            "labels": dict(self.labels),
        }


MODEL_HOTKEY_PROFILES: dict[str, ModelHotkeyProfile] = {
    "tuf": ModelHotkeyProfile(
        id="tuf",
        display_name="ASUS TUF Gaming (A15 / A16 / F15 / F16)",
        keymap={
            KEY_PROG3: "armoury_crate",
            KEY_PROG4: "cycle_aura",
            KEY_FN_F5: "cycle_profile",
        },
        labels={
            "open_app": "Armoury Crate",
            "fan_mode": "Fn + F5",
            "aura_mode": "Fn + F4",
            "kbd_bright": "Fn + ↑ / ↓",
        },
    ),
    "rog": ModelHotkeyProfile(
        id="rog",
        display_name="ASUS ROG (Zephyrus / Strix / Scar / Flow)",
        keymap={
            KEY_PROG3: "armoury_crate",
            KEY_PROG1: "armoury_crate",
            KEY_PROG4: "cycle_aura",
            KEY_PROG2: "cycle_aura",
            KEY_FN_F5: "cycle_profile",
        },
        labels={
            "open_app": "ROG Key",
            "fan_mode": "Fn + F5",
            "aura_mode": "Fn + F4",
            "kbd_bright": "Fn + F2 / F3",
        },
    ),
    "zenbook": ModelHotkeyProfile(
        id="zenbook",
        display_name="ASUS Zenbook / Vivobook / ProArt",
        keymap={
            KEY_PROG1: "armoury_crate",
            KEY_PROG3: "armoury_crate",
            KEY_FN_F: "cycle_profile",
            KEY_FN_F5: "cycle_profile",
            KEY_PROG4: "cycle_aura",
        },
        labels={
            "open_app": "MyASUS / ProArt",
            "fan_mode": "Fn + F",
            "aura_mode": "Fn + F4",
            "kbd_bright": "Fn + F7",
        },
    ),
    "generic": ModelHotkeyProfile(
        id="generic",
        display_name="Generic ASUS Laptop",
        keymap={
            KEY_PROG3: "armoury_crate",
            KEY_PROG1: "armoury_crate",
            KEY_PROG4: "cycle_aura",
            KEY_FN_F5: "cycle_profile",
            KEY_FN_F: "cycle_profile",
        },
        labels={
            "open_app": "Control Key",
            "fan_mode": "Fn + F5 / Fn + F",
            "aura_mode": "Fn + F4",
            "kbd_bright": "Fn + Kbd",
        },
    ),
}


def detect_model_hotkey_profile(
    product_name: str = "", board_name: str = ""
) -> ModelHotkeyProfile:
    """Detect the best-matching hardware hotkey profile from DMI strings."""
    if not product_name:
        try:
            product_name = Path("/sys/class/dmi/id/product_name").read_text(encoding="utf-8").strip()
        except OSError:
            product_name = ""
    if not board_name:
        try:
            board_name = Path("/sys/class/dmi/id/board_name").read_text(encoding="utf-8").strip()
        except OSError:
            board_name = ""

    combined = f"{product_name} {board_name}".upper()
    if "TUF" in combined or board_name.upper().startswith(("FA5", "FA6", "FX5", "FX6")):
        return MODEL_HOTKEY_PROFILES["tuf"]
    if any(tok in combined for tok in ("ROG", "ZEPHYRUS", "STRIX", "SCAR", "FLOW")) or board_name.upper().startswith(
        ("GA4", "GA5", "GA6", "GU6", "GX6", "G51", "G53", "G61", "G63", "G71", "G73", "G81", "G83", "GV3")
    ):
        return MODEL_HOTKEY_PROFILES["rog"]
    if any(tok in combined for tok in ("ZENBOOK", "VIVOBOOK", "PROART", "EXPERTBOOK")) or board_name.upper().startswith(
        ("UX", "UM", "UP", "M3", "M5", "X1", "H76", "PX1", "B9")
    ):
        return MODEL_HOTKEY_PROFILES["zenbook"]
    return MODEL_HOTKEY_PROFILES["generic"]


def resolve_hotkey_profile(profile_setting: str = "auto") -> ModelHotkeyProfile:
    if profile_setting in MODEL_HOTKEY_PROFILES:
        return MODEL_HOTKEY_PROFILES[profile_setting]
    return detect_model_hotkey_profile()


class AsusHotkeyMonitor:
    """Non-exclusive evdev listener supporting model-specific ASUS WMI & HID hotkeys."""

    def __init__(
        self,
        on_action: Callable[[str, int], None],
        profile_setting: str = "auto",
    ) -> None:
        self._on_action = on_action
        self._profile = resolve_hotkey_profile(profile_setting)
        self._open_fds: dict[str, int] = {}
        self._last_fire: dict[str, float] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._rescan_task: asyncio.Task[None] | None = None

    @property
    def profile(self) -> ModelHotkeyProfile:
        return self._profile

    def set_profile_setting(self, profile_setting: str) -> ModelHotkeyProfile:
        self._profile = resolve_hotkey_profile(profile_setting)
        log.info("Active hotkey profile set to: %s", self._profile.display_name)
        return self._profile

    @staticmethod
    def discover_asus_event_paths() -> list[str]:
        matched: list[str] = []
        for sys_name in sorted(glob.glob("/sys/class/input/event*/device/name")):
            try:
                dev_name = Path(sys_name).read_text(encoding="utf-8").strip().lower()
            except OSError:
                continue
            if any(
                k in dev_name
                for k in (
                    "asus wmi hotkeys",
                    "asus-nb-wmi",
                    "asus keyboard",
                    "asus rog",
                    "n-key device",
                )
            ):
                event_basename = Path(sys_name).parent.parent.name
                dev_node = f"/dev/input/{event_basename}"
                if os.path.exists(dev_node):
                    matched.append(dev_node)
        return matched

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._attach_available()
        self._rescan_task = asyncio.create_task(self._periodic_rescan())

    async def stop(self) -> None:
        if self._rescan_task:
            self._rescan_task.cancel()
        for path, fd in list(self._open_fds.items()):
            self._detach(path, fd)

    def _attach_available(self) -> None:
        if not self._loop:
            return
        for dev_path in self.discover_asus_event_paths():
            if dev_path in self._open_fds:
                continue
            try:
                fd = os.open(dev_path, os.O_RDONLY | os.O_NONBLOCK)
                self._open_fds[dev_path] = fd
                self._loop.add_reader(fd, self._on_fd_readable, dev_path, fd)
                log.info(
                    "Attached hotkey listener (%s) on %s",
                    self._profile.id,
                    dev_path,
                )
            except PermissionError:
                log.warning("Insufficient permission to open %s", dev_path)
            except OSError as exc:
                log.warning("Could not open %s: %s", dev_path, exc)

    def _detach(self, dev_path: str, fd: int) -> None:
        if self._loop:
            try:
                self._loop.remove_reader(fd)
            except Exception:
                pass
        try:
            os.close(fd)
        except OSError:
            pass
        self._open_fds.pop(dev_path, None)

    async def _periodic_rescan(self) -> None:
        while True:
            await asyncio.sleep(10.0)
            self._attach_available()

    def _on_fd_readable(self, dev_path: str, fd: int) -> None:
        size = INPUT_EVENT_STRUCT.size
        try:
            data = os.read(fd, size * 32)
        except BlockingIOError:
            return
        except OSError:
            log.info("Input device %s disconnected; detaching", dev_path)
            self._detach(dev_path, fd)
            return

        if not data:
            self._detach(dev_path, fd)
            return

        now = time.monotonic()
        keymap = self._profile.keymap
        for offset in range(0, len(data) - (len(data) % size), size):
            _sec, _usec, ev_type, code, value = INPUT_EVENT_STRUCT.unpack_from(data, offset)
            if ev_type == EV_KEY and value == 1:
                action = keymap.get(code)
                if action:
                    prev = self._last_fire.get(action, 0.0)
                    if now - prev >= 0.14:
                        self._last_fire[action] = now
                        self._on_action(action, code)
