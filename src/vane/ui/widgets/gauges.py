"""Flagship NZXT CAM / ProArt style telemetry card with duotone icon, radial arc & live sparkline."""

from __future__ import annotations

from collections import deque
import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from .icons import VectorIcon


class TelemetryArcCard(Gtk.Box):
    """Hardware telemetry module with duotone icon, large metric, radial gauge & 60s sparkline."""

    def __init__(
        self,
        title: str,
        max_value: float = 100.0,
        accent_rgb: tuple[float, float, float] = (0.22, 0.74, 0.97),
        icon_name: str = "cpu_chip",
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add_css_class("telemetry-card")
        self.set_hexpand(True)

        self._max_value = max_value
        self._value = 0.0
        self._accent = accent_rgb
        self._icon_name = icon_name
        self._history: deque[float] = deque(maxlen=44)

        # Row 1: Duotone hardware glyph + Title + Status chip
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        self.icon_widget = VectorIcon(
            icon_name=icon_name, size=32, accent_rgb=accent_rgb, badge=True
        )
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

        # Row 2: Giant tabular readout + Mini radial progress ring
        mid_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mid_row.set_valign(Gtk.Align.CENTER)

        self.value_label = Gtk.Label(label="--", xalign=0.0)
        self.value_label.set_hexpand(True)
        self.value_label.set_markup(
            '<span size="16500" weight="heavy" foreground="#f5f8ff">--</span>'
        )
        mid_row.append(self.value_label)

        self._ring_canvas = Gtk.DrawingArea()
        self._ring_canvas.set_content_width(38)
        self._ring_canvas.set_content_height(38)
        self._ring_canvas.set_valign(Gtk.Align.CENTER)
        self._ring_canvas.set_draw_func(self._on_draw_ring)
        mid_row.append(self._ring_canvas)
        self.append(mid_row)

        # Row 3: Live 60-second rolling gradient area sparkline
        self._spark_canvas = Gtk.DrawingArea()
        self._spark_canvas.set_content_height(32)
        self._spark_canvas.set_hexpand(True)
        self._spark_canvas.set_draw_func(self._on_draw_sparkline)
        self.append(self._spark_canvas)

    def set_title(self, title: str) -> None:
        self.title_label.set_text(title)

    def update_metric(
        self,
        numeric_value: float,
        display_text: str,
        subtitle: str = "",
        accent_rgb: tuple[float, float, float] | None = None,
    ) -> None:
        clamped = max(0.0, min(self._max_value, numeric_value))
        self._value = clamped
        if not self._history:
            # Seed subtle baseline so sparkline renders immediately on launch
            for _ in range(8):
                self._history.append(clamped)
        else:
            self._history.append(clamped)

        if accent_rgb is not None:
            self._accent = accent_rgb
            self.icon_widget.set_accent(accent_rgb)

        if self._icon_name == "fan_turbine":
            self.icon_widget.set_fan_rpm(int(round(numeric_value)))

        escaped = display_text.replace("&", "&amp;")
        self.value_label.set_markup(
            f'<span size="16000" weight="heavy" foreground="#f5f8ff">{escaped}</span>'
        )
        self.sub_label.set_text(subtitle)
        self.sub_label.set_visible(bool(subtitle))
        self._ring_canvas.queue_draw()
        self._spark_canvas.queue_draw()

    def _on_draw_ring(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        cx = width / 2.0
        cy = height / 2.0
        radius = min(width, height) / 2.0 - 3.5
        start_ang = math.radians(135.0)
        sweep = math.radians(270.0)

        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(3.4)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
        cr.arc(cx, cy, radius, start_ang, start_ang + sweep)
        cr.stroke()

        ratio = 0.0 if self._max_value <= 0 else max(0.0, min(1.0, self._value / self._max_value))
        r, g, b = self._accent
        if ratio > 0.005:
            cr.set_source_rgba(r, g, b, 0.96)
            cr.arc(cx, cy, radius, start_ang, start_ang + sweep * ratio)
            cr.stroke()

        # Percentage readout inside mini ring
        pct_txt = f"{int(round(ratio * 100))}"
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.5)
        ext = cr.text_extents(pct_txt)
        cr.set_source_rgba(0.82, 0.86, 0.95, 0.88)
        cr.move_to(cx - ext.width / 2.0, cy + 3.0)
        cr.show_text(pct_txt)

    def _on_draw_sparkline(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        r, g, b = self._accent
        pad_x = 2.0
        pad_y = 3.0
        w = max(10.0, width - pad_x * 2.0)
        h = max(8.0, height - pad_y * 2.0)

        # Subtle baseline track
        cr.set_line_width(1.0)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.05)
        cr.move_to(pad_x, pad_y + h)
        cr.line_to(pad_x + w, pad_y + h)
        cr.stroke()

        samples = list(self._history)
        if len(samples) < 2 or self._max_value <= 0:
            return

        n = len(samples)
        pts: list[tuple[float, float]] = []
        for idx, val in enumerate(samples):
            nx = idx / float(n - 1)
            ny = max(0.04, min(0.96, val / self._max_value))
            pts.append((pad_x + nx * w, pad_y + (1.0 - ny) * h))

        # Smooth midpoint quadratic spline path
        def trace_smooth_curve() -> None:
            cr.move_to(pts[0][0], pts[0][1])
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                mx = (x0 + x1) / 2.0
                my = (y0 + y1) / 2.0
                cr.curve_to(x0, y0, x0, y0, mx, my)
            cr.line_to(pts[-1][0], pts[-1][1])

        # Area fill under sparkline
        cr.move_to(pts[0][0], pad_y + h)
        cr.line_to(pts[0][0], pts[0][1])
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            mx = (x0 + x1) / 2.0
            my = (y0 + y1) / 2.0
            cr.curve_to(x0, y0, x0, y0, mx, my)
        cr.line_to(pts[-1][0], pts[-1][1])
        cr.line_to(pts[-1][0], pad_y + h)
        cr.close_path()

        grad = cairo.LinearGradient(0, pad_y, 0, pad_y + h)
        grad.add_color_stop_rgba(0.0, r, g, b, 0.28)
        grad.add_color_stop_rgba(1.0, r, g, b, 0.01)
        cr.set_source(grad)
        cr.fill()

        # Crisp top stroke
        trace_smooth_curve()
        cr.set_line_width(1.75)
        cr.set_source_rgba(r, g, b, 0.92)
        cr.stroke()

        # Live rightmost beacon dot
        lx, ly = pts[-1]
        cr.arc(lx, ly, 4.5, 0, 2 * math.pi)
        cr.set_source_rgba(r, g, b, 0.26)
        cr.fill()
        cr.arc(lx, ly, 2.2, 0, 2 * math.pi)
        cr.set_source_rgba(0.98, 0.99, 1.0, 0.98)
        cr.fill()
