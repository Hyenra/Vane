"""Pure-Python Linux evdev monitor for ASUS WMI hotkeys.

Uses standard library `struct` + non-blocking `/dev/input/event*` readers
on asyncio so zero external Python packages are required, and hotkeys
work reliably regardless of Wayland compositor shortcut bindings or
fullscreen games.
"""

from __future__ import annotations

import asyncio
import glob
import logging
import os
import struct
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger("vaned.hotkeys")

# 64-bit Linux `struct input_event`: timeval (sec: l, usec: l), type: H, code: H, value: i
INPUT_EVENT_STRUCT = struct.Struct("@llHHi")
EV_KEY = 0x01

# Verified directly from kernel 7.3 `asus-nb-wmi.ko` (`asus_nb_wmi_keymap`) on FA507NU:
#   wmi 0x38 / 0x8b -> KEY_PROG3 (202): Dedicated top-left Armoury Crate / ROG key
#   wmi 0x86 / 0x8a -> KEY_PROG1 (148): MyASUS / ProArt control key
#   wmi 0xb3        -> KEY_PROG4 (203): Fn + F4 (and Fn + Left/Right) Aura lighting mode key
#   wmi 0xae        -> KEY_FN_F5 (470): Fn + F5 Fan / Performance mode key
#   wmi 0x9d        -> KEY_FN_F  (482): Alternative ASUS thermal profile key
# Note: Keyboard brightness (229/230), Mic mute (248), and Touchpad (530) are
# handled natively by COSMIC (`cosmic-osd`), so we do not emit duplicate OSDs for them.
KEY_PROG1 = 148
KEY_PROG3 = 202
KEY_PROG4 = 203
KEY_FN_F5 = 470
KEY_FN_F = 482

KEYCODE_TO_ACTION: dict[int, str] = {
    KEY_PROG3: "armoury_crate",
    KEY_PROG1: "armoury_crate",
    KEY_PROG4: "cycle_aura",
    KEY_FN_F5: "cycle_profile",
    KEY_FN_F: "cycle_profile",
}


class AsusHotkeyMonitor:
    """Non-exclusive evdev listener for `Asus WMI hotkeys` input devices."""

    def __init__(self, on_action: Callable[[str, int], None]) -> None:
        self._on_action = on_action
        self._open_fds: dict[str, int] = {}
        self._last_fire: dict[str, float] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._rescan_task: asyncio.Task[None] | None = None

    @staticmethod
    def discover_asus_event_paths() -> list[str]:
        matched: list[str] = []
        for sys_name in sorted(glob.glob("/sys/class/input/event*/device/name")):
            try:
                dev_name = Path(sys_name).read_text(encoding="utf-8").strip().lower()
            except OSError:
                continue
            if "asus wmi hotkeys" in dev_name or "asus-nb-wmi" in dev_name or "asus keyboard" in dev_name:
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
                log.info("Attached ASUS hotkey listener on %s", dev_path)
            except PermissionError:
                log.warning("Insufficient permission to open %s (daemon should run as root)", dev_path)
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
        for offset in range(0, len(data) - (len(data) % size), size):
            _sec, _usec, ev_type, code, value = INPUT_EVENT_STRUCT.unpack_from(data, offset)
            # value == 1 means key press (0 = release, 2 = autorepeat)
            if ev_type == EV_KEY and value == 1:
                action = KEYCODE_TO_ACTION.get(code)
                if action:
                    # Debounce duplicate WMI events within 140ms
                    prev = self._last_fire.get(action, 0.0)
                    if now - prev >= 0.14:
                        self._last_fire[action] = now
                        self._on_action(action, code)
