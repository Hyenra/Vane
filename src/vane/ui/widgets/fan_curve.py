"""Precision 8-point Cairo Fan Curve Editor with theme-aware light/dark rendering."""

from __future__ import annotations

import math
from typing import Callable

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from ...models import sanitize_curve
from ..theme import get_active_theme
from .icons import VectorIcon, rounded_rect

TEMP_MIN = 20.0
TEMP_MAX = 100.0
PWM_MIN = 0.0
PWM_MAX = 100.0


class FanCurveEditor(Gtk.Box):
    """8-point monotonic drag-and-drop hardware fan curve graph."""

    def __init__(
        self,
        title: str,
        on_changed: Callable[[list[list[int]]], None] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add_css_class("surface-card")
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._on_changed = on_changed
        self._points: list[list[int]] = sanitize_curve([])
        self._interactive = True
        self._drag_index: int | None = None
        self._hover_index: int | None = None
        self._drag_origin: tuple[float, float] = (0.0, 0.0)
        self._live_temp: float | None = None
        self._live_rpm: int = 0

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.turbine_icon = VectorIcon("fan_turbine", size=18)
        hdr.append(self.turbine_icon)

        self.title_label = Gtk.Label(label=title, xalign=0.0)
        self.title_label.add_css_class("card-title")
        self.title_label.set_hexpand(True)
        hdr.append(self.title_label)

        self.readout_label = Gtk.Label(label="-- °C  •  -- RPM", xalign=1.0)
        self.readout_label.add_css_class("telem-chip")
        hdr.append(self.readout_label)
        self.append(hdr)

        self._canvas = Gtk.DrawingArea()
        self._canvas.set_content_height(260)
        self._canvas.set_hexpand(True)
        self._canvas.set_vexpand(True)
        self._canvas.set_draw_func(self._on_draw)
        self.append(self._canvas)

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", self._on_leave)
        self._canvas.add_controller(motion)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self._canvas.add_controller(drag)

    def set_title(self, title: str) -> None:
        self.title_label.set_text(title)

    def refresh_theme(self) -> None:
        t = get_active_theme()
        muted = (0.36, 0.39, 0.46) if t.is_light else (0.56, 0.60, 0.68)
        self.turbine_icon.set_color(muted)
        self._canvas.queue_draw()

    def set_interactive(self, enabled: bool) -> None:
        self._interactive = enabled
        self._canvas.queue_draw()

    def get_points(self) -> list[list[int]]:
        return [list(pt) for pt in self._points]

    def set_points(self, points: list[list[int] | tuple[int, int]]) -> None:
        if self._drag_index is not None:
            return
        self._points = sanitize_curve(points)
        self._canvas.queue_draw()

    def update_live_telemetry(self, temp_c: float, rpm: int) -> None:
        self._live_temp = temp_c
        self._live_rpm = rpm
        self.readout_label.set_text(f"{temp_c:.1f} °C  •  {rpm} RPM")
        self._canvas.queue_draw()

    # ------------------------------------------------------------------
    # Coordinate mapping
    # ------------------------------------------------------------------
    @staticmethod
    def _plot_bounds(width: int, height: int) -> tuple[float, float, float, float]:
        pad_l = 42.0
        pad_r = 16.0
        pad_t = 14.0
        pad_b = 26.0
        return pad_l, pad_t, max(10.0, width - pad_l - pad_r), max(10.0, height - pad_t - pad_b)

    def _pt_to_xy(self, temp: float, pwm: float, width: int, height: int) -> tuple[float, float]:
        x0, y0, pw, ph = self._plot_bounds(width, height)
        tx = (temp - TEMP_MIN) / (TEMP_MAX - TEMP_MIN)
        py = (pwm - PWM_MIN) / (PWM_MAX - PWM_MIN)
        return x0 + tx * pw, y0 + (1.0 - py) * ph

    def _xy_to_pt(self, x: float, y: float, width: int, height: int) -> tuple[int, int]:
        x0, y0, pw, ph = self._plot_bounds(width, height)
        tx = max(0.0, min(1.0, (x - x0) / pw))
        py = max(0.0, min(1.0, 1.0 - (y - y0) / ph))
        temp = int(round(TEMP_MIN + tx * (TEMP_MAX - TEMP_MIN)))
        pwm = int(round(PWM_MIN + py * (PWM_MAX - PWM_MIN)))
        return max(20, min(98, temp)), max(0, min(100, pwm))

    def _interpolate_pwm_at_temp(self, temp_c: float) -> float:
        if not self._points:
            return 0.0
        if temp_c <= self._points[0][0]:
            return float(self._points[0][1])
        if temp_c >= self._points[-1][0]:
            return float(self._points[-1][1])
        for i in range(len(self._points) - 1):
            t0, p0 = self._points[i]
            t1, p1 = self._points[i + 1]
            if t0 <= temp_c <= t1:
                if t1 == t0:
                    return float(p1)
                return p0 + ((temp_c - t0) / float(t1 - t0)) * (p1 - p0)
        return float(self._points[-1][1])

    def _hit_test(self, x: float, y: float) -> int | None:
        w = self._canvas.get_width()
        h = self._canvas.get_height()
        best_idx: int | None = None
        best_dist = 18.0
        for idx, (t, p) in enumerate(self._points):
            px, py = self._pt_to_xy(t, p, w, h)
            d = math.hypot(x - px, y - py)
            if d < best_dist:
                best_dist = d
                best_idx = idx
        return best_idx

    # ------------------------------------------------------------------
    # Mouse interaction
    # ------------------------------------------------------------------
    def _on_motion(self, _ctrl: Gtk.EventControllerMotion, x: float, y: float) -> None:
        if self._drag_index is not None:
            return
        idx = self._hit_test(x, y) if self._interactive else None
        if idx != self._hover_index:
            self._hover_index = idx
            self._canvas.queue_draw()

    def _on_leave(self, _ctrl: Gtk.EventControllerMotion) -> None:
        if self._hover_index is not None and self._drag_index is None:
            self._hover_index = None
            self._canvas.queue_draw()

    def _on_drag_begin(self, _gest: Gtk.GestureDrag, start_x: float, start_y: float) -> None:
        if not self._interactive:
            return
        idx = self._hit_test(start_x, start_y)
        self._drag_index = idx
        self._hover_index = idx
        self._drag_origin = (start_x, start_y)
        self._canvas.queue_draw()

    def _on_drag_update(self, _gest: Gtk.GestureDrag, off_x: float, off_y: float) -> None:
        if self._drag_index is None or not self._interactive:
            return
        w = self._canvas.get_width()
        h = self._canvas.get_height()
        cur_x = self._drag_origin[0] + off_x
        cur_y = self._drag_origin[1] + off_y
        new_t, new_p = self._xy_to_pt(cur_x, cur_y, w, h)

        idx = self._drag_index
        min_t = 20 + idx
        max_t = 98 - (7 - idx)
        new_t = max(min_t, min(max_t, new_t))
        self._points[idx] = [new_t, new_p]

        for j in range(idx + 1, 8):
            if self._points[j][0] <= self._points[j - 1][0]:
                self._points[j][0] = self._points[j - 1][0] + 1
            if self._points[j][1] < self._points[j - 1][1]:
                self._points[j][1] = self._points[j - 1][1]

        for j in range(idx - 1, -1, -1):
            if self._points[j][0] >= self._points[j + 1][0]:
                self._points[j][0] = self._points[j + 1][0] - 1
            if self._points[j][1] > self._points[j + 1][1]:
                self._points[j][1] = self._points[j + 1][1]

        self._canvas.queue_draw()

    def _on_drag_end(self, _gest: Gtk.GestureDrag, _off_x: float, _off_y: float) -> None:
        if self._drag_index is not None:
            self._drag_index = None
            self._points = sanitize_curve(self._points)
            self._canvas.queue_draw()
            if self._on_changed:
                self._on_changed(self.get_points())

    # ------------------------------------------------------------------
    # Cairo rendering (theme-adaptive dark & light)
    # ------------------------------------------------------------------
    def _on_draw(
        self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int
    ) -> None:
        theme = get_active_theme()
        r, g, b = theme.accent_rgb
        is_light = theme.is_light
        x0, y0, pw, ph = self._plot_bounds(width, height)
        alpha_mul = 1.0 if self._interactive else 0.5

        rounded_rect(cr, x0, y0, pw, ph, 8.0)
        if is_light:
            cr.set_source_rgba(0.95, 0.96, 0.98, 1.0)
        else:
            cr.set_source_rgba(0.05, 0.06, 0.08, 0.72)
        cr.fill()

        grid_rgb = (0.0, 0.0, 0.0) if is_light else (1.0, 1.0, 1.0)
        lbl_rgb = (0.36, 0.40, 0.48) if is_light else (0.55, 0.60, 0.70)

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10.0)

        pwm_steps = tuple(range(0, 101, 10)) if ph >= 300 else (0, 25, 50, 75, 100)
        for pct in pwm_steps:
            _, gy = self._pt_to_xy(TEMP_MIN, pct, width, height)
            is_major = pct % 20 == 0 or ph < 300
            cr.set_line_width(1.0)
            cr.set_source_rgba(*grid_rgb, 0.08 if is_major else 0.035)
            cr.move_to(x0, gy)
            cr.line_to(x0 + pw, gy)
            cr.stroke()

            if is_major or pct in (0, 100):
                label = f"{pct}%"
                ext = cr.text_extents(label)
                cr.set_source_rgba(*lbl_rgb, 0.9)
                cr.move_to(x0 - ext.width - 8.0, gy + 3.5)
                cr.show_text(label)

        temp_step = 5 if pw >= 440 else 10
        for temp in range(20, 101, temp_step):
            gx, _ = self._pt_to_xy(temp, 0, width, height)
            is_major_t = temp % 10 == 0
            cr.set_line_width(1.0)
            cr.set_source_rgba(*grid_rgb, 0.07 if is_major_t else 0.03)
            cr.move_to(gx, y0)
            cr.line_to(gx, y0 + ph)
            cr.stroke()

            if is_major_t:
                label = f"{temp}°"
                ext = cr.text_extents(label)
                cr.set_source_rgba(*lbl_rgb, 0.9)
                cr.move_to(gx - ext.width / 2.0, y0 + ph + 15.0)
                cr.show_text(label)

        coords = [self._pt_to_xy(t, p, width, height) for t, p in self._points]
        if not coords:
            return

        # Subtle area fill beneath curve
        cr.move_to(x0, y0 + ph)
        cr.line_to(x0, coords[0][1])
        for px, py in coords:
            cr.line_to(px, py)
        cr.line_to(x0 + pw, coords[-1][1])
        cr.line_to(x0 + pw, y0 + ph)
        cr.close_path()

        grad = cairo.LinearGradient(0, y0, 0, y0 + ph)
        grad.add_color_stop_rgba(0.0, r, g, b, 0.18 * alpha_mul)
        grad.add_color_stop_rgba(1.0, r, g, b, 0.01 * alpha_mul)
        cr.set_source(grad)
        cr.fill()

        # Left/right flat extensions
        cr.set_line_width(1.4)
        cr.set_source_rgba(r, g, b, 0.35 * alpha_mul)
        cr.move_to(x0, coords[0][1])
        cr.line_to(coords[0][0], coords[0][1])
        cr.move_to(coords[-1][0], coords[-1][1])
        cr.line_to(x0 + pw, coords[-1][1])
        cr.stroke()

        # Crisp piecewise-linear curve (matches actual EC linear interpolation!)
        cr.set_line_width(2.1)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgba(r, g, b, 0.95 * alpha_mul)
        cr.move_to(coords[0][0], coords[0][1])
        for px, py in coords[1:]:
            cr.line_to(px, py)
        cr.stroke()

        # Live operating temperature crosshair & point
        if self._live_temp is not None and TEMP_MIN <= self._live_temp <= TEMP_MAX:
            interp_pwm = self._interpolate_pwm_at_temp(self._live_temp)
            lx, ly = self._pt_to_xy(self._live_temp, interp_pwm, width, height)
            cr.save()
            cr.set_dash([3.5, 3.5])
            cr.set_line_width(1.1)
            cr.set_source_rgba(*grid_rgb, 0.35)
            cr.move_to(lx, y0)
            cr.line_to(lx, y0 + ph)
            cr.stroke()
            cr.restore()

            cr.arc(lx, ly, 3.5, 0, 2 * math.pi)
            cr.set_source_rgba(*grid_rgb, 0.85)
            cr.fill()

        # 8 interactive anchor nodes
        active_idx = self._drag_index if self._drag_index is not None else self._hover_index
        node_fill = (1.0, 1.0, 1.0) if is_light else (0.09, 0.11, 0.14)
        for idx, (px, py) in enumerate(coords):
            is_hot = idx == active_idx and self._interactive
            cr.arc(px, py, 5.4 if is_hot else 4.2, 0, 2 * math.pi)
            cr.set_source_rgba(*node_fill, 1.0)
            cr.fill_preserve()
            cr.set_line_width(2.2 if is_hot else 1.8)
            cr.set_source_rgba(r, g, b, 0.98 * alpha_mul)
            cr.stroke()

        if active_idx is not None and self._interactive:
            t_val, p_val = self._points[active_idx]
            px, py = coords[active_idx]
            tip = f"{t_val}°C → {p_val}%"
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(10.5)
            ext = cr.text_extents(tip)
            bw = ext.width + 14.0
            bh = 22.0
            bx = max(x0 + 4.0, min(x0 + pw - bw - 4.0, px - bw / 2.0))
            by = py - 30.0 if py - 30.0 >= y0 + 2.0 else py + 12.0

            rounded_rect(cr, bx, by, bw, bh, 6.0)
            cr.set_source_rgba(
                *( (1.0, 1.0, 1.0, 0.96) if is_light else (0.10, 0.12, 0.16, 0.96) )
            )
            cr.fill_preserve()
            cr.set_line_width(1.0)
            cr.set_source_rgba(r, g, b, 0.7)
            cr.stroke()

            cr.set_source_rgba(*( (0.08, 0.10, 0.14, 1.0) if is_light else (0.95, 0.97, 1.0, 1.0) ))
            cr.move_to(bx + 7.0, by + 14.5)
            cr.show_text(tip)
