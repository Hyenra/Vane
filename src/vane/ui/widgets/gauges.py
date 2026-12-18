"""Clean, restrained hardware telemetry card with monochrome icon & subtle trend line."""

from __future__ import annotations

from collections import deque

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from ..theme import get_active_theme
from .icons import VectorIcon


class TelemetryArcCard(Gtk.Box):
    """Minimalist telemetry card (Linear / COSMIC / Activity Monitor style)."""

    def __init__(
        self,
        title: str,
        max_value: float = 100.0,
        icon_name: str = "cpu_chip",
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add_css_class("telemetry-card")
        self.set_hexpand(True)

        self._max_value = max_value
        self._value = 0.0
        self._history: deque[float] = deque(maxlen=40)

        # Row 1: Monochrome icon + Label + Compact status chip
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        self.icon_widget = VectorIcon(icon_name=icon_name, size=18)
        top_row.append(self.icon_widget)

        self.title_label = Gtk.Label(label=title, xalign=0.0)
        self.title_label.add_css_class("telem-title")
        self.title_label.set_hexpand(True)
        top_row.append(self.title_label)

        self.sub_label = Gtk.Label(label="", xalign=1.0)
        self.sub_label.add_css_class("telem-chip")
        self.sub_label.set_visible(False)
        top_row.append(self.sub_label)
        self.append(top_row)

        # Row 2: Crisp tabular metric
        self.value_label = Gtk.Label(label="--", xalign=0.0)
        self.value_label.add_css_class("telem-value")
        self.append(self.value_label)

        # Row 3: Restrained 24px trend sparkline using active theme accent
        self._spark_canvas = Gtk.DrawingArea()
        self._spark_canvas.set_content_height(24)
        self._spark_canvas.set_hexpand(True)
        self._spark_canvas.set_draw_func(self._on_draw_sparkline)
        self.append(self._spark_canvas)

    def set_title(self, title: str) -> None:
        self.title_label.set_text(title)

    def refresh_theme(self) -> None:
        t = get_active_theme()
        muted = (0.36, 0.39, 0.46) if t.is_light else (0.56, 0.60, 0.68)
        self.icon_widget.set_color(muted)
        self._spark_canvas.queue_draw()

    def update_metric(
        self,
        numeric_value: float,
        display_text: str,
        subtitle: str = "",
    ) -> None:
        clamped = max(0.0, min(self._max_value, numeric_value))
        self._value = clamped
        if not self._history:
            for _ in range(8):
                self._history.append(clamped)
        else:
            self._history.append(clamped)

        self.value_label.set_text(display_text)
        self.sub_label.set_text(subtitle)
        self.sub_label.set_visible(bool(subtitle))
        self._spark_canvas.queue_draw()

    def _on_draw_sparkline(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        t = get_active_theme()
        r, g, b = t.accent_rgb
        pad_x = 1.0
        pad_y = 2.0
        w = max(10.0, width - pad_x * 2.0)
        h = max(6.0, height - pad_y * 2.0)

        samples = list(self._history)
        if len(samples) < 2 or self._max_value <= 0:
            return

        n = len(samples)
        pts = [
            (
                pad_x + (idx / float(n - 1)) * w,
                pad_y + (1.0 - max(0.05, min(0.95, val / self._max_value))) * h,
            )
            for idx, val in enumerate(samples)
        ]

        # Subtle area fill
        cr.move_to(pts[0][0], pad_y + h)
        for px, py in pts:
            cr.line_to(px, py)
        cr.line_to(pts[-1][0], pad_y + h)
        cr.close_path()

        grad = cairo.LinearGradient(0, pad_y, 0, pad_y + h)
        grad.add_color_stop_rgba(0.0, r, g, b, 0.16 if not t.is_light else 0.14)
        grad.add_color_stop_rgba(1.0, r, g, b, 0.0)
        cr.set_source(grad)
        cr.fill()

        # Crisp thin line
        cr.set_line_width(1.5)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_source_rgba(r, g, b, 0.85)
        cr.move_to(pts[0][0], pts[0][1])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        cr.stroke()
