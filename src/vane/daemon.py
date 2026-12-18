"""Privileged system service (`vaned`) for Vane.

Responsibilities:
1. Applies saved power profile, custom 8-point fan curves, TUF RGB Aura state,
   battery charge threshold, panel overdrive, and deferred Eco GPU mode at boot.
2. Monitors `Asus WMI hotkeys` directly via evdev so the Armoury Crate key,
   Fn+F5 Fan Mode key, Fn+F4 Aura key, and brightness keys always respond.
3. Monitors kernel sysfs changes (e.g. hardware EC brightness or desktop power
   menu profile changes) and broadcasts instant OSD / UI sync events over
   `/run/vane/daemon.sock`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
from pathlib import Path
from typing import Any

from .hardware.hotkeys import AsusHotkeyMonitor
from .hardware.sysfs import AsusHardware
from .models import AuraConfig, PROFILES, PersistentConfig, ProfileFanConfig
from .protocol import DEFAULT_SOCKET_PATH

log = logging.getLogger("vaned")


class AsusControlDaemon:
    def __init__(self, socket_path: str, config_path: str) -> None:
        self.socket_path = socket_path
        self.config_path = Path(config_path)
        self.hw = AsusHardware()
        self.config = self._load_or_init_config()
        self.hotkeys = AsusHotkeyMonitor(
            self._handle_hotkey, profile_setting=self.config.hotkey_profile
        )
        self._subscribers: set[asyncio.StreamWriter] = set()
        self._server: asyncio.AbstractServer | None = None
        self._watch_task: asyncio.Task[None] | None = None
        self._last_hw_profile = self.hw.get_profile()
        self._last_hw_brightness = self.hw.get_kbd_brightness()
        self._suppress_hw_watch_until = 0.0

    def _load_or_init_config(self) -> PersistentConfig:
        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                return PersistentConfig.from_dict(raw)
            except Exception as exc:
                log.warning("Failed to parse %s (%s), creating fresh config", self.config_path, exc)

        # Seed initial config from live hardware state
        cfg = PersistentConfig(
            profile=self.hw.get_profile(),
            charge_limit=self.hw.get_charge_limit(),
            panel_overdrive=self.hw.get_panel_overdrive(),
            desired_gpu_mode=self.hw.get_gpu_status()["mode"],
        )
        cfg.aura.brightness = self.hw.get_kbd_brightness()
        hw_fc = self.hw.read_hardware_fan_curves()
        if hw_fc.get("supported") and hw_fc.get("cpu"):
            cfg.fan_curves[cfg.profile] = ProfileFanConfig(
                enabled=bool(hw_fc.get("enabled", False)),
                cpu=hw_fc["cpu"],
                gpu=hw_fc["gpu"],
            )
        self._save_config(cfg)
        return cfg

    def _save_config(self, cfg: PersistentConfig | None = None) -> None:
        target = cfg or self.config
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.config_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(target.to_dict(), indent=2), encoding="utf-8")
            tmp.replace(self.config_path)
        except OSError as exc:
            log.warning("Could not save config to %s: %s", self.config_path, exc)

    def apply_boot_state(self) -> None:
        """Restore user hardware settings cleanly at daemon startup."""
        try:
            if self.config.desired_gpu_mode == "eco":
                cur_gpu = self.hw.get_gpu_status()
                if cur_gpu["mode"] != "eco" and cur_gpu["mux_raw"] == 1:
                    self.hw.set_gpu_mode("eco")
        except Exception as exc:
            log.warning("Boot GPU restore skipped: %s", exc)

        try:
            self.hw.set_profile(self.config.profile)
            self._apply_profile_fan_curve(self.config.profile)
        except Exception as exc:
            log.warning("Boot profile/fan restore skipped: %s", exc)

        try:
            self.hw.apply_aura(self.config.aura)
        except Exception as exc:
            log.warning("Boot Aura restore skipped: %s", exc)

        try:
            self.hw.set_charge_limit(self.config.charge_limit)
            self.hw.set_panel_overdrive(self.config.panel_overdrive)
        except Exception as exc:
            log.warning("Boot battery/panel restore skipped: %s", exc)

        self._last_hw_profile = self.hw.get_profile()
        self._last_hw_brightness = self.hw.get_kbd_brightness()

    def _apply_profile_fan_curve(self, profile: str) -> dict[str, Any]:
        fc = self.config.fan_curves.get(profile)
        if not fc:
            return self.hw.read_hardware_fan_curves()
        return self.hw.apply_fan_curves(fc.enabled, fc.cpu, fc.gpu)

    # ------------------------------------------------------------------
    # Hotkey & Hardware Watcher
    # ------------------------------------------------------------------
    def _handle_hotkey(self, action: str, code: int) -> None:
        log.info("Hotkey triggered: %s (code=%d)", action, code)
        asyncio.create_task(self._dispatch_hotkey_async(action))

    async def _dispatch_hotkey_async(self, action: str) -> None:
        loop = asyncio.get_running_loop()
        if action == "armoury_crate":
            await self._broadcast({"event": "toggle_ui"})

        elif action == "cycle_profile":
            # Wait 45ms to check if kernel/EC already stepped platform-profile itself
            prev = self._last_hw_profile
            await asyncio.sleep(0.045)
            live = self.hw.get_profile()
            if live != prev:
                target = live
            else:
                idx = PROFILES.index(prev) if prev in PROFILES else 0
                target = PROFILES[(idx + 1) % len(PROFILES)]

            self._suppress_hw_watch_until = loop.time() + 0.5
            applied = self.hw.set_profile(target)
            self.config.profile = applied
            fc_state = self._apply_profile_fan_curve(applied)
            self._last_hw_profile = applied
            self._save_config()
            await self._broadcast(
                {
                    "event": "osd",
                    "kind": "profile",
                    "profile": applied,
                    "custom_curve": bool(fc_state.get("enabled", False)),
                }
            )

        elif action == "cycle_aura":
            next_mode = (self.config.aura.mode + 1) % 4
            self.config.aura.mode = next_mode
            if self.config.aura.brightness == 0:
                self.config.aura.brightness = 2
            self._suppress_hw_watch_until = loop.time() + 0.4
            self.hw.apply_aura(self.config.aura)
            self._last_hw_brightness = self.config.aura.brightness
            self._save_config()
            await self._broadcast(
                {
                    "event": "osd",
                    "kind": "aura",
                    "aura": self.config.aura.to_dict(),
                }
            )

        elif action in ("kbd_bright_up", "kbd_bright_down"):
            await asyncio.sleep(0.04)
            live_b = self.hw.get_kbd_brightness()
            if live_b == self._last_hw_brightness:
                delta = 1 if action == "kbd_bright_up" else -1
                live_b = self.hw.set_kbd_brightness(self._last_hw_brightness + delta)
            self._suppress_hw_watch_until = loop.time() + 0.4
            self._last_hw_brightness = live_b
            self.config.aura.brightness = live_b
            self._save_config()
            await self._broadcast(
                {
                    "event": "osd",
                    "kind": "brightness",
                    "brightness": live_b,
                    "max_brightness": 3,
                }
            )

        elif action == "touchpad_toggle":
            await self._broadcast({"event": "osd", "kind": "touchpad"})

        elif action == "mic_mute":
            await self._broadcast({"event": "osd", "kind": "mic_mute"})

    async def _watch_sysfs_changes(self) -> None:
        """Detect kernel/EC profile changes at 60ms (0.08ms in-RAM read) & brightness at 480ms."""
        loop = asyncio.get_running_loop()
        tick = 0
        while True:
            await asyncio.sleep(0.06)
            tick += 1
            if loop.time() < self._suppress_hw_watch_until:
                continue

            cur_prof = self.hw.get_profile()
            if cur_prof != self._last_hw_profile:
                self._last_hw_profile = cur_prof
                self.config.profile = cur_prof
                if self.hw.is_full_fan_speed():
                    self.hw.set_full_fan_speed(False)
                fc_state = self._apply_profile_fan_curve(cur_prof)
                self._save_config()
                await self._broadcast(
                    {
                        "event": "osd",
                        "kind": "profile",
                        "profile": cur_prof,
                        "custom_curve": bool(fc_state.get("enabled", False)),
                        "full_fan": bool(fc_state.get("full_fan", False)),
                    }
                )

            if tick % 8 == 0:
                cur_bright = self.hw.get_kbd_brightness()
                if cur_bright != self._last_hw_brightness:
                    self._last_hw_brightness = cur_bright
                    self.config.aura.brightness = cur_bright
                    self._save_config()
                    # Sync open UI silently without overlapping COSMIC's native cosmic-osd
                    await self._broadcast({"event": "state_changed"})

    # ------------------------------------------------------------------
    # Unix Domain Socket Server
    # ------------------------------------------------------------------
    async def _broadcast(self, message: dict[str, Any]) -> None:
        if not self._subscribers:
            return
        raw = (json.dumps(message) + "\n").encode("utf-8")
        stale: list[asyncio.StreamWriter] = []
        for writer in list(self._subscribers):
            try:
                writer.write(raw)
                await writer.drain()
            except OSError:
                stale.append(writer)
        for w in stale:
            self._subscribers.discard(w)

    def _get_full_state(self) -> dict[str, Any]:
        return {
            "device": self.hw.get_device_info(),
            "config": self.config.to_dict(),
            "gpu": self.hw.get_gpu_status(),
            "hotkey_profile": self.hotkeys.profile.to_dict(),
            "hardware_curves": self.hw.read_hardware_fan_curves(),
            "telemetry": self.hw.get_telemetry(),
        }

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        is_sub = False
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                req = json.loads(line.decode("utf-8"))
                action = req.get("action", "")
                params = req.get("params") or {}

                if action == "subscribe":
                    is_sub = True
                    self._subscribers.add(writer)
                    ack = json.dumps({"ok": True, "subscribed": True}) + "\n"
                    writer.write(ack.encode("utf-8"))
                    await writer.drain()
                    # Hold connection open until client disconnects
                    while await reader.read(1024):
                        pass
                    break

                resp_data = await self._execute_rpc(action, params)
                out = json.dumps({"ok": True, "data": resp_data}) + "\n"
                writer.write(out.encode("utf-8"))
                await writer.drain()
        except Exception as exc:
            if not is_sub:
                try:
                    err = json.dumps({"ok": False, "error": str(exc)}) + "\n"
                    writer.write(err.encode("utf-8"))
                    await writer.drain()
                except OSError:
                    pass
        finally:
            self._subscribers.discard(writer)
            try:
                writer.close()
                await writer.wait_closed()
            except OSError:
                pass

    async def _execute_rpc(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        loop = asyncio.get_running_loop()

        if action == "get_state":
            return self._get_full_state()

        if action == "get_telemetry":
            return self.hw.get_telemetry()

        if action == "set_language":
            lang = params.get("language", "tr")
            if lang in ("tr", "en"):
                self.config.language = lang
                self._save_config()
            return {"language": self.config.language}

        if action == "set_app_prefs":
            if "theme" in params:
                self.config.theme = str(params["theme"])
            if "sidebar_collapsed" in params:
                self.config.sidebar_collapsed = bool(params["sidebar_collapsed"])
            if "hotkey_profile" in params:
                self.config.hotkey_profile = str(params["hotkey_profile"])
                self.hotkeys.set_profile_setting(self.config.hotkey_profile)
            self._save_config()
            await self._broadcast({"event": "state_changed"})
            return {
                "theme": self.config.theme,
                "sidebar_collapsed": self.config.sidebar_collapsed,
                "hotkey_profile": self.hotkeys.profile.to_dict(),
            }

        if action == "set_profile":
            prof = params["profile"]
            self._suppress_hw_watch_until = loop.time() + 0.5
            applied = self.hw.set_profile(prof)
            self.config.profile = applied
            fc_state = self._apply_profile_fan_curve(applied)
            self._last_hw_profile = applied
            self._save_config()
            if params.get("show_osd", True):
                await self._broadcast(
                    {
                        "event": "osd",
                        "kind": "profile",
                        "profile": applied,
                        "custom_curve": bool(fc_state.get("enabled", False)),
                    }
                )
            else:
                await self._broadcast({"event": "state_changed"})
            return {"profile": applied, "fan_curve": fc_state}

        if action == "set_fan_curve":
            prof = params.get("profile", self.config.profile)
            if prof not in PROFILES:
                prof = self.config.profile
            activate_profile = bool(params.get("activate_profile", False))
            if activate_profile and prof != self.config.profile:
                self._suppress_hw_watch_until = loop.time() + 0.35
                applied_p = self.hw.set_profile(prof)
                self.config.profile = applied_p
                self._last_hw_profile = applied_p
                prof = applied_p

            fc = ProfileFanConfig.from_dict(
                {
                    "enabled": params.get("enabled", True),
                    "cpu": params.get("cpu"),
                    "gpu": params.get("gpu"),
                },
                prof,
            )
            self.config.fan_curves[prof] = fc
            self._save_config()
            hw_res = (
                self._apply_profile_fan_curve(prof)
                if prof == self.config.profile
                else fc.to_dict()
            )
            await self._broadcast({"event": "state_changed"})
            return {"profile": prof, "fan_curve": fc.to_dict(), "hardware": hw_res}

        if action == "set_full_fan":
            enable_full = bool(params.get("enabled", True))
            if enable_full:
                active = self.hw.set_full_fan_speed(True)
            else:
                self.hw.set_full_fan_speed(False)
                self._apply_profile_fan_curve(self.config.profile)
                active = self.hw.is_full_fan_speed()
            if params.get("show_osd", False):
                await self._broadcast(
                    {
                        "event": "osd",
                        "kind": "profile",
                        "profile": self.config.profile,
                        "custom_curve": self.config.fan_curves[self.config.profile].enabled,
                        "full_fan": active,
                    }
                )
            else:
                await self._broadcast({"event": "state_changed"})
            return {"full_fan": active}

        if action == "reset_fan_curve_bios":
            prof = params.get("profile", self.config.profile)
            if prof == self.config.profile:
                hw_fc = self.hw.reset_fan_curves_to_bios()
                if hw_fc.get("cpu"):
                    self.config.fan_curves[prof] = ProfileFanConfig(
                        enabled=False, cpu=hw_fc["cpu"], gpu=hw_fc["gpu"]
                    )
                else:
                    self.config.fan_curves[prof].enabled = False
            else:
                self.config.fan_curves[prof].enabled = False
            self._save_config()
            await self._broadcast({"event": "state_changed"})
            return {"profile": prof, "fan_curve": self.config.fan_curves[prof].to_dict()}

        if action == "set_aura":
            merged = self.config.aura.to_dict()
            merged.update(params)
            self.config.aura = AuraConfig.from_dict(merged)
            self._suppress_hw_watch_until = loop.time() + 0.4
            self.hw.apply_aura(self.config.aura)
            self._last_hw_brightness = self.config.aura.brightness
            self._save_config()
            if params.get("show_osd", False):
                await self._broadcast(
                    {"event": "osd", "kind": "aura", "aura": self.config.aura.to_dict()}
                )
            else:
                await self._broadcast({"event": "state_changed"})
            return {"aura": self.config.aura.to_dict()}

        if action == "set_gpu_mode":
            mode = params["mode"]
            self.config.desired_gpu_mode = mode
            res = self.hw.set_gpu_mode(mode)
            self._save_config()
            await self._broadcast(
                {"event": "osd", "kind": "gpu", "mode": mode, "gpu": res}
            )
            return res

        if action == "set_charge_limit":
            lim = self.hw.set_charge_limit(int(params["limit"]))
            self.config.charge_limit = lim
            self._save_config()
            await self._broadcast({"event": "state_changed"})
            return {"charge_limit": lim}

        if action == "set_panel_overdrive":
            od = self.hw.set_panel_overdrive(bool(params["enabled"]))
            self.config.panel_overdrive = od
            self._save_config()
            await self._broadcast({"event": "state_changed"})
            return {"panel_overdrive": od}

        if action == "trigger_test_osd":
            await self._broadcast(
                {
                    "event": "osd",
                    "kind": "profile",
                    "profile": self.config.profile,
                    "custom_curve": self.config.fan_curves[self.config.profile].enabled,
                }
            )
            return {"sent": True}

        if action == "toggle_ui":
            await self._broadcast({"event": "toggle_ui"})
            return {"sent": True}

        raise ValueError(f"Unknown action: {action}")

    async def run(self) -> None:
        sock_p = Path(self.socket_path)
        sock_p.parent.mkdir(parents=True, exist_ok=True)
        if sock_p.exists():
            sock_p.unlink()

        self.apply_boot_state()
        await self.hotkeys.start()
        self._watch_task = asyncio.create_task(self._watch_sysfs_changes())

        self._server = await asyncio.start_unix_server(
            self._handle_client, path=self.socket_path
        )
        os.chmod(self.socket_path, 0o666)
        log.info("vaned listening on %s", self.socket_path)

        stop_ev = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop_ev.set)

        await stop_ev.wait()
        log.info("Shutting down vaned...")
        if self._watch_task:
            self._watch_task.cancel()
        await self.hotkeys.stop()
        self._server.close()
        await self._server.wait_closed()
        if sock_p.exists():
            sock_p.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description="Vane Hardware & Hotkey System Daemon")
    parser.add_argument("--socket", default=DEFAULT_SOCKET_PATH)
    parser.add_argument(
        "--config",
        default=os.environ.get("VANE_CONFIG", "/etc/vane/config.json"),
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    daemon = AsusControlDaemon(socket_path=args.socket, config_path=args.config)
    asyncio.run(daemon.run())


if __name__ == "__main__":
    main()
