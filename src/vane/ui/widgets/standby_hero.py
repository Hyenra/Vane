"""Apple StandBy inspired giant live hardware dial & thermal clock widget."""

from __future__ import annotations

import math
import time

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from ...i18n import i18n
from ..theme import get_active_theme
from .icons import rounded_rect


class StandByHeroWidget(Gtk.DrawingArea):
    """Sculptural Apple StandBy / Watch Ultra live hardware widget.

    Renders:
    - Top bar: Current live clock (HH:MM) + active thermal mode pill
    - Center: Two crisp, proportional Apple Watch-style circular dials (CPU °C & GPU °C)
      with bold rounded-cap arcs and oversized sculptural numerals
    - Bottom: Clean tactile horizontal Fan RPM (CPU / GPU) & Battery readout strip
    """

    def __init__(self) -> None:
        super().__init__()
        self.set_content_width(360)
        self.set_content_height(420)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._on_draw)

        self._cpu_temp = 0.0
        self._gpu_temp = 0.0
        self._gpu_sub = "iGPU"
        self._cpu_rpm = 0
        self._gpu_rpm = 0
        self._bat_pct = 100
        self._profile_label = "Dengeli"
        self._full_fan = False

    def update_state(
        self,
        cpu_temp: float,
        gpu_temp: float,
        gpu_sub: str,
        cpu_rpm: int,
        gpu_rpm: int,
        bat_pct: int,
        profile_label: str,
        full_fan: bool,
    ) -> None:
        self._cpu_temp = cpu_temp
        self._gpu_temp = gpu_temp
        self._gpu_sub = gpu_sub
        self._cpu_rpm = cpu_rpm
        self._gpu_rpm = gpu_rpm
        self._bat_pct = bat_pct
        self._profile_label = profile_label
        self._full_fan = full_fan
        self.queue_draw()

    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        t = get_active_theme()
        is_light = t.is_light
        ar, ag, ab = t.accent_rgb
        sr, sg, sb = t.success_rgb
        dr, dg, db = t.danger_rgb

        # Main squircle card surface
        rounded_rect(cr, 0.0, 0.0, width, height, 26.0)
        if is_light:
            cr.set_source_rgb(1.0, 1.0, 1.0)
        elif t.id == "nord":
            cr.set_source_rgb(0.169, 0.192, 0.239)
        elif t.id == "amber":
            cr.set_source_rgb(0.090, 0.078, 0.071)
        elif t.id == "midnight":
            cr.set_source_rgb(0.067, 0.075, 0.102)
        else:
            cr.set_source_rgb(0.078, 0.078, 0.086)
        cr.fill()

        fg = (0.11, 0.11, 0.12) if is_light else (0.96, 0.96, 0.97)
        muted = (0.43, 0.43, 0.45) if is_light else (0.56, 0.56, 0.58)
        track = (0.0, 0.0, 0.0, 0.08) if is_light else (1.0, 1.0, 1.0, 0.09)
        well = (0.0, 0.0, 0.0, 0.05) if is_light else (1.0, 1.0, 1.0, 0.06)

        pad = 26.0

        # 1. Top StandBy Header: Oversized crisp clock (HH:MM) + Active Mode Pill
        clock_str = time.strftime("%H:%M")
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        clock_size = max(32.0, min(52.0, height * 0.10))
        cr.set_font_size(clock_size)
        cr.set_source_rgb(*fg)
        ext_clk = cr.text_extents(clock_str)
        cr.move_to(pad, pad + ext_clk.height)
        cr.show_text(clock_str)

        # Active Mode Pill on top-right
        mode_txt = i18n.t("osd_full_fan") if self._full_fan else self._profile_label
        cr.set_font_size(12.5)
        ext_m = cr.text_extents(mode_txt)
        mw = ext_m.width + 24.0
        mh = 30.0
        mx = width - pad - mw
        my = pad + (ext_clk.height - mh) / 2.0
        rounded_rect(cr, mx, my, mw, mh, 15.0)
        if self._full_fan:
            cr.set_source_rgba(dr, dg, db, 0.22)
        else:
            cr.set_source_rgba(ar, ag, ab, 0.18)
        cr.fill()
        cr.set_source_rgb(*( (dr, dg, db) if self._full_fan else (ar, ag, ab) ))
        cr.move_to(mx + 12.0, my + 19.5)
        cr.show_text(mode_txt)

        # 2. Center: Paired Apple Watch / StandBy Circular Thermal Dials (CPU & GPU)
        top_y = pad + ext_clk.height + 24.0
        bot_h = 84.0
        center_h = max(140.0, height - top_y - bot_h - pad)
        cy = top_y + center_h / 2.0

        avail_dial_w = (width - pad * 2.0 - 20.0) / 2.0
        radius = max(46.0, min(92.0, min(avail_dial_w / 2.0 - 6.0, center_h / 2.0 - 12.0)))
        cx_left = pad + avail_dial_w / 2.0
        cx_right = width - pad - avail_dial_w / 2.0

        def draw_standby_dial(
            cx: float,
            value: float,
            max_val: float,
            title: str,
            sub: str,
            ring_rgb: tuple[float, float, float],
        ) -> None:
            start_a = math.radians(135.0)
            sweep = math.radians(270.0)
            stroke_w = max(8.0, radius * 0.145)

            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_line_width(stroke_w)
            cr.set_source_rgba(*track)
            cr.arc(cx, cy, radius, start_a, start_a + sweep)
            cr.stroke()

            ratio = max(0.0, min(1.0, value / max_val))
            if ratio > 0.005:
                cr.set_source_rgb(*ring_rgb)
                cr.arc(cx, cy, radius, start_a, start_a + sweep * ratio)
                cr.stroke()

            # Giant temperature numeral centered inside ring
            num_txt = f"{int(round(value))}°"
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(max(24.0, radius * 0.44))
            ext_n = cr.text_extents(num_txt)
            cr.set_source_rgb(*fg)
            cr.move_to(cx - ext_n.width / 2.0 - ext_n.x_bearing, cy + ext_n.height * 0.34)
            cr.show_text(num_txt)

            # Component label above center
            cr.set_font_size(max(10.5, radius * 0.15))
            ext_t = cr.text_extents(title)
            cr.set_source_rgb(*muted)
            cr.move_to(cx - ext_t.width / 2.0, cy - radius * 0.38)
            cr.show_text(title)

            # Sub-badge at bottom gap of 270-degree ring
            cr.set_font_size(max(10.0, radius * 0.135))
            ext_s = cr.text_extents(sub)
            cr.set_source_rgb(*muted)
            cr.move_to(cx - ext_s.width / 2.0, cy + radius * 0.78)
            cr.show_text(sub)

        cpu_ring = (dr, dg, db) if self._cpu_temp >= 85 else (ar, ag, ab)
        gpu_ring = (dr, dg, db) if self._gpu_temp >= 80 else (sr, sg, sb)
        draw_standby_dial(cx_left, self._cpu_temp, 100.0, "CPU", f"{self._cpu_rpm} RPM", cpu_ring)
        draw_standby_dial(cx_right, self._gpu_temp, 100.0, "GPU", self._gpu_sub, gpu_ring)

        # 3. Bottom Strip: Three Equal Clean Stat Capsules (CPU Fan, GPU Fan, Battery)
        strip_y = height - pad - 62.0
        strip_h = 62.0
        gap = 10.0
        cap_w = (width - pad * 2.0 - gap * 2.0) / 3.0

        stats = [
            (i18n.t("cpu_fan"), f"{self._cpu_rpm} RPM"),
            (i18n.t("gpu_fan"), f"{self._gpu_rpm} RPM"),
            ("Pil" if i18n.lang == "tr" else "Battery", f"{self._bat_pct}%"),
        ]
        for idx, (s_lbl, s_val) in enumerate(stats):
            sx = pad + idx * (cap_w + gap)
            rounded_rect(cr, sx, strip_y, cap_w, strip_h, 16.0)
            cr.set_source_rgba(*well)
            cr.fill()

            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(10.5)
            cr.set_source_rgb(*muted)
            cr.move_to(sx + 13.0, strip_y + 22.0)
            cr.show_text(s_lbl)

            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(15.0)
            cr.set_source_rgb(*fg)
            cr.move_to(sx + 13.0, strip_y + 45.0)
            cr.show_text(s_val)
