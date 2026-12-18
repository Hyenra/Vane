"""Bespoke duotone Cairo hardware vector icons & micro-visual schematics.

Provides crisp, scalable, anti-aliased vector graphics inspired by NZXT CAM,
ProArt Creator Hub, and CoolerControl:
- `VectorIcon`: 20+ hardware & lighting glyphs inside optional duotone squircle badges
  (including live RPM-driven smooth rotor animation for fan turbines).
- `ProfileMiniVisual`: Mini acoustic/power meter + live 8-point fan curve silhouette
  rendered directly inside Silent / Balanced / Turbo mode cards.
- `GpuRoutingVisual`: Mini architectural block schematic showing how iGPU, dGPU, and
  the 144Hz internal display MUX connect in Eco, Hybrid, and Ultimate modes.
"""

from __future__ import annotations

import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk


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
    """Duotone vector Cairo icon widget with optional squircle badge & live fan spin."""

    def __init__(
        self,
        icon_name: str,
        size: int = 36,
        accent_rgb: tuple[float, float, float] = (0.98, 0.45, 0.09),
        badge: bool = True,
    ) -> None:
        super().__init__()
        self._icon = icon_name
        self._accent = accent_rgb
        self._badge = badge
        self._angle = 0.0
        self._rpm = 0
        self._spin_timer: int | None = None

        self.set_content_width(size)
        self.set_content_height(size)
        self.set_valign(Gtk.Align.CENTER)
        self.set_halign(Gtk.Align.CENTER)
        self.set_draw_func(self._on_draw)

        self.connect("map", lambda *_: self._sync_spin())
        self.connect("unmap", lambda *_: self._stop_spin())

    def set_accent(self, rgb: tuple[float, float, float]) -> None:
        self._accent = rgb
        self.queue_draw()

    def set_icon(self, icon_name: str) -> None:
        self._icon = icon_name
        self.queue_draw()

    def set_fan_rpm(self, rpm: int) -> None:
        self._rpm = max(0, int(rpm))
        self._sync_spin()
        self.queue_draw()

    def _sync_spin(self) -> None:
        should_spin = (
            self.get_mapped()
            and self._icon in ("fan_turbine", "brand_emblem")
            and self._rpm > 150
        )
        if should_spin and self._spin_timer is None:
            self._spin_timer = GLib.timeout_add(33, self._on_spin_tick)
        elif not should_spin and self._spin_timer is not None:
            self._stop_spin()

    def _stop_spin(self) -> None:
        if self._spin_timer is not None:
            GLib.source_remove(self._spin_timer)
            self._spin_timer = None

    def _on_spin_tick(self) -> bool:
        if not self.get_mapped() or self._rpm <= 150:
            self._spin_timer = None
            return False
        # Smooth visual rotation proportional to RPM (subtle, calm cadence)
        speed = 0.04 + min(1.0, self._rpm / 5800.0) * 0.22
        self._angle = (self._angle + speed) % (2.0 * math.pi)
        self.queue_draw()
        return True

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        r, g, b = self._accent
        cx = width / 2.0
        cy = height / 2.0
        side = min(width, height)

        if self._badge:
            rounded_rect(cr, 1.0, 1.0, width - 2.0, height - 2.0, side * 0.29)
            grad = cairo.LinearGradient(0, 0, width, height)
            grad.add_color_stop_rgba(0.0, r, g, b, 0.20)
            grad.add_color_stop_rgba(1.0, r, g, b, 0.07)
            cr.set_source(grad)
            cr.fill_preserve()
            cr.set_line_width(1.05)
            cr.set_source_rgba(r, g, b, 0.36)
            cr.stroke()

        scale = (side / 36.0) if self._badge else (side / 24.0)
        cr.save()
        cr.translate(cx, cy)
        cr.scale(scale, scale)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_width(1.75)
        cr.set_source_rgba(r, g, b, 0.98)

        ic = self._icon

        if ic == "brand_emblem":
            # Vane precision aerodynamic turbine ring
            cr.set_line_width(1.8)
            cr.set_source_rgba(r, g, b, 0.30)
            cr.arc(0, 0, 10.5, 0, 2 * math.pi)
            cr.stroke()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.arc(0, 0, 10.5, -0.7, 3.1)
            cr.stroke()
            cr.rotate(self._angle)
            for i in range(4):
                cr.save()
                cr.rotate(i * math.pi / 2.0 + 0.3)
                cr.move_to(2.2, 0.0)
                cr.curve_to(5.2, -3.8, 8.8, -2.0, 8.0, 1.8)
                cr.curve_to(6.0, 2.8, 3.8, 1.6, 2.2, 0.0)
                cr.fill()
                cr.restore()
            cr.arc(0, 0, 2.3, 0, 2 * math.pi)
            cr.set_source_rgba(0.96, 0.97, 1.0, 1.0)
            cr.fill()

        elif ic == "cpu_chip":
            # Processor package + silicon die + pins
            rounded_rect(cr, -6.5, -6.5, 13.0, 13.0, 2.4)
            cr.stroke()
            rounded_rect(cr, -3.2, -3.2, 6.4, 6.4, 1.2)
            cr.set_source_rgba(r, g, b, 0.35)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()
            for p in (-3.5, 0.0, 3.5):
                cr.move_to(p, -6.5)
                cr.line_to(p, -9.2)
                cr.move_to(p, 6.5)
                cr.line_to(p, 9.2)
                cr.move_to(-6.5, p)
                cr.line_to(-9.2, p)
                cr.move_to(6.5, p)
                cr.line_to(9.2, p)
            cr.stroke()

        elif ic == "gpu_card":
            # Discrete GPU card with PCIe finger & dual cooling rings
            rounded_rect(cr, -9.5, -5.8, 19.0, 10.6, 2.2)
            cr.stroke()
            cr.move_to(-6.0, 4.8)
            cr.line_to(-6.0, 7.2)
            cr.line_to(3.0, 7.2)
            cr.line_to(3.0, 4.8)
            cr.stroke()
            for gx in (-4.0, 4.0):
                cr.arc(gx, -0.5, 2.7, 0, 2 * math.pi)
                cr.set_source_rgba(r, g, b, 0.28)
                cr.fill_preserve()
                cr.set_source_rgba(r, g, b, 0.98)
                cr.stroke()

        elif ic == "fan_turbine":
            # Outer shroud + 5 aerodynamic blades
            cr.set_line_width(1.3)
            cr.set_source_rgba(r, g, b, 0.28)
            cr.arc(0, 0, 9.6, 0, 2 * math.pi)
            cr.stroke()
            cr.rotate(self._angle)
            cr.set_source_rgba(r, g, b, 0.95)
            for i in range(5):
                cr.save()
                cr.rotate(i * (2.0 * math.pi / 5.0))
                cr.move_to(2.0, -0.4)
                cr.curve_to(4.6, -4.2, 8.2, -2.5, 7.6, 1.4)
                cr.curve_to(5.6, 2.6, 3.5, 1.4, 2.0, -0.4)
                cr.fill()
                cr.restore()
            cr.arc(0, 0, 2.1, 0, 2 * math.pi)
            cr.fill()

        elif ic == "mode_silent":
            # Crisp crescent moon + quiet acoustic dot
            cr.arc(1.2, 0.0, 7.4, 0.55, 4.95)
            cr.arc_negative(4.4, -2.2, 6.2, 4.75, 0.85)
            cr.close_path()
            cr.set_source_rgba(r, g, b, 0.25)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()

        elif ic == "mode_balanced":
            # Dual harmonic equilibrium sine / gauge needle
            cr.arc(0, 2.5, 8.2, math.pi * 1.08, math.pi * 1.92)
            cr.stroke()
            cr.move_to(0, 2.5)
            cr.line_to(0, -4.8)
            cr.stroke()
            cr.arc(0, 2.5, 2.1, 0, 2 * math.pi)
            cr.fill()

        elif ic == "mode_turbo":
            # High-voltage precision lightning bolt
            cr.move_to(1.5, -9.2)
            cr.line_to(-5.8, 1.0)
            cr.line_to(0.2, 1.0)
            cr.line_to(-1.5, 9.2)
            cr.line_to(5.8, -1.0)
            cr.line_to(-0.2, -1.0)
            cr.close_path()
            cr.set_source_rgba(r, g, b, 0.28)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()

        elif ic == "gpu_eco":
            # Leaf / efficiency contour
            cr.move_to(-6.5, 6.5)
            cr.curve_to(-7.5, -2.5, -0.5, -8.0, 7.5, -7.5)
            cr.curve_to(7.0, 1.5, 1.5, 7.5, -6.5, 6.5)
            cr.set_source_rgba(r, g, b, 0.24)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()
            cr.move_to(-6.0, 6.0)
            cr.line_to(3.0, -3.0)
            cr.stroke()

        elif ic == "gpu_hybrid":
            # Interlocking iGPU + dGPU dual nodes
            rounded_rect(cr, -8.5, -7.0, 8.5, 8.5, 2.0)
            cr.stroke()
            rounded_rect(cr, 0.0, -1.5, 8.5, 8.5, 2.0)
            cr.set_source_rgba(r, g, b, 0.26)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()

        elif ic == "gpu_ultimate":
            # Direct MUX display bridge
            rounded_rect(cr, -8.5, -6.5, 17.0, 10.5, 2.0)
            cr.stroke()
            cr.move_to(-3.5, 7.2)
            cr.line_to(3.5, 7.2)
            cr.move_to(0.0, 4.0)
            cr.line_to(0.0, 7.2)
            cr.stroke()
            cr.move_to(-3.5, -1.2)
            cr.line_to(-0.5, -4.0)
            cr.line_to(0.5, 1.2)
            cr.line_to(3.5, -1.6)
            cr.stroke()

        elif ic in ("nav_dashboard", "grid"):
            # 2x2 Bento dashboard squares
            for bx, by in ((-6.8, -6.8), (1.2, -6.8), (-6.8, 1.2), (1.2, 1.2)):
                rounded_rect(cr, bx, by, 5.6, 5.6, 1.4)
                if bx > 0 and by < 0:
                    cr.set_source_rgba(r, g, b, 0.35)
                    cr.fill_preserve()
                    cr.set_source_rgba(r, g, b, 0.98)
                cr.stroke()

        elif ic in ("nav_aura", "keyboard"):
            # illuminated keyboard deck + rays
            rounded_rect(cr, -8.5, -1.0, 17.0, 8.0, 2.0)
            cr.set_source_rgba(r, g, b, 0.20)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()
            for kx in (-5.0, -1.5, 2.0, 5.2):
                cr.move_to(kx, 1.8)
                cr.line_to(kx + 0.8, 1.8)
            cr.move_to(-4.5, 4.6)
            cr.line_to(4.5, 4.6)
            cr.move_to(-5.0, -4.2)
            cr.line_to(-6.2, -7.2)
            cr.move_to(0.0, -4.5)
            cr.line_to(0.0, -8.0)
            cr.move_to(5.0, -4.2)
            cr.line_to(6.2, -7.2)
            cr.stroke()

        elif ic in ("nav_system", "sliders"):
            # 3 horizontal hardware tuning rails
            for sy, knob_x in ((-5.5, -2.5), (0.0, 3.5), (5.5, -1.0)):
                cr.move_to(-7.5, sy)
                cr.line_to(7.5, sy)
                cr.stroke()
                cr.arc(knob_x, sy, 2.1, 0, 2 * math.pi)
                cr.fill()

        elif ic == "battery_shield":
            # Battery cell with charge bolt
            rounded_rect(cr, -8.5, -4.8, 15.2, 9.6, 2.0)
            cr.stroke()
            rounded_rect(cr, 6.7, -2.2, 2.2, 4.4, 0.8)
            cr.fill()
            rounded_rect(cr, -6.3, -2.6, 8.5, 5.2, 1.0)
            cr.set_source_rgba(r, g, b, 0.45)
            cr.fill()

        elif ic == "display_od":
            # Display with fast overdrive motion lines
            rounded_rect(cr, -8.2, -6.2, 16.4, 10.2, 2.0)
            cr.stroke()
            cr.move_to(-3.5, 6.8)
            cr.line_to(3.5, 6.8)
            cr.move_to(-4.5, -1.2)
            cr.line_to(2.5, -1.2)
            cr.move_to(0.5, -3.4)
            cr.line_to(3.2, -1.2)
            cr.line_to(0.5, 1.0)
            cr.stroke()

        elif ic == "laptop":
            rounded_rect(cr, -7.2, -5.8, 14.4, 9.4, 1.6)
            cr.stroke()
            cr.move_to(-9.5, 5.4)
            cr.line_to(9.5, 5.4)
            cr.stroke()

        elif ic == "aura_static":
            cr.arc(0, 0, 5.2, 0, 2 * math.pi)
            cr.set_source_rgba(r, g, b, 0.35)
            cr.fill_preserve()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.stroke()

        elif ic == "aura_breathing":
            cr.move_to(-8.0, 2.0)
            cr.curve_to(-4.5, 2.0, -3.5, -5.5, 0.0, -5.5)
            cr.curve_to(3.5, -5.5, 4.5, 2.0, 8.0, 2.0)
            cr.stroke()

        elif ic == "aura_cycle":
            cr.arc(0, 0, 6.5, 0.3, 2.6)
            cr.stroke()
            cr.arc(0, 0, 6.5, 3.4, 5.7)
            cr.stroke()

        elif ic == "aura_strobe":
            for sx in (-5.0, 0.0, 5.0):
                cr.move_to(sx, -6.0)
                cr.line_to(sx, 2.0)
                cr.stroke()
                cr.arc(sx, 5.2, 1.1, 0, 2 * math.pi)
                cr.fill()

        else:
            cr.arc(0, 0, 6.0, 0, 2 * math.pi)
            cr.stroke()

        cr.restore()


class ProfileMiniVisual(Gtk.DrawingArea):
    """Renders a sleek mini fan-curve silhouette + 5-segment power/acoustic bar inside mode cards."""

    def __init__(
        self,
        profile_id: str,
        accent_rgb: tuple[float, float, float],
        power_bars: int,
    ) -> None:
        super().__init__()
        self._profile_id = profile_id
        self._accent = accent_rgb
        self._power_bars = power_bars
        self._points: list[list[int]] = []
        self.set_content_height(34)
        self.set_hexpand(True)
        self.set_draw_func(self._on_draw)

    def set_curve_points(self, points: list[list[int]]) -> None:
        self._points = points
        self.queue_draw()

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        r, g, b = self._accent

        # Left side: 5 segmented power/thermal budget bars
        seg_w = 10.0
        seg_h = 5.0
        gap = 3.5
        sy = height - seg_h - 4.0
        for i in range(5):
            rounded_rect(cr, i * (seg_w + gap), sy, seg_w, seg_h, 2.2)
            if i < self._power_bars:
                cr.set_source_rgba(r, g, b, 0.88)
            else:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.10)
            cr.fill()

        # Right side: Mini fan curve silhouette with soft gradient underfill
        if len(self._points) >= 2 and width > 130:
            gx0 = max(78.0, width * 0.44)
            gw = width - gx0 - 2.0
            gy0 = 4.0
            gh = height - 8.0

            coords: list[tuple[float, float]] = []
            for t, p in self._points:
                nx = max(0.0, min(1.0, (t - 20.0) / 80.0))
                ny = max(0.0, min(1.0, p / 100.0))
                coords.append((gx0 + nx * gw, gy0 + (1.0 - ny) * gh))

            cr.move_to(coords[0][0], gy0 + gh)
            for px, py in coords:
                cr.line_to(px, py)
            cr.line_to(coords[-1][0], gy0 + gh)
            cr.close_path()

            grad = cairo.LinearGradient(0, gy0, 0, gy0 + gh)
            grad.add_color_stop_rgba(0.0, r, g, b, 0.26)
            grad.add_color_stop_rgba(1.0, r, g, b, 0.0)
            cr.set_source(grad)
            cr.fill()

            cr.set_line_width(1.7)
            cr.set_source_rgba(r, g, b, 0.90)
            cr.move_to(coords[0][0], coords[0][1])
            for px, py in coords[1:]:
                cr.line_to(px, py)
            cr.stroke()


class GpuRoutingVisual(Gtk.DrawingArea):
    """Mini architectural GPU -> Display routing schematic inside Eco / Hybrid / Ultimate cards."""

    def __init__(
        self,
        mode_id: str,
        accent_rgb: tuple[float, float, float],
    ) -> None:
        super().__init__()
        self._mode = mode_id
        self._accent = accent_rgb
        self.set_content_height(32)
        self.set_hexpand(True)
        self.set_draw_func(self._on_draw)

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        r, g, b = self._accent
        cy = height / 2.0
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5)

        def pill(x: float, w: float, label: str, active: bool, dimmed: bool = False) -> None:
            rounded_rect(cr, x, cy - 10.0, w, 20.0, 5.5)
            if dimmed:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.03)
                cr.fill_preserve()
                cr.set_line_width(1.0)
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
                cr.stroke()
                cr.set_source_rgba(0.48, 0.52, 0.62, 0.55)
            elif active:
                cr.set_source_rgba(r, g, b, 0.18)
                cr.fill_preserve()
                cr.set_line_width(1.1)
                cr.set_source_rgba(r, g, b, 0.55)
                cr.stroke()
                cr.set_source_rgba(0.95, 0.97, 1.0, 0.96)
            else:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.06)
                cr.fill_preserve()
                cr.set_line_width(1.0)
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.14)
                cr.stroke()
                cr.set_source_rgba(0.75, 0.80, 0.88, 0.90)

            ext = cr.text_extents(label)
            cr.move_to(x + (w - ext.width) / 2.0, cy + 3.3)
            cr.show_text(label)

        w_node = min(56.0, max(42.0, width * 0.25))
        gap = max(12.0, (width - w_node * 3.0) / 2.0)
        x1 = 0.0
        x2 = x1 + w_node + gap
        x3 = x2 + w_node + gap

        if self._mode == "eco":
            pill(x1, w_node, "dGPU OFF", active=False, dimmed=True)
            pill(x2, w_node, "iGPU", active=True)
            pill(x3, w_node, "DISPLAY", active=True)
            cr.set_line_width(1.6)
            cr.set_source_rgba(r, g, b, 0.85)
            cr.move_to(x2 + w_node + 2.0, cy)
            cr.line_to(x3 - 2.0, cy)
            cr.stroke()

        elif self._mode == "hybrid":
            pill(x1, w_node, "dGPU", active=True)
            pill(x2, w_node, "iGPU", active=True)
            pill(x3, w_node, "DISPLAY", active=False)
            cr.save()
            cr.set_dash([3.0, 2.5])
            cr.set_line_width(1.5)
            cr.set_source_rgba(r, g, b, 0.80)
            cr.move_to(x1 + w_node + 2.0, cy)
            cr.line_to(x2 - 2.0, cy)
            cr.stroke()
            cr.restore()
            cr.set_line_width(1.6)
            cr.set_source_rgba(r, g, b, 0.90)
            cr.move_to(x2 + w_node + 2.0, cy)
            cr.line_to(x3 - 2.0, cy)
            cr.stroke()

        else:  # ultimate (direct MUX)
            pill(x1, w_node, "dGPU", active=True)
            pill(x2, w_node, "MUX", active=True)
            pill(x3, w_node, "DISPLAY", active=True)
            cr.set_line_width(2.0)
            cr.set_source_rgba(r, g, b, 0.95)
            cr.move_to(x1 + w_node + 2.0, cy)
            cr.line_to(x2 - 2.0, cy)
            cr.move_to(x2 + w_node + 2.0, cy)
            cr.line_to(x3 - 2.0, cy)
            cr.stroke()
