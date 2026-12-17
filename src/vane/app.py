"""GTK4 / Libadwaita single-instance application & user-session OSD agent."""

from __future__ import annotations

import logging
import sys
import threading
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
from gi.repository import Adw, GLib, Gio

from . import __app_id__
from .osd_bridge import OsdBridge
from .protocol import DaemonClient
from .ui.theme import apply_app_theme
from .ui.window import AsusControlWindow

log = logging.getLogger("vane")


class AsusControlApp(Adw.Application):
    """Single-instance desktop application + persistent hotkey/OSD listener."""

    def __init__(self) -> None:
        super().__init__(
            application_id=__app_id__,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.client = DaemonClient()
        self.osd = OsdBridge()
        self.window: AsusControlWindow | None = None
        self._bg_held = False
        self._stop_event = threading.Event()
        self._event_thread: threading.Thread | None = None

        self.add_main_option(
            "background",
            ord("b"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Start silently in background session mode (for control key & Wayland OSD)",
            None,
        )
        self.add_main_option(
            "toggle",
            ord("t"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Toggle main Vane window visibility",
            None,
        )

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        style_mgr = Adw.StyleManager.get_default()
        style_mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        apply_app_theme()

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self._quit_cleanly())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])

        self._start_daemon_subscriber()

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        options = command_line.get_options_dict()
        is_bg = options.contains("background")
        is_toggle = options.contains("toggle")

        if is_bg and not self._bg_held:
            self.hold()
            self._bg_held = True
            self._ensure_window(hide_on_close=True)
            log.info("Running in background Wayland session mode (OSD + Armoury Crate key ready)")
            return 0

        if is_toggle:
            self.toggle_window()
            return 0

        self.present_window()
        return 0

    def do_activate(self) -> None:
        self.present_window()

    def _ensure_window(self, hide_on_close: bool = True) -> AsusControlWindow:
        if self.window is None:
            self.window = AsusControlWindow(
                application=self,
                client=self.client,
                osd=self.osd,
                hide_on_close=hide_on_close,
            )
        return self.window

    def present_window(self) -> None:
        win = self._ensure_window(hide_on_close=True)
        win.refresh_full_state()
        win.set_visible(True)
        win.present()

    def toggle_window(self) -> None:
        win = self._ensure_window(hide_on_close=True)
        if win.get_visible() and win.is_active():
            win.set_visible(False)
        elif win.get_visible() and not win.is_active():
            # On Wayland compositors (e.g. cosmic-comp), remapping a fresh xdg_toplevel
            # guarantees bringing an occluded window to the current workspace & foreground.
            win.set_visible(False)
            GLib.timeout_add(25, self._remap_foreground)
        else:
            self.present_window()

    def _remap_foreground(self) -> bool:
        self.present_window()
        return False

    def _start_daemon_subscriber(self) -> None:
        if self._event_thread is not None:
            return

        def on_daemon_event(ev: dict[str, Any]) -> None:
            GLib.idle_add(self._handle_event_on_main_thread, ev)

        self._event_thread = threading.Thread(
            target=self.client.listen_events,
            args=(on_daemon_event, self._stop_event),
            daemon=True,
        )
        self._event_thread.start()

    def _handle_event_on_main_thread(self, ev: dict[str, Any]) -> bool:
        ev_type = ev.get("event")
        if ev_type == "toggle_ui":
            self.toggle_window()
        elif ev_type == "osd":
            self.osd.show_from_event(ev)
            if self.window is not None and self.window.get_visible():
                self.window.refresh_full_state()
        elif ev_type == "state_changed":
            if self.window is not None and self.window.get_visible():
                self.window.refresh_full_state()
        return False

    def _quit_cleanly(self) -> None:
        self._stop_event.set()
        self.osd.stop()
        if self._bg_held:
            self.release()
            self._bg_held = False
        self.quit()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    app = AsusControlApp()
    sys.exit(app.run(sys.argv))


if __name__ == "__main__":
    main()
