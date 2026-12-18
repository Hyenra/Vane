"""Architectural ASUS TUF A15 top-down keyboard Aura visualizer widget."""

from __future__ import annotations

import colorsys
import math
import time

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk


def _rounded(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class KeyboardAuraPreview(Gtk.DrawingArea):
    """Renders a sleek vector TUF A15 FA507NU deck with live Aura RGB lighting."""

    def __init__(self) -> None:
        super().__init__()
        self.set_content_height(190)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._on_draw)

        self._brightness = 3
        self._mode = 0  # 0=Static, 1=Breathing, 2=Color Cycle, 3=Strobe
        self._rgb = (235, 240, 255)
        self._speed = 1
        self._timer_id: int | None = None

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    def set_aura_state(
        self, brightness: int, mode: int, r: int, g: int, b: int, speed: int
    ) -> None:
        self._brightness = max(0, min(3, brightness))
        self._mode = max(0, min(3, mode))
        self._rgb = (r, g, b)
        self._speed = max(0, min(2, speed))
        self._sync_timer()
        self.queue_draw()

    def _on_map(self, *_args: object) -> None:
        self._sync_timer()

    def _on_unmap(self, *_args: object) -> None:
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    def _sync_timer(self) -> None:
        needs_anim = self.get_mapped() and self._brightness > 0 and self._mode in (1, 2, 3)
        if needs_anim and self._timer_id is None:
            self._timer_id = GLib.timeout_add(33, self._on_tick)
        elif not needs_anim and self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    def _on_tick(self) -> bool:
        if not self.get_mapped():
            self._timer_id = None
            return False
        self.queue_draw()
        return True

    def _compute_live_rgba(self) -> tuple[float, float, float, float]:
        if self._brightness <= 0:
            return (0.3, 0.34, 0.42, 0.0)

        base_alpha = {1: 0.38, 2: 0.68, 3: 1.0}[self._brightness]
        speed_hz = {0: 0.35, 1: 0.72, 2: 1.35}[self._speed]
        t = time.monotonic()

        r, g, b = (c / 255.0 for c in self._rgb)

        if self._mode == 0:  # Static
            return (r, g, b, base_alpha)
        if self._mode == 1:  # Breathing
            wave = 0.22 + 0.78 * (0.5 + 0.5 * math.sin(2.0 * math.pi * speed_hz * t))
            return (r, g, b, base_alpha * wave)
        if self._mode == 2:  # Color Cycle
            hue = (t * speed_hz * 0.25) % 1.0
            cr_r, cr_g, cr_b = colorsys.hsv_to_rgb(hue, 0.82, 1.0)
            return (cr_r, cr_g, cr_b, base_alpha)
        # Strobe
        pulse = 1.0 if math.sin(2.0 * math.pi * speed_hz * 1.8 * t) > -0.15 else 0.12
        return (r, g, b, base_alpha * pulse)

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        r, g, b, glow_a = self._compute_live_rgba()

        # Aspect-locked fluid scaling across small windows AND full-screen 1080p/1440p
        aspect = 3.45
        avail_w = max(160.0, width - 16.0)
        avail_h = max(90.0, height - 12.0)
        if avail_w / avail_h > aspect:
            deck_h = avail_h
            deck_w = deck_h * aspect
        else:
            deck_w = avail_w
            deck_h = deck_w / aspect

        dx = (width - deck_w) / 2.0
        dy = (height - deck_h) / 2.0
        corner_r = max(12.0, deck_h * 0.085)

        # Chassis deck outline
        _rounded(cr, dx, dy, deck_w, deck_h, corner_r)
        cr.set_source_rgba(0.055, 0.065, 0.09, 1.0)
        cr.fill_preserve()

        # Soft ambient underglow across keyboard well
        if glow_a > 0.01:
            rad = cairo.RadialGradient(
                dx + deck_w * 0.45,
                dy + deck_h * 0.55,
                12.0,
                dx + deck_w * 0.45,
                dy + deck_h * 0.55,
                deck_w * 0.62,
            )
            rad.add_color_stop_rgba(0.0, r, g, b, 0.28 * glow_a)
            rad.add_color_stop_rgba(1.0, r, g, b, 0.02 * glow_a)
            cr.set_source(rad)
            cr.fill_preserve()

        cr.set_line_width(1.1)
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
        cr.stroke()

        pad_x = dx + deck_w * 0.028
        pad_y = dy + deck_h * 0.082
        inner_w = deck_w - 2.0 * (deck_w * 0.028)
        inner_h = deck_h - 2.0 * (deck_h * 0.082)
        gap = max(2.8, deck_w * 0.0056)
        key_r = max(2.8, deck_h * 0.02)

        # Top-left dedicated TUF 4-key hotbar (Vol-, Vol+, Mic, Armoury Crate)
        hot_h = inner_h * 0.115
        kw_small = (inner_w / 18.5) - gap
        for k in range(4):
            kx = pad_x + (k + 1.2) * (kw_small + gap)
            is_ac_key = k == 3
            _rounded(cr, kx, pad_y, kw_small, hot_h, key_r * 0.85)
            cr.set_source_rgba(0.10, 0.12, 0.16, 1.0)
            cr.fill_preserve()
            cr.set_line_width(1.15 if is_ac_key else 0.85)
            if glow_a > 0.01:
                cr.set_source_rgba(r, g, b, (0.95 if is_ac_key else 0.58) * glow_a)
            else:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.16 if is_ac_key else 0.08)
            cr.stroke()

        # 6 main keyboard rows (F-row, Numbers, QWERTY, ASDF, ZXCV, Spacebar + Numpad)
        hot_gap = max(5.0, deck_h * 0.038)
        rows_y0 = pad_y + hot_h + hot_gap
        avail_rows_h = inner_h - hot_h - hot_gap
        row_heights = [0.13, 0.165, 0.165, 0.165, 0.165, 0.175]
        row_layouts: list[list[tuple[float, bool]]] = [
            [(1.0, False)] * 13 + [(0.4, False)] + [(0.92, False)] * 4,
            [(1.0, False)] * 13 + [(1.55, False), (0.35, False)] + [(0.92, False)] * 4,
            [(1.35, False), (1.0, False), (1.0, True), (1.0, False)] + [(1.0, False)] * 10 + [(0.35, False)] + [(0.92, False)] * 4,
            [(1.6, False), (1.0, True), (1.0, True), (1.0, True)] + [(1.0, False)] * 9 + [(1.75, False), (0.35, False)] + [(0.92, False)] * 4,
            [(2.0, False)] + [(1.0, False)] * 10 + [(2.35, False), (0.35, False)] + [(0.92, False)] * 4,
            [(1.2, False), (1.1, False), (1.2, False), (5.6, False), (1.1, False), (1.1, False), (1.0, False), (1.0, False), (1.0, False), (0.35, False)] + [(0.92, False)] * 4,
        ]

        cur_y = rows_y0
        for r_idx, layout in enumerate(row_layouts):
            rh = avail_rows_h * row_heights[r_idx] - gap
            total_units = sum(u for u, _ in layout)
            unit_w = (inner_w - gap * (len(layout) - 1)) / total_units
            cur_x = pad_x

            for units, is_wasd in layout:
                kw = units * unit_w
                # 0.35 / 0.4 units represent the physical gap before the Numpad
                if units < 0.5:
                    cur_x += kw + gap
                    continue

                _rounded(cr, cur_x, cur_y, kw, rh, key_r)
                if is_wasd:
                    # Translucent TUF WASD keycaps glow brighter internally
                    if glow_a > 0.01:
                        cr.set_source_rgba(r, g, b, 0.34 * glow_a + 0.08)
                    else:
                        cr.set_source_rgba(0.18, 0.21, 0.27, 0.85)
                else:
                    cr.set_source_rgba(0.095, 0.11, 0.15, 0.96)
                cr.fill_preserve()

                cr.set_line_width(1.25 if is_wasd else 0.9)
                if glow_a > 0.01:
                    cr.set_source_rgba(r, g, b, (0.95 if is_wasd else 0.62) * glow_a)
                else:
                    cr.set_source_rgba(1.0, 1.0, 1.0, 0.14 if is_wasd else 0.065)
                cr.stroke()

                cur_x += kw + gap

            cur_y += rh + gap
