"""Restrained, crisp monochrome Cairo line icons (Lucide / COSMIC style).

Clean 1.6px geometric vector icons without glowing neon badges or gimmicks.
"""

from __future__ import annotations

import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


def rounded_rect(
    cr: cairo.Context, x: float, y: float, w: float, h: float, r: float
) -> None:
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3.0 * math.pi / 2.0)
    cr.close_path()


class VectorIcon(Gtk.DrawingArea):
    """Minimalist 1.6px monochrome Cairo icon widget."""

    def __init__(
        self,
        icon_name: str,
        size: int = 20,
        color_rgb: tuple[float, float, float] = (0.62, 0.66, 0.74),
    ) -> None:
        super().__init__()
        self._icon = icon_name
        self._color = color_rgb
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_valign(Gtk.Align.CENTER)
        self.set_halign(Gtk.Align.CENTER)
        self.set_draw_func(self._on_draw)

    def set_color(self, rgb: tuple[float, float, float]) -> None:
        self._color = rgb
        self.queue_draw()

    def set_icon(self, icon_name: str) -> None:
        self._icon = icon_name
        self.queue_draw()

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        r, g, b = self._color
        side = min(width, height)
        scale = side / 24.0

        cr.save()
        cr.translate(width / 2.0, height / 2.0)
        cr.scale(scale, scale)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_width(1.75)
        cr.set_source_rgba(r, g, b, 0.95)

        ic = self._icon

        if ic == "brand_emblem":
            cr.arc(0, 0, 8.5, 0, 2 * math.pi)
            cr.stroke()
            for i in range(4):
                cr.save()
                cr.rotate(i * math.pi / 2.0 + 0.35)
                cr.move_to(2.0, 0.0)
                cr.curve_to(4.2, -3.2, 6.8, -1.5, 6.2, 1.4)
                cr.stroke()
                cr.restore()
            cr.arc(0, 0, 1.8, 0, 2 * math.pi)
            cr.fill()

        elif ic == "sidebar_toggle":
            rounded_rect(cr, -8.5, -7.0, 17.0, 14.0, 2.5)
            cr.stroke()
            cr.move_to(-3.0, -7.0)
            cr.line_to(-3.0, 7.0)
            cr.stroke()

        elif ic == "nav_dashboard":
            for bx, by in ((-7.5, -7.5), (1.2, -7.5), (-7.5, 1.2), (1.2, 1.2)):
                rounded_rect(cr, bx, by, 6.3, 6.3, 1.5)
                cr.stroke()

        elif ic == "fan_turbine":
            cr.arc(0, 0, 2.2, 0, 2 * math.pi)
            cr.stroke()
            for i in range(4):
                cr.save()
                cr.rotate(i * math.pi / 2.0)
                cr.move_to(2.2, 0.0)
                cr.curve_to(5.0, -4.5, 9.2, -2.5, 8.4, 1.8)
                cr.curve_to(6.2, 3.0, 3.8, 1.8, 2.2, 0.0)
                cr.stroke()
                cr.restore()

        elif ic in ("nav_aura", "keyboard"):
            rounded_rect(cr, -8.8, -4.8, 17.6, 10.6, 2.2)
            cr.stroke()
            for kx in (-5.2, -1.8, 1.8, 5.2):
                cr.move_to(kx, -1.5)
                cr.line_to(kx + 0.4, -1.5)
            cr.move_to(-4.5, 2.5)
            cr.line_to(4.5, 2.5)
            cr.stroke()

        elif ic == "nav_system":
            rounded_rect(cr, -8.5, -6.2, 17.0, 10.4, 2.0)
            cr.stroke()
            cr.move_to(-3.5, 7.2)
            cr.line_to(3.5, 7.2)
            cr.move_to(0.0, 4.2)
            cr.line_to(0.0, 7.2)
            cr.stroke()

        elif ic == "nav_settings":
            cr.arc(0, 0, 3.2, 0, 2 * math.pi)
            cr.stroke()
            for i in range(8):
                ang = i * (math.pi / 4.0)
                cr.move_to(math.cos(ang) * 6.2, math.sin(ang) * 6.2)
                cr.line_to(math.cos(ang) * 8.6, math.sin(ang) * 8.6)
            cr.stroke()
            cr.arc(0, 0, 6.2, 0, 2 * math.pi)
            cr.stroke()

        elif ic == "cpu_chip":
            rounded_rect(cr, -5.8, -5.8, 11.6, 11.6, 2.0)
            cr.stroke()
            for p in (-3.0, 0.0, 3.0):
                cr.move_to(p, -5.8)
                cr.line_to(p, -8.5)
                cr.move_to(p, 5.8)
                cr.line_to(p, 8.5)
                cr.move_to(-5.8, p)
                cr.line_to(-8.5, p)
                cr.move_to(5.8, p)
                cr.line_to(8.5, p)
            cr.stroke()

        elif ic == "gpu_card":
            rounded_rect(cr, -8.8, -5.2, 17.6, 9.6, 2.0)
            cr.stroke()
            cr.arc(-3.6, -0.4, 2.3, 0, 2 * math.pi)
            cr.stroke()
            cr.arc(3.6, -0.4, 2.3, 0, 2 * math.pi)
            cr.stroke()
            cr.move_to(-5.0, 4.4)
            cr.line_to(-5.0, 6.8)
            cr.line_to(2.0, 6.8)
            cr.line_to(2.0, 4.4)
            cr.stroke()

        elif ic == "mode_silent":
            cr.arc(1.0, 0.0, 7.0, 0.55, 4.95)
            cr.arc_negative(4.2, -2.0, 5.8, 4.75, 0.85)
            cr.close_path()
            cr.stroke()

        elif ic == "mode_balanced":
            cr.arc(0, 2.5, 7.8, math.pi * 1.08, math.pi * 1.92)
            cr.stroke()
            cr.move_to(0, 2.5)
            cr.line_to(0, -4.5)
            cr.stroke()
            cr.arc(0, 2.5, 1.8, 0, 2 * math.pi)
            cr.fill()

        elif ic == "mode_turbo":
            cr.move_to(1.2, -8.5)
            cr.line_to(-5.2, 0.8)
            cr.line_to(0.2, 0.8)
            cr.line_to(-1.2, 8.5)
            cr.line_to(5.2, -0.8)
            cr.line_to(-0.2, -0.8)
            cr.close_path()
            cr.stroke()

        elif ic == "gpu_eco":
            cr.move_to(-6.2, 6.2)
            cr.curve_to(-7.0, -2.0, -0.5, -7.5, 7.0, -7.0)
            cr.curve_to(6.5, 1.2, 1.2, 7.0, -6.2, 6.2)
            cr.stroke()
            cr.move_to(-5.5, 5.5)
            cr.line_to(2.5, -2.5)
            cr.stroke()

        elif ic == "gpu_hybrid":
            rounded_rect(cr, -8.0, -6.5, 8.2, 8.2, 1.8)
            cr.stroke()
            rounded_rect(cr, -0.2, -1.7, 8.2, 8.2, 1.8)
            cr.stroke()

        elif ic == "gpu_ultimate":
            rounded_rect(cr, -8.2, -6.2, 16.4, 10.2, 1.8)
            cr.stroke()
            cr.move_to(-3.0, 7.0)
            cr.line_to(3.0, 7.0)
            cr.move_to(0.0, 4.0)
            cr.line_to(0.0, 7.0)
            cr.stroke()

        elif ic == "laptop":
            rounded_rect(cr, -6.8, -5.2, 13.6, 8.8, 1.5)
            cr.stroke()
            cr.move_to(-9.0, 5.2)
            cr.line_to(9.0, 5.2)
            cr.stroke()

        elif ic == "battery_shield":
            rounded_rect(cr, -8.2, -4.5, 14.6, 9.0, 1.8)
            cr.stroke()
            cr.move_to(7.8, -2.0)
            cr.line_to(7.8, 2.0)
            cr.stroke()

        elif ic == "display_od":
            rounded_rect(cr, -8.0, -5.8, 16.0, 9.8, 1.8)
            cr.stroke()
            cr.move_to(-3.5, 6.8)
            cr.line_to(3.5, 6.8)
            cr.stroke()

        else:
            cr.arc(0, 0, 5.5, 0, 2 * math.pi)
            cr.stroke()

        cr.restore()
