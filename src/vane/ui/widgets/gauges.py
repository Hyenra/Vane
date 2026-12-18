"""Minimalist Cairo arc telemetry cards for temperatures and fan speeds."""

from __future__ import annotations

import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


class TelemetryArcCard(Gtk.Box):
    """Compact obsidian telemetry card with a custom 240-degree Cairo arc meter."""

    def __init__(
        self,
        title: str,
        max_value: float = 100.0,
        accent_rgb: tuple[float, float, float] = (0.22, 0.74, 0.97),
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.add_css_class("surface-card-compact")
        self.set_hexpand(True)

        self._max_value = max_value
        self._value = 0.0
        self._accent = accent_rgb
        self._value_text = "--"
        self._sub_text = ""

        self._canvas = Gtk.DrawingArea()
        self._canvas.set_content_width(62)
        self._canvas.set_content_height(62)
        self._canvas.set_valign(Gtk.Align.CENTER)
        self._canvas.set_draw_func(self._on_draw)
        self.append(self._canvas)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_box.set_valign(Gtk.Align.CENTER)
        text_box.set_hexpand(True)

        self.title_label = Gtk.Label(label=title, xalign=0.0)
        self.title_label.add_css_class("card-desc")

        self.value_label = Gtk.Label(label="--", xalign=0.0)
        self.value_label.set_markup('<span size="13500" weight="bold">--</span>')

        self.sub_label = Gtk.Label(label="", xalign=0.0)
        self.sub_label.add_css_class("card-desc")

        text_box.append(self.title_label)
        text_box.append(self.value_label)
        text_box.append(self.sub_label)
        self.append(text_box)

    def set_title(self, title: str) -> None:
        self.title_label.set_text(title)

    def update_metric(
        self,
        numeric_value: float,
        display_text: str,
        subtitle: str = "",
        accent_rgb: tuple[float, float, float] | None = None,
    ) -> None:
        self._value = max(0.0, min(self._max_value, numeric_value))
        self._value_text = display_text
        self._sub_text = subtitle
        if accent_rgb is not None:
            self._accent = accent_rgb

        escaped = display_text.replace("&", "&amp;")
        self.value_label.set_markup(
            f'<span size="13500" weight="bold" foreground="#f4f7fc">{escaped}</span>'
        )
        self.sub_label.set_text(subtitle)
        self.sub_label.set_visible(bool(subtitle))
        self._canvas.queue_draw()

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        cx = width / 2.0
        cy = height / 2.0
        radius = min(width, height) / 2.0 - 5.5

        start_ang = math.radians(135.0)
        sweep = math.radians(270.0)
        end_ang = start_ang + sweep

        cr.set_line_cap(cairo.LINE_CAP_ROUND)

        # Background track
        cr.set_line_width(4.5)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
        cr.arc(cx, cy, radius, start_ang, end_ang)
        cr.stroke()

        # Active arc
        ratio = 0.0 if self._max_value <= 0 else (self._value / self._max_value)
        ratio = max(0.0, min(1.0, ratio))
        r, g, b = self._accent

        if ratio > 0.005:
            val_ang = start_ang + sweep * ratio
            cr.set_line_width(4.5)
            cr.set_source_rgba(r, g, b, 0.95)
            cr.arc(cx, cy, radius, start_ang, val_ang)
            cr.stroke()

        # Center subtle status dot
        cr.arc(cx, cy, 3.2, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(r, g, b, 0.70 if ratio > 0.01 else 0.28)
        cr.fill()
