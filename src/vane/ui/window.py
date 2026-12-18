"""Main GTK4 / Libadwaita window for Vane — clean, restrained, themeable desktop UI."""

from __future__ import annotations

import logging
import re
import threading
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, GLib, Gtk

from ..hardware.hotkeys import resolve_hotkey_profile
from ..hardware.sysfs import AsusHardware
from ..i18n import i18n
from ..models import (
    AURA_MODES,
    DEFAULT_PROFILE_PRESET,
    FAN_PRESETS,
    GPU_MODES,
    PROFILES,
    THEMES,
    PersistentConfig,
    ProfileFanConfig,
    sanitize_saved_colors,
)
from ..osd_bridge import OsdBridge
from ..protocol import DaemonClient
from .theme import THEME_SPECS, apply_app_theme, get_active_theme
from .widgets.fan_curve import FanCurveEditor
from .widgets.gauges import TelemetryArcCard
from .widgets.icons import VectorIcon
from .widgets.keyboard_preview import KeyboardAuraPreview

log = logging.getLogger("vane.ui")

NAV_PRIMARY: tuple[tuple[str, str, str], ...] = (
    ("overview", "nav_dashboard", "nav_dashboard"),
    ("fans", "fan_turbine", "nav_fans"),
    ("aura", "nav_aura", "nav_aura"),
    ("system", "nav_system", "nav_system"),
)

HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


class AsusControlWindow(Adw.ApplicationWindow):
    """Clean, collapsible-sidebar desktop control window with live themes & model hotkeys."""

    def __init__(
        self,
        application: Adw.Application,
        client: DaemonClient,
        osd: OsdBridge,
        hide_on_close: bool = True,
    ) -> None:
        super().__init__(application=application)
        self.add_css_class("asus-main-window")
        self.set_title("Vane")
        self.set_default_size(1120, 740)
        self.set_size_request(860, 600)
        self.set_hide_on_close(hide_on_close)

        self.client = client
        self.osd = osd
        self.local_hw = AsusHardware()
        self.daemon_online = False

        self.device_info: dict[str, Any] = self.local_hw.get_device_info()
        self.config = PersistentConfig()
        self.gpu_status: dict[str, Any] = self.local_hw.get_gpu_status()
        self.hotkey_profile_info: dict[str, Any] = resolve_hotkey_profile("auto").to_dict()
        self.gpu_transition_note: str = ""
        self.full_fan_active: bool = False
        self.editing_fan_profile: str = "balanced"
        self._active_tab_id: str = "overview"
        self._updating_ui = False
        self._rgb_slider_debounce_id: int | None = None
        self._swatch_css_provider = Gtk.CssProvider()

        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._swatch_css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1,
            )

        self._i18n_bindings: list[tuple[Any, str, str]] = []
        self._nav_buttons: dict[str, tuple[Gtk.Button, Gtk.Box, VectorIcon, Gtk.Label, str]] = {}
        self._all_mono_icons: list[VectorIcon] = []
        self._profile_cards: dict[str, tuple[Gtk.Button, Gtk.Label]] = {}
        self._gpu_cards_ov: dict[str, Gtk.Button] = {}
        self._gpu_cards_sys: dict[str, Gtk.Button] = {}
        self._bright_btns_ov: dict[int, Gtk.Button] = {}
        self._bright_btns_aura: dict[int, Gtk.Button] = {}
        self._aura_btns_ov: dict[int, Gtk.Button] = {}
        self._aura_btns_full: dict[int, Gtk.Button] = {}
        self._speed_btns: dict[int, Gtk.Button] = {}
        self._bat_btns_ov: dict[int, Gtk.Button] = {}
        self._bat_btns_sys: dict[int, Gtk.Button] = {}
        self._fan_prof_btns: dict[str, Gtk.Button] = {}
        self._theme_btns: dict[str, Gtk.Button] = {}
        self._hk_profile_btns: dict[str, Gtk.Button] = {}
        self._palette_signature: tuple[tuple[int, int, int], ...] = ()
        self._swatch_btns_aura: list[tuple[Gtk.Button, tuple[int, int, int]]] = []
        self._swatch_btns_ov: list[tuple[Gtk.Button, tuple[int, int, int]]] = []

        self._build_layout()
        i18n.subscribe(self._on_language_changed)

        self.refresh_full_state()
        self._poll_timer_id: int | None = None
        self.connect("map", self._on_window_map)
        self.connect("unmap", self._on_window_unmap)

    # ------------------------------------------------------------------
    # Reactive TR / EN Localization Helper
    # ------------------------------------------------------------------
    def _bind_text(self, widget: Any, key: str, setter: str = "set_text") -> Any:
        getattr(widget, setter)(i18n.t(key))
        self._i18n_bindings.append((widget, key, setter))
        return widget

    def _mono_icon(self, name: str, size: int = 18) -> VectorIcon:
        ic = VectorIcon(name, size=size)
        self._all_mono_icons.append(ic)
        return ic

    def _on_language_changed(self, _lang: str) -> None:
        for widget, key, setter in self._i18n_bindings:
            getattr(widget, setter)(i18n.t(key))
        for _tid, (btn, _row, _ic, _lbl, key) in self._nav_buttons.items():
            btn.set_tooltip_text(i18n.t(key))
        self.btn_sidebar_toggle.set_tooltip_text(i18n.t("sidebar_collapse_tip"))
        self.btn_return_factory.set_tooltip_text(i18n.t("fan_return_factory_tip"))
        self.btn_reset_recommended.set_tooltip_text(i18n.t("fan_reset_recommended_tip"))
        self.btn_add_swatch.set_tooltip_text(i18n.t("aura_add_color_tip"))
        self.btn_remove_swatch.set_tooltip_text(i18n.t("aura_remove_color_tip"))
        self._update_page_header_title()
        self._sync_ui_from_state()

    # ------------------------------------------------------------------
    # Shell Construction: Collapsible Left Rail + Right Content Pane
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        shell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        shell.set_hexpand(True)
        shell.set_vexpand(True)
        self.set_content(shell)

        # 1. Collapsible Left Sidebar
        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.sidebar.add_css_class("vane-sidebar")
        self.sidebar.set_size_request(204, -1)
        self.sidebar.set_vexpand(True)

        # Sidebar Top: Brand + Collapse/Expand Toggle
        self.sidebar_top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.sidebar_top_row.set_margin_bottom(4)

        self.brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.brand_box.set_hexpand(True)
        self.brand_box.set_margin_start(4)
        self.brand_emblem = self._mono_icon("brand_emblem", size=20)
        self.brand_wordmark = Gtk.Label(label="Vane", xalign=0.0)
        self.brand_wordmark.add_css_class("brand-wordmark")
        self.brand_box.append(self.brand_emblem)
        self.brand_box.append(self.brand_wordmark)
        self.sidebar_top_row.append(self.brand_box)

        self.btn_sidebar_toggle = Gtk.Button()
        self.btn_sidebar_toggle.add_css_class("sidebar-toggle-btn")
        self.btn_sidebar_toggle.set_tooltip_text(i18n.t("sidebar_collapse_tip"))
        self.btn_sidebar_toggle.set_child(self._mono_icon("sidebar_toggle", size=18))
        self.btn_sidebar_toggle.connect("clicked", self._on_toggle_sidebar)
        self.sidebar_top_row.append(self.btn_sidebar_toggle)
        self.sidebar.append(self.sidebar_top_row)

        # Primary Navigation List
        nav_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        nav_list.set_vexpand(True)
        for tab_id, icon_name, label_key in NAV_PRIMARY:
            nav_list.append(self._make_nav_button(tab_id, icon_name, label_key))
        self.sidebar.append(nav_list)

        # Bottom Utility Navigation: Settings tab
        self.sidebar.append(self._make_nav_button("settings", "nav_settings", "nav_settings"))

        # Compact Device Identity Footer (auto-hides when sidebar is icon-only)
        self.dev_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.dev_card.add_css_class("sidebar-device-card")

        prod_raw = self.device_info.get("product_name", "Laptop").replace("ASUS ", "")
        if len(prod_raw) > 22:
            prod_raw = prod_raw[:22].rstrip()
        d_name = Gtk.Label(label=prod_raw, xalign=0.0)
        d_name.add_css_class("device-name-lbl")

        board = self.device_info.get("board_name") or ""
        bios = self.device_info.get("bios_version", "")
        bios_short = bios.split(".")[-1] if "." in bios else bios
        meta_str = f"{board} • BIOS {bios_short}" if (board and bios_short) else (board or "Linux")
        d_meta = Gtk.Label(label=meta_str, xalign=0.0)
        d_meta.add_css_class("device-meta-lbl")

        self.daemon_badge = Gtk.Label(label="", xalign=0.0)
        self.daemon_badge.set_halign(Gtk.Align.START)

        self.dev_card.append(d_name)
        self.dev_card.append(d_meta)
        self.dev_card.append(self.daemon_badge)
        self.sidebar.append(self.dev_card)
        shell.append(self.sidebar)

        # 2. Right Content Workspace
        right_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        right_pane.set_hexpand(True)
        right_pane.set_vexpand(True)

        header = Adw.HeaderBar()
        header.add_css_class("vane-content-header")
        header.set_show_title(True)

        self.page_title_lbl = Gtk.Label(label="", xalign=0.0)
        self.page_title_lbl.add_css_class("page-header-title")
        header.pack_start(self.page_title_lbl)
        header.set_title_widget(Gtk.Box())

        cpu_short = self.device_info.get("cpu_model", "").replace("with Radeon Graphics", "").strip()
        if cpu_short:
            cpu_lbl = Gtk.Label(label=cpu_short)
            cpu_lbl.add_css_class("model-badge")
            header.pack_end(cpu_lbl)

        right_pane.append(header)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)

        self.stack.add_named(self._wrap_scroll(self._build_overview_page()), "overview")
        self.stack.add_named(self._wrap_scroll(self._build_fans_page()), "fans")
        self.stack.add_named(self._wrap_scroll(self._build_aura_page()), "aura")
        self.stack.add_named(self._wrap_scroll(self._build_system_page()), "system")
        self.stack.add_named(self._wrap_scroll(self._build_settings_page()), "settings")

        right_pane.append(self.stack)
        shell.append(right_pane)
        self._switch_tab("overview")

    def _make_nav_button(self, tab_id: str, icon_name: str, label_key: str) -> Gtk.Button:
        btn = Gtk.Button()
        btn.add_css_class("sidebar-nav-btn")
        btn.set_tooltip_text(i18n.t(label_key))
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        ic = VectorIcon(icon_name, size=18)
        lbl = self._bind_text(Gtk.Label(xalign=0.0), label_key)
        lbl.set_hexpand(True)
        row.append(ic)
        row.append(lbl)
        btn.set_child(row)
        btn.connect("clicked", lambda _b, t=tab_id: self._switch_tab(t))
        self._nav_buttons[tab_id] = (btn, row, ic, lbl, label_key)
        return btn

    def _apply_sidebar_collapsed(self, collapsed: bool) -> None:
        self.sidebar.set_size_request(56 if collapsed else 204, -1)
        self.brand_box.set_visible(not collapsed)
        self.dev_card.set_visible(not collapsed)
        self.btn_sidebar_toggle.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.END)
        self.btn_sidebar_toggle.set_hexpand(collapsed)

        for _tid, (_btn, row, _ic, lbl, _key) in self._nav_buttons.items():
            lbl.set_visible(not collapsed)
            row.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.FILL)

    @staticmethod
    def _wrap_scroll(child: Gtk.Widget) -> Gtk.ScrolledWindow:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        sc.set_hexpand(True)
        child.set_vexpand(True)
        child.set_hexpand(True)
        sc.set_child(child)
        return sc

    def _update_page_header_title(self) -> None:
        _btn, _row, _ic, _lbl, key = self._nav_buttons[self._active_tab_id]
        self.page_title_lbl.set_text(i18n.t(key))

    def _refresh_all_icon_colors(self) -> None:
        t = get_active_theme()
        muted = (0.36, 0.39, 0.46) if t.is_light else (0.56, 0.60, 0.68)
        for ic in self._all_mono_icons:
            ic.set_color(muted)
        for tid, (_btn, _row, ic, _lbl, _key) in self._nav_buttons.items():
            ic.set_color(t.accent_rgb if tid == self._active_tab_id else muted)
        for g in (
            self.gauge_cpu_temp,
            self.gauge_gpu_temp,
            self.gauge_cpu_fan,
            self.gauge_gpu_fan,
        ):
            g.refresh_theme()
        self.cpu_curve_editor.refresh_theme()
        self.gpu_curve_editor.refresh_theme()

    def _switch_tab(self, tab_id: str) -> None:
        self._active_tab_id = tab_id
        self.stack.set_visible_child_name(tab_id)
        for k, (btn, _row, _ic, _lbl, _key) in self._nav_buttons.items():
            if k == tab_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
        self._update_page_header_title()
        self._refresh_all_icon_colors()

    # ------------------------------------------------------------------
    # Page 1: Overview (Clean, Restrained Dashboard)
    # ------------------------------------------------------------------
    def _build_overview_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(18)
        page.set_margin_start(18)
        page.set_margin_end(18)
        page.set_hexpand(True)
        page.set_vexpand(True)

        self.offline_banner = Gtk.Label(xalign=0.0)
        self.offline_banner.add_css_class("info-banner")
        self.offline_banner.set_wrap(True)
        self.offline_banner.set_visible(False)
        page.append(self.offline_banner)

        # 1. Clean Telemetry Strip
        telem_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        telem_row.set_homogeneous(True)
        telem_row.set_hexpand(True)

        self.gauge_cpu_temp = TelemetryArcCard(i18n.t("cpu_temp"), 100.0, "cpu_chip")
        self._bind_text(self.gauge_cpu_temp, "cpu_temp", "set_title")

        self.gauge_gpu_temp = TelemetryArcCard(i18n.t("gpu_temp"), 100.0, "gpu_card")
        self._bind_text(self.gauge_gpu_temp, "gpu_temp", "set_title")

        self.gauge_cpu_fan = TelemetryArcCard(i18n.t("cpu_fan"), 6200.0, "fan_turbine")
        self._bind_text(self.gauge_cpu_fan, "cpu_fan", "set_title")

        self.gauge_gpu_fan = TelemetryArcCard(i18n.t("gpu_fan"), 6400.0, "fan_turbine")
        self._bind_text(self.gauge_gpu_fan, "gpu_fan", "set_title")

        for g in (
            self.gauge_cpu_temp,
            self.gauge_gpu_temp,
            self.gauge_cpu_fan,
            self.gauge_gpu_fan,
        ):
            telem_row.append(g)
        page.append(telem_row)

        # 2. Performance & Cooling Profile Section
        prof_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        prof_card.add_css_class("surface-card")
        prof_card.set_hexpand(True)
        prof_card.set_vexpand(True)

        prof_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        prof_titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        prof_titles.set_hexpand(True)
        lbl_p_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_power_profile")
        lbl_p_eye.add_css_class("section-eyebrow")
        lbl_p_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_power_sub")
        lbl_p_sub.add_css_class("section-sub")
        prof_titles.append(lbl_p_eye)
        prof_titles.append(lbl_p_sub)
        prof_hdr.append(prof_titles)

        self.btn_full_fan = Gtk.Button(label=i18n.t("full_fan_btn"))
        self.btn_full_fan.add_css_class("full-fan-btn")
        self.btn_full_fan.set_valign(Gtk.Align.CENTER)
        self.btn_full_fan.connect("clicked", self._on_toggle_full_fan)
        prof_hdr.append(self.btn_full_fan)

        self.chip_fan_ov = Gtk.Label(label="Fn + F5")
        self.chip_fan_ov.add_css_class("hotkey-chip")
        self.chip_fan_ov.set_valign(Gtk.Align.CENTER)
        prof_hdr.append(self.chip_fan_ov)
        prof_card.append(prof_hdr)

        prof_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        prof_grid.set_homogeneous(True)
        prof_grid.set_hexpand(True)
        prof_grid.set_vexpand(True)

        for prof_id, icon_n, title_k, desc_k in (
            ("quiet", "mode_silent", "profile_quiet", "profile_quiet_desc"),
            ("balanced", "mode_balanced", "profile_balanced", "profile_balanced_desc"),
            ("performance", "mode_turbo", "profile_performance", "profile_performance_desc"),
        ):
            btn = Gtk.Button()
            btn.add_css_class("mode-card")
            btn.set_vexpand(True)

            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            inner.set_valign(Gtk.Align.CENTER)

            top_r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top_r.append(self._mono_icon(icon_n, size=18))

            t_lbl = self._bind_text(Gtk.Label(xalign=0.0), title_k)
            t_lbl.add_css_class("card-title")
            t_lbl.set_hexpand(True)
            top_r.append(t_lbl)

            c_badge = self._bind_text(Gtk.Label(), "fan_custom_active")
            c_badge.add_css_class("curve-badge")
            c_badge.set_visible(False)
            top_r.append(c_badge)

            d_lbl = self._bind_text(Gtk.Label(xalign=0.0), desc_k)
            d_lbl.add_css_class("card-desc")
            d_lbl.set_wrap(True)

            inner.append(top_r)
            inner.append(d_lbl)
            btn.set_child(inner)
            btn.connect("clicked", lambda _b, p=prof_id: self._on_select_profile(p))
            prof_grid.append(btn)
            self._profile_cards[prof_id] = (btn, c_badge)

        prof_card.append(prof_grid)
        page.append(prof_card)

        # 3. GPU Routing Section (auto-hidden on iGPU-only ultrabooks)
        caps = self.device_info.get("capabilities") or {}
        has_dgpu_ctrl = bool(caps.get("gpu_mux") or caps.get("dgpu_eco"))

        gpu_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        gpu_card.add_css_class("surface-card")
        gpu_card.set_hexpand(True)
        gpu_card.set_vexpand(True)
        gpu_card.set_visible(has_dgpu_ctrl)

        gpu_titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        g_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_mode")
        g_eye.add_css_class("section-eyebrow")
        g_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_sub")
        g_sub.add_css_class("section-sub")
        gpu_titles.append(g_eye)
        gpu_titles.append(g_sub)
        gpu_card.append(gpu_titles)

        gpu_grid = self._create_gpu_mode_row(self._gpu_cards_ov)
        gpu_grid.set_vexpand(True)
        gpu_card.append(gpu_grid)

        self.gpu_banner_ov = Gtk.Label(xalign=0.0)
        self.gpu_banner_ov.add_css_class("info-banner")
        self.gpu_banner_ov.set_wrap(True)
        self.gpu_banner_ov.set_visible(False)
        gpu_card.append(self.gpu_banner_ov)
        page.append(gpu_card)

        # 4. Bottom 2-Column Row: Quick Aura + Battery/Display
        bottom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        bottom_row.set_homogeneous(True)
        bottom_row.set_hexpand(True)
        bottom_row.set_vexpand(True)

        qa_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        qa_card.add_css_class("surface-card")
        qa_card.set_vexpand(True)

        qa_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        qa_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_aura")
        qa_eye.add_css_class("section-eyebrow")
        qa_eye.set_hexpand(True)
        self.chip_aura_ov = Gtk.Label(label="Fn + F4")
        self.chip_aura_ov.add_css_class("hotkey-chip")
        qa_hdr.append(qa_eye)
        qa_hdr.append(self.chip_aura_ov)
        qa_card.append(qa_hdr)

        b_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_row.set_homogeneous(True)
        for lvl in range(4):
            btn = self._bind_text(Gtk.Button(), f"bright_{lvl}", "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=lvl: self._on_set_aura(brightness=v))
            b_row.append(btn)
            self._bright_btns_ov[lvl] = btn
        qa_card.append(b_row)

        m_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        m_row.set_homogeneous(True)
        for m_idx, m_key in AURA_MODES:
            btn = self._bind_text(Gtk.Button(), m_key, "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=m_idx: self._on_set_aura(mode=v))
            m_row.append(btn)
            self._aura_btns_ov[m_idx] = btn
        qa_card.append(m_row)

        self.ov_palette_box = Gtk.FlowBox()
        self.ov_palette_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.ov_palette_box.set_max_children_per_line(14)
        self.ov_palette_box.set_column_spacing(8)
        self.ov_palette_box.set_row_spacing(8)
        self.ov_palette_box.set_halign(Gtk.Align.START)
        qa_card.append(self.ov_palette_box)
        bottom_row.append(qa_card)

        bd_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        bd_card.add_css_class("surface-card")
        bd_card.set_vexpand(True)

        bd_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_battery")
        bd_eye.add_css_class("section-eyebrow")
        bd_card.append(bd_eye)

        bat_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bat_row.set_homogeneous(True)
        for lim, l_key in ((60, "bat_60"), (80, "bat_80"), (100, "bat_100")):
            btn = self._bind_text(Gtk.Button(), l_key, "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=lim: self._on_set_charge_limit(v))
            bat_row.append(btn)
            self._bat_btns_ov[lim] = btn
        bd_card.append(bat_row)

        od_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        od_row.set_vexpand(True)
        od_row.set_valign(Gtk.Align.CENTER)
        od_lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        od_lbl_box.set_hexpand(True)
        od_t = self._bind_text(Gtk.Label(xalign=0.0), "panel_od")
        od_t.add_css_class("card-title")
        od_d = self._bind_text(Gtk.Label(xalign=0.0), "panel_od_desc")
        od_d.add_css_class("card-desc")
        od_lbl_box.append(od_t)
        od_lbl_box.append(od_d)

        self.sw_overdrive_ov = Gtk.Switch()
        self.sw_overdrive_ov.set_valign(Gtk.Align.CENTER)
        self.sw_overdrive_ov.connect("notify::active", self._on_overdrive_toggled)

        od_row.append(od_lbl_box)
        od_row.append(self.sw_overdrive_ov)
        bd_card.append(od_row)

        bottom_row.append(bd_card)
        page.append(bottom_row)
        return page

    def _create_gpu_mode_row(self, registry: dict[str, Gtk.Button]) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.set_homogeneous(True)
        row.set_hexpand(True)
        for g_id, icon_n, t_key, d_key in (
            ("eco", "gpu_eco", "gpu_eco", "gpu_eco_desc"),
            ("hybrid", "gpu_hybrid", "gpu_hybrid", "gpu_hybrid_desc"),
            ("ultimate", "gpu_ultimate", "gpu_ultimate", "gpu_ultimate_desc"),
        ):
            btn = Gtk.Button()
            btn.add_css_class("mode-card")
            btn.set_vexpand(True)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            box.set_valign(Gtk.Align.CENTER)

            top_r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top_r.append(self._mono_icon(icon_n, size=18))
            t_lbl = self._bind_text(Gtk.Label(xalign=0.0), t_key)
            t_lbl.add_css_class("card-title")
            t_lbl.set_hexpand(True)
            top_r.append(t_lbl)

            d_lbl = self._bind_text(Gtk.Label(xalign=0.0), d_key)
            d_lbl.add_css_class("card-desc")
            d_lbl.set_wrap(True)

            box.append(top_r)
            box.append(d_lbl)
            btn.set_child(box)
            btn.connect("clicked", lambda _b, m=g_id: self._on_select_gpu_mode(m))
            row.append(btn)
            registry[g_id] = btn
        return row

    # ------------------------------------------------------------------
    # Page 2: Fan Curves
    # ------------------------------------------------------------------
    def _build_fans_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(18)
        page.set_margin_start(18)
        page.set_margin_end(18)
        page.set_hexpand(True)
        page.set_vexpand(True)

        ctrl_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        ctrl_card.add_css_class("surface-card")
        ctrl_card.set_hexpand(True)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        titles.set_hexpand(True)
        f_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_fan_studio")
        f_eye.add_css_class("section-eyebrow")
        f_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_fan_sub")
        f_sub.add_css_class("section-sub")
        titles.append(f_eye)
        titles.append(f_sub)
        top_row.append(titles)

        prof_tabs = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        prof_tabs.set_valign(Gtk.Align.CENTER)
        for p_id, p_key in (
            ("quiet", "profile_quiet"),
            ("balanced", "profile_balanced"),
            ("performance", "profile_performance"),
        ):
            btn = self._bind_text(Gtk.Button(), p_key, "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, p=p_id: self._select_fan_edit_profile(p))
            prof_tabs.append(btn)
            self._fan_prof_btns[p_id] = btn
        top_row.append(prof_tabs)
        ctrl_card.append(top_row)

        self.fan_authority_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.fan_authority_box.add_css_class("authority-box-factory")

        auth_text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        auth_text_col.set_hexpand(True)
        auth_text_col.set_valign(Gtk.Align.CENTER)
        self.fan_authority_title = Gtk.Label(xalign=0.0)
        self.fan_authority_title.add_css_class("card-title")
        self.fan_authority_desc = Gtk.Label(xalign=0.0)
        self.fan_authority_desc.add_css_class("card-desc")
        self.fan_authority_desc.set_wrap(True)
        auth_text_col.append(self.fan_authority_title)
        auth_text_col.append(self.fan_authority_desc)
        self.fan_authority_box.append(auth_text_col)

        auth_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        auth_actions.set_valign(Gtk.Align.CENTER)

        self.sw_fan_custom = Gtk.Switch()
        self.sw_fan_custom.set_valign(Gtk.Align.CENTER)
        self.sw_fan_custom.connect("notify::active", self._on_fan_custom_switch)
        auth_actions.append(self.sw_fan_custom)

        self.btn_return_factory = self._bind_text(
            Gtk.Button(), "fan_return_factory", "set_label"
        )
        self.btn_return_factory.set_tooltip_text(i18n.t("fan_return_factory_tip"))
        self.btn_return_factory.add_css_class("subtle-action")
        self.btn_return_factory.connect("clicked", self._on_reset_fan_bios)
        auth_actions.append(self.btn_return_factory)

        self.btn_reset_recommended = self._bind_text(
            Gtk.Button(), "fan_reset_recommended", "set_label"
        )
        self.btn_reset_recommended.set_tooltip_text(i18n.t("fan_reset_recommended_tip"))
        self.btn_reset_recommended.add_css_class("subtle-action")
        self.btn_reset_recommended.connect("clicked", self._on_reset_fan_recommended)
        auth_actions.append(self.btn_reset_recommended)

        self.fan_authority_box.append(auth_actions)
        ctrl_card.append(self.fan_authority_box)

        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        p_lbl = self._bind_text(Gtk.Label(xalign=0.0), "fan_preset_label")
        p_lbl.add_css_class("card-desc")
        preset_row.append(p_lbl)

        presets_wrap = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        presets_wrap.set_hexpand(True)
        for preset_id, label_k in (
            ("silent_zero", "preset_silent_zero"),
            ("ac_balanced", "preset_ac_balanced"),
            ("ac_turbo", "preset_ac_turbo"),
            ("max_cool", "preset_max_cool"),
            ("full_blast", "preset_full_blast"),
        ):
            p_btn = self._bind_text(Gtk.Button(), label_k, "set_label")
            p_btn.add_css_class("seg-pill")
            p_btn.connect("clicked", lambda _b, pid=preset_id: self._load_fan_preset(pid))
            presets_wrap.append(p_btn)
        preset_row.append(presets_wrap)

        btn_apply = self._bind_text(Gtk.Button(), "fan_apply", "set_label")
        btn_apply.add_css_class("primary-action")
        btn_apply.connect("clicked", self._on_apply_fan_curves)
        preset_row.append(btn_apply)

        ctrl_card.append(preset_row)
        page.append(ctrl_card)

        editors_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        editors_row.set_homogeneous(True)
        editors_row.set_hexpand(True)
        editors_row.set_vexpand(True)

        self.cpu_curve_editor = FanCurveEditor(
            i18n.t("fan_cpu_curve"),
            on_changed=lambda _pts: self._on_curve_dragged(),
        )
        self._bind_text(self.cpu_curve_editor, "fan_cpu_curve", "set_title")

        self.gpu_curve_editor = FanCurveEditor(
            i18n.t("fan_gpu_curve"),
            on_changed=lambda _pts: self._on_curve_dragged(),
        )
        self._bind_text(self.gpu_curve_editor, "fan_gpu_curve", "set_title")

        editors_row.append(self.cpu_curve_editor)
        editors_row.append(self.gpu_curve_editor)
        page.append(editors_row)
        return page

    # ------------------------------------------------------------------
    # Page 3: Keyboard Aura
    # ------------------------------------------------------------------
    def _build_aura_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(18)
        page.set_margin_start(18)
        page.set_margin_end(18)
        page.set_hexpand(True)
        page.set_vexpand(True)

        prev_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        prev_card.add_css_class("surface-card")
        prev_card.set_hexpand(True)
        prev_card.set_vexpand(True)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        t_box.set_hexpand(True)
        a_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_aura")
        a_eye.add_css_class("section-eyebrow")
        a_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_aura_sub")
        a_sub.add_css_class("section-sub")
        t_box.append(a_eye)
        t_box.append(a_sub)
        hdr.append(t_box)

        self.chip_aura_page = Gtk.Label(label="Fn + F4  •  Fn + ↑/↓")
        self.chip_aura_page.add_css_class("hotkey-chip")
        self.chip_aura_page.set_valign(Gtk.Align.CENTER)
        hdr.append(self.chip_aura_page)
        prev_card.append(hdr)

        self.kbd_preview = KeyboardAuraPreview()
        prev_card.append(self.kbd_preview)
        page.append(prev_card)

        split = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        split.set_homogeneous(True)
        split.set_hexpand(True)

        left_c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        left_c.add_css_class("surface-card")

        lbl_eff = self._bind_text(Gtk.Label(xalign=0.0), "aura_effect")
        lbl_eff.add_css_class("card-title")
        left_c.append(lbl_eff)

        eff_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        eff_row.set_homogeneous(True)
        for m_idx, m_key in AURA_MODES:
            btn = self._bind_text(Gtk.Button(), m_key, "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=m_idx: self._on_set_aura(mode=v))
            eff_row.append(btn)
            self._aura_btns_full[m_idx] = btn
        left_c.append(eff_row)

        lbl_br = self._bind_text(Gtk.Label(xalign=0.0), "aura_brightness")
        lbl_br.add_css_class("card-title")
        left_c.append(lbl_br)

        br_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        br_row.set_homogeneous(True)
        for lvl in range(4):
            btn = self._bind_text(Gtk.Button(), f"bright_{lvl}", "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=lvl: self._on_set_aura(brightness=v))
            br_row.append(btn)
            self._bright_btns_aura[lvl] = btn
        left_c.append(br_row)

        lbl_sp = self._bind_text(Gtk.Label(xalign=0.0), "aura_speed")
        lbl_sp.add_css_class("card-title")
        left_c.append(lbl_sp)

        sp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        sp_row.set_homogeneous(True)
        for s_idx in range(3):
            btn = self._bind_text(Gtk.Button(), f"speed_{s_idx}", "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=s_idx: self._on_set_aura(speed=v))
            sp_row.append(btn)
            self._speed_btns[s_idx] = btn
        left_c.append(sp_row)

        sl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sl_row.set_margin_top(4)
        sl_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        sl_txt.set_hexpand(True)
        sl_t = self._bind_text(Gtk.Label(xalign=0.0), "kbd_sleep_anim")
        sl_t.add_css_class("card-title")
        sl_d = self._bind_text(Gtk.Label(xalign=0.0), "kbd_sleep_anim_desc")
        sl_d.add_css_class("card-desc")
        sl_d.set_wrap(True)
        sl_txt.append(sl_t)
        sl_txt.append(sl_d)

        self.sw_kbd_sleep = Gtk.Switch()
        self.sw_kbd_sleep.set_valign(Gtk.Align.CENTER)
        self.sw_kbd_sleep.connect("notify::active", self._on_kbd_sleep_toggled)

        sl_row.append(sl_txt)
        sl_row.append(self.sw_kbd_sleep)
        left_c.append(sl_row)
        split.append(left_c)

        # Right card: Personal Editable Color Palette + HEX + Live R/G/B Sliders
        right_c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        right_c.add_css_class("surface-card")

        pal_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_sw = self._bind_text(Gtk.Label(xalign=0.0), "aura_presets")
        lbl_sw.add_css_class("card-title")
        lbl_sw.set_hexpand(True)
        pal_hdr.append(lbl_sw)

        self.btn_add_swatch = self._bind_text(Gtk.Button(), "aura_add_color", "set_label")
        self.btn_add_swatch.set_tooltip_text(i18n.t("aura_add_color_tip"))
        self.btn_add_swatch.add_css_class("primary-action")
        self.btn_add_swatch.connect("clicked", self._on_add_color_to_palette)
        pal_hdr.append(self.btn_add_swatch)

        self.btn_remove_swatch = self._bind_text(
            Gtk.Button(), "aura_remove_color", "set_label"
        )
        self.btn_remove_swatch.set_tooltip_text(i18n.t("aura_remove_color_tip"))
        self.btn_remove_swatch.add_css_class("danger-action")
        self.btn_remove_swatch.connect("clicked", self._on_remove_selected_color)
        pal_hdr.append(self.btn_remove_swatch)
        right_c.append(pal_hdr)

        self.palette_flow = Gtk.FlowBox()
        self.palette_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.palette_flow.set_max_children_per_line(14)
        self.palette_flow.set_column_spacing(8)
        self.palette_flow.set_row_spacing(8)
        self.palette_flow.set_halign(Gtk.Align.START)
        right_c.append(self.palette_flow)

        picker_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        p_lbl = self._bind_text(Gtk.Label(xalign=0.0), "aura_color")
        p_lbl.add_css_class("card-desc")
        p_lbl.set_hexpand(True)

        self.hex_entry = Gtk.Entry()
        self.hex_entry.add_css_class("hex-entry")
        self.hex_entry.set_max_length(7)
        self.hex_entry.set_width_chars(8)
        self.hex_entry.set_placeholder_text("#RRGGBB")
        self.hex_entry.connect("activate", self._on_hex_entry_committed)

        color_dialog = Gtk.ColorDialog()
        color_dialog.set_with_alpha(False)
        self.color_btn = Gtk.ColorDialogButton(dialog=color_dialog)
        self.color_btn.connect("notify::rgba", self._on_custom_color_picked)

        picker_row.append(p_lbl)
        picker_row.append(self.hex_entry)
        picker_row.append(self.color_btn)
        right_c.append(picker_row)

        sliders_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.scale_r = self._create_rgb_slider("R", sliders_box)
        self.scale_g = self._create_rgb_slider("G", sliders_box)
        self.scale_b = self._create_rgb_slider("B", sliders_box)
        right_c.append(sliders_box)

        split.append(right_c)
        page.append(split)
        return page

    def _create_rgb_slider(self, channel_label: str, parent: Gtk.Box) -> Gtk.Scale:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=channel_label)
        lbl.add_css_class("hotkey-chip")
        lbl.set_size_request(26, -1)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 255.0, 1.0)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.set_digits(0)
        scale.set_hexpand(True)
        scale.connect("value-changed", self._on_rgb_slider_changed)

        row.append(lbl)
        row.append(scale)
        parent.append(row)
        return scale

    # ------------------------------------------------------------------
    # Page 4: GPU & System
    # ------------------------------------------------------------------
    def _build_system_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(18)
        page.set_margin_start(18)
        page.set_margin_end(18)
        page.set_hexpand(True)
        page.set_vexpand(True)

        g_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=11)
        g_card.add_css_class("surface-card")
        g_card.set_hexpand(True)
        g_card.set_vexpand(True)

        g_t_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        g_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_mode")
        g_eye.add_css_class("section-eyebrow")
        g_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_sub")
        g_sub.add_css_class("section-sub")
        g_t_col.append(g_eye)
        g_t_col.append(g_sub)
        g_card.append(g_t_col)

        sys_gpu_row = self._create_gpu_mode_row(self._gpu_cards_sys)
        sys_gpu_row.set_vexpand(True)
        g_card.append(sys_gpu_row)

        self.gpu_banner_sys = Gtk.Label(xalign=0.0)
        self.gpu_banner_sys.add_css_class("info-banner")
        self.gpu_banner_sys.set_wrap(True)
        self.gpu_banner_sys.set_visible(False)
        g_card.append(self.gpu_banner_sys)
        page.append(g_card)

        b_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        b_card.add_css_class("surface-card")
        b_card.set_vexpand(True)

        b_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        bt_lbl = self._bind_text(Gtk.Label(xalign=0.0), "battery_limit")
        bt_lbl.add_css_class("card-title")
        bd_lbl = self._bind_text(Gtk.Label(xalign=0.0), "battery_limit_desc")
        bd_lbl.add_css_class("card-desc")
        bd_lbl.set_wrap(True)
        b_hdr.append(bt_lbl)
        b_hdr.append(bd_lbl)
        b_card.append(b_hdr)

        b_pills = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        b_pills.set_homogeneous(True)
        for lim, l_key in ((60, "bat_60"), (80, "bat_80"), (100, "bat_100")):
            btn = self._bind_text(Gtk.Button(), l_key, "set_label")
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, v=lim: self._on_set_charge_limit(v))
            b_pills.append(btn)
            self._bat_btns_sys[lim] = btn
        b_card.append(b_pills)

        od_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        od_row.set_vexpand(True)
        od_row.set_valign(Gtk.Align.CENTER)
        od_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        od_txt.set_hexpand(True)
        ot = self._bind_text(Gtk.Label(xalign=0.0), "panel_od")
        ot.add_css_class("card-title")
        od = self._bind_text(Gtk.Label(xalign=0.0), "panel_od_desc")
        od.add_css_class("card-desc")
        od.set_wrap(True)
        od_txt.append(ot)
        od_txt.append(od)

        self.sw_overdrive_sys = Gtk.Switch()
        self.sw_overdrive_sys.set_valign(Gtk.Align.CENTER)
        self.sw_overdrive_sys.connect("notify::active", self._on_overdrive_toggled)
        od_row.append(od_txt)
        od_row.append(self.sw_overdrive_sys)
        b_card.append(od_row)
        page.append(b_card)
        return page

    # ------------------------------------------------------------------
    # Page 5: App Settings (Themes, Language & Model-Specific Hotkeys)
    # ------------------------------------------------------------------
    def _build_settings_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(18)
        page.set_margin_start(18)
        page.set_margin_end(18)
        page.set_hexpand(True)
        page.set_vexpand(True)

        # 1. Appearance & Theme Selector
        th_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        th_card.add_css_class("surface-card")

        th_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        th_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_appearance")
        th_eye.add_css_class("section-eyebrow")
        th_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_appearance_sub")
        th_sub.add_css_class("section-sub")
        th_hdr.append(th_eye)
        th_hdr.append(th_sub)
        th_card.append(th_hdr)

        th_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        th_row.set_homogeneous(True)
        for theme_id in THEMES:
            spec = THEME_SPECS[theme_id]
            btn = Gtk.Button()
            btn.add_css_class("mode-card")
            inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            inner.set_halign(Gtk.Align.CENTER)

            dot = Gtk.DrawingArea()
            dot.set_content_width(14)
            dot.set_content_height(14)
            dot.set_valign(Gtk.Align.CENTER)
            rgb = spec.accent_rgb

            def _draw_dot(_a: Gtk.DrawingArea, cr: Any, w: int, h: int, c: tuple[float, float, float] = rgb) -> None:
                import math
                cr.arc(w / 2.0, h / 2.0, 5.5, 0, 2 * math.pi)
                cr.set_source_rgb(*c)
                cr.fill()

            dot.set_draw_func(_draw_dot)
            lbl = self._bind_text(Gtk.Label(), f"theme_{theme_id}")
            lbl.add_css_class("card-title")
            inner.append(dot)
            inner.append(lbl)
            btn.set_child(inner)
            btn.connect("clicked", lambda _b, tid=theme_id: self._on_select_theme(tid))
            th_row.append(btn)
            self._theme_btns[theme_id] = btn
        th_card.append(th_row)
        page.append(th_card)

        # 2. Language Selector
        lang_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        lang_card.add_css_class("surface-card")

        lang_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lang_txt.set_hexpand(True)
        l_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_language")
        l_eye.add_css_class("section-eyebrow")
        l_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_language_sub")
        l_sub.add_css_class("section-sub")
        lang_txt.append(l_eye)
        lang_txt.append(l_sub)
        lang_card.append(lang_txt)

        lang_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lang_btns.set_valign(Gtk.Align.CENTER)
        self.btn_lang_tr = self._bind_text(Gtk.Button(), "lang_tr", "set_label")
        self.btn_lang_tr.add_css_class("seg-pill")
        self.btn_lang_tr.connect("clicked", lambda _b: self._select_language("tr"))

        self.btn_lang_en = self._bind_text(Gtk.Button(), "lang_en", "set_label")
        self.btn_lang_en.add_css_class("seg-pill")
        self.btn_lang_en.connect("clicked", lambda _b: self._select_language("en"))

        lang_btns.append(self.btn_lang_tr)
        lang_btns.append(self.btn_lang_en)
        lang_card.append(lang_btns)
        page.append(lang_card)

        # 3. Model-Specific Hardware Hotkey Profile & OSD
        hk_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        hk_card.add_css_class("surface-card")
        hk_card.set_vexpand(True)

        hk_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        hk_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hk_hdr.set_hexpand(True)
        h_eye = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_hotkeys")
        h_eye.add_css_class("section-eyebrow")
        h_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_hotkeys_sub")
        h_sub.add_css_class("section-sub")
        hk_hdr.append(h_eye)
        hk_hdr.append(h_sub)
        hk_top.append(hk_hdr)

        btn_osd = self._bind_text(Gtk.Button(), "osd_test_btn", "set_label")
        btn_osd.add_css_class("subtle-action")
        btn_osd.set_valign(Gtk.Align.CENTER)
        btn_osd.connect("clicked", self._on_test_osd)
        hk_top.append(btn_osd)
        hk_card.append(hk_top)

        # Series Selector Pills
        hk_pills = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hk_pills.set_homogeneous(True)
        for pid, label_str, is_i18n in (
            ("auto", "hk_auto", True),
            ("tuf", "TUF Gaming", False),
            ("rog", "ROG", False),
            ("zenbook", "Zenbook / Vivobook", False),
            ("generic", "Generic ASUS", False),
        ):
            btn = (
                self._bind_text(Gtk.Button(), label_str, "set_label")
                if is_i18n
                else Gtk.Button(label=label_str)
            )
            btn.add_css_class("seg-pill")
            btn.connect("clicked", lambda _b, p=pid: self._on_select_hotkey_profile(p))
            hk_pills.append(btn)
            self._hk_profile_btns[pid] = btn
        hk_card.append(hk_pills)

        self.hk_active_profile_lbl = Gtk.Label(xalign=0.0)
        self.hk_active_profile_lbl.add_css_class("card-desc")
        hk_card.append(self.hk_active_profile_lbl)

        # Structured Shortcut Table for the active laptop series
        self.hk_table_chips: dict[str, Gtk.Label] = {}
        table_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for field_key, i18n_key in (
            ("open_app", "hk_open_app"),
            ("fan_mode", "hk_fan_mode"),
            ("aura_mode", "hk_aura_mode"),
            ("kbd_bright", "hk_kbd_bright"),
        ):
            r_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            r_box.add_css_class("settings-row")
            r_lbl = self._bind_text(Gtk.Label(xalign=0.0), i18n_key)
            r_lbl.add_css_class("card-title")
            r_lbl.set_hexpand(True)
            chip = Gtk.Label(label="--")
            chip.add_css_class("hotkey-chip")
            r_box.append(r_lbl)
            r_box.append(chip)
            table_box.append(r_box)
            self.hk_table_chips[field_key] = chip

        hk_card.append(table_box)
        page.append(hk_card)
        return page

    # ------------------------------------------------------------------
    # Dynamic User Color Palette Rendering
    # ------------------------------------------------------------------
    def _rebuild_palette_widgets(self) -> None:
        colors = sanitize_saved_colors(self.config.aura.saved_colors)
        self.config.aura.saved_colors = colors
        sig = tuple((c[0], c[1], c[2]) for c in colors)
        if sig == self._palette_signature:
            return
        self._palette_signature = sig

        for flow in (self.palette_flow, self.ov_palette_box):
            while True:
                child = flow.get_first_child()
                if child is None:
                    break
                flow.remove(child)

        self._swatch_btns_aura.clear()
        self._swatch_btns_ov.clear()
        css_rules: list[str] = []

        for idx, (sr, sg, sb) in enumerate(colors):
            cls_name = f"user-swatch-{idx}"
            hex_str = f"#{sr:02X}{sg:02X}{sb:02X}"
            css_rules.append(
                f"button.{cls_name} {{ background-color: rgb({sr}, {sg}, {sb}); }}"
            )

            s_btn = Gtk.Button()
            s_btn.set_tooltip_text(f"{hex_str}  ({sr}, {sg}, {sb})")
            s_btn.add_css_class("swatch-btn")
            s_btn.add_css_class(cls_name)
            s_btn.connect(
                "clicked",
                lambda _b, rgb=(sr, sg, sb): self._on_set_aura(
                    red=rgb[0], green=rgb[1], blue=rgb[2]
                ),
            )
            right_click = Gtk.GestureClick()
            right_click.set_button(3)
            right_click.connect(
                "pressed",
                lambda _g, _n, _x, _y, rgb=(sr, sg, sb): self._remove_color_rgb(rgb),
            )
            s_btn.add_controller(right_click)
            self.palette_flow.append(s_btn)
            self._swatch_btns_aura.append((s_btn, (sr, sg, sb)))

            ov_btn = Gtk.Button()
            ov_btn.set_tooltip_text(hex_str)
            ov_btn.add_css_class("swatch-btn")
            ov_btn.add_css_class(cls_name)
            ov_btn.connect(
                "clicked",
                lambda _b, rgb=(sr, sg, sb): self._on_set_aura(
                    red=rgb[0], green=rgb[1], blue=rgb[2]
                ),
            )
            self.ov_palette_box.append(ov_btn)
            self._swatch_btns_ov.append((ov_btn, (sr, sg, sb)))

        self._swatch_css_provider.load_from_string("\n".join(css_rules))

    # ------------------------------------------------------------------
    # State Sync & RPC Dispatch
    # ------------------------------------------------------------------
    def refresh_full_state(self) -> None:
        if self.client.is_available():
            try:
                data = self.client.request("get_state")
                self.daemon_online = True
                self.device_info = data.get("device", self.device_info)
                self.config = PersistentConfig.from_dict(data.get("config") or {})
                self.editing_fan_profile = self.config.profile
                self.gpu_status = data.get("gpu", self.gpu_status)
                if data.get("hotkey_profile"):
                    self.hotkey_profile_info = data["hotkey_profile"]
                telem = data.get("telemetry") or {}
                self.full_fan_active = bool(telem.get("full_fan", False))
                apply_app_theme(self.config.theme)
                i18n.set_lang(self.config.language)
                self._sync_ui_from_state()
                self._apply_telemetry_to_ui(telem)
                return
            except Exception as exc:
                log.warning("Daemon RPC failed, falling back to read-only sysfs: %s", exc)

        self.daemon_online = False
        self.config.profile = self.local_hw.get_profile()
        self.config.charge_limit = self.local_hw.get_charge_limit()
        self.config.panel_overdrive = self.local_hw.get_panel_overdrive()
        self.config.aura.brightness = self.local_hw.get_kbd_brightness()
        self.gpu_status = self.local_hw.get_gpu_status()
        self.config.desired_gpu_mode = self.gpu_status["mode"]
        self.hotkey_profile_info = resolve_hotkey_profile(self.config.hotkey_profile).to_dict()
        hw_fc = self.local_hw.read_hardware_fan_curves()
        if hw_fc.get("supported") and hw_fc.get("cpu"):
            self.config.fan_curves[self.config.profile] = ProfileFanConfig(
                enabled=bool(hw_fc.get("enabled", False)),
                cpu=hw_fc["cpu"],
                gpu=hw_fc["gpu"],
            )
        apply_app_theme(self.config.theme)
        self._sync_ui_from_state()
        self._apply_telemetry_to_ui(self.local_hw.get_telemetry())

    def _sync_ui_from_state(self) -> None:
        self._updating_ui = True
        try:
            self._apply_sidebar_collapsed(self.config.sidebar_collapsed)
            self._refresh_all_icon_colors()

            # Daemon status
            self.daemon_badge.remove_css_class("status-pill-ok")
            self.daemon_badge.remove_css_class("status-pill-warn")
            if self.daemon_online:
                self.daemon_badge.set_text(f"● {i18n.t('daemon_connected')}")
                self.daemon_badge.add_css_class("status-pill-ok")
                self.offline_banner.set_visible(False)
            else:
                self.daemon_badge.set_text(f"● {i18n.t('daemon_readonly')}")
                self.daemon_badge.add_css_class("status-pill-warn")
                self.offline_banner.set_text(f"{i18n.t('daemon_start_hint')}  (./install.sh)")
                self.offline_banner.set_visible(True)

            # Dynamic Model Hotkey Labels
            labels = self.hotkey_profile_info.get("labels") or {}
            fan_key_txt = labels.get("fan_mode", "Fn + F5")
            aura_key_txt = labels.get("aura_mode", "Fn + F4")
            bright_key_txt = labels.get("kbd_bright", "Fn + ↑ / ↓")
            self.chip_fan_ov.set_text(fan_key_txt)
            self.chip_aura_ov.set_text(aura_key_txt)
            self.chip_aura_page.set_text(f"{aura_key_txt}  •  {bright_key_txt}")

            self.hk_active_profile_lbl.set_text(
                f"{i18n.t('hk_detected_label')}: {self.hotkey_profile_info.get('display_name', 'ASUS')}"
            )
            for fk, chip in self.hk_table_chips.items():
                chip.set_text(labels.get(fk, "--"))
            for pid, btn in self._hk_profile_btns.items():
                if pid == self.config.hotkey_profile:
                    btn.add_css_class("active")
                else:
                    btn.remove_css_class("active")

            # Theme & Language buttons in Settings
            for tid, btn in self._theme_btns.items():
                if tid == self.config.theme:
                    btn.add_css_class("active")
                else:
                    btn.remove_css_class("active")

            self.btn_lang_tr.remove_css_class("active")
            self.btn_lang_en.remove_css_class("active")
            (self.btn_lang_tr if i18n.lang == "tr" else self.btn_lang_en).add_css_class("active")

            # Full-speed fan button & Profile cards
            if self.full_fan_active:
                self.btn_full_fan.set_label(i18n.t("full_fan_active"))
                self.btn_full_fan.add_css_class("active")
            else:
                self.btn_full_fan.set_label(i18n.t("full_fan_btn"))
                self.btn_full_fan.remove_css_class("active")

            for p_id, (btn, c_badge) in self._profile_cards.items():
                if p_id == self.config.profile:
                    btn.add_css_class("active")
                else:
                    btn.remove_css_class("active")
                fc_obj = self.config.fan_curves.get(p_id)
                c_badge.set_visible(bool(fc_obj and fc_obj.enabled))

            # GPU cards
            active_gpu = self.config.desired_gpu_mode or self.gpu_status.get("mode", "hybrid")
            for reg in (self._gpu_cards_ov, self._gpu_cards_sys):
                for g_id, btn in reg.items():
                    if g_id == active_gpu:
                        btn.add_css_class("active")
                    else:
                        btn.remove_css_class("active")

            pending_reb = bool(self.gpu_status.get("pending_reboot")) or (
                self.gpu_transition_note == "pending_reboot"
            )
            deferred_eco = self.gpu_transition_note == "deferred_eco" or (
                self.config.desired_gpu_mode == "eco" and self.gpu_status.get("mode") != "eco"
            )
            for banner in (self.gpu_banner_ov, self.gpu_banner_sys):
                if pending_reb:
                    banner.set_text(i18n.t("gpu_pending_reboot"))
                    banner.set_visible(True)
                elif deferred_eco:
                    banner.set_text(i18n.t("gpu_pending_eco"))
                    banner.set_visible(True)
                else:
                    banner.set_visible(False)

            # Aura & Personal Palette
            self._rebuild_palette_widgets()
            aura = self.config.aura
            for reg in (self._bright_btns_ov, self._bright_btns_aura):
                for lvl, btn in reg.items():
                    if lvl == aura.brightness:
                        btn.add_css_class("active")
                    else:
                        btn.remove_css_class("active")

            for reg in (self._aura_btns_ov, self._aura_btns_full):
                for m_idx, btn in reg.items():
                    if m_idx == aura.mode:
                        btn.add_css_class("active")
                    else:
                        btn.remove_css_class("active")

            for s_idx, btn in self._speed_btns.items():
                if s_idx == aura.speed:
                    btn.add_css_class("active")
                else:
                    btn.remove_css_class("active")

            cur_rgb = (aura.red, aura.green, aura.blue)
            in_palette = False
            for reg_list in (self._swatch_btns_aura, self._swatch_btns_ov):
                for s_btn, s_rgb in reg_list:
                    if s_rgb == cur_rgb:
                        s_btn.add_css_class("active")
                        in_palette = True
                    else:
                        s_btn.remove_css_class("active")

            self.btn_add_swatch.set_sensitive(not in_palette and len(aura.saved_colors) < 24)
            self.btn_remove_swatch.set_sensitive(in_palette and len(aura.saved_colors) > 1)

            hex_code = f"#{aura.red:02X}{aura.green:02X}{aura.blue:02X}"
            if self.hex_entry.get_text().upper() != hex_code:
                self.hex_entry.set_text(hex_code)

            self.scale_r.set_value(float(aura.red))
            self.scale_g.set_value(float(aura.green))
            self.scale_b.set_value(float(aura.blue))

            rgba = Gdk.RGBA()
            rgba.red = aura.red / 255.0
            rgba.green = aura.green / 255.0
            rgba.blue = aura.blue / 255.0
            rgba.alpha = 1.0
            self.color_btn.set_rgba(rgba)
            self.sw_kbd_sleep.set_active(aura.sleep)
            self.kbd_preview.set_aura_state(
                aura.brightness, aura.mode, aura.red, aura.green, aura.blue, aura.speed
            )

            # Battery & Display Overdrive
            for reg in (self._bat_btns_ov, self._bat_btns_sys):
                for lim, btn in reg.items():
                    if abs(self.config.charge_limit - lim) <= 5:
                        btn.add_css_class("active")
                    else:
                        btn.remove_css_class("active")

            self.sw_overdrive_ov.set_active(self.config.panel_overdrive)
            self.sw_overdrive_sys.set_active(self.config.panel_overdrive)

            # Fan Curve Studio & Authority Box
            if self.editing_fan_profile not in PROFILES:
                self.editing_fan_profile = self.config.profile
            for p_id, btn in self._fan_prof_btns.items():
                if p_id == self.editing_fan_profile:
                    btn.add_css_class("active")
                else:
                    btn.remove_css_class("active")

            fc = self.config.fan_curves[self.editing_fan_profile]
            self.sw_fan_custom.set_active(fc.enabled)

            for cls in ("authority-box-factory", "authority-box-custom", "authority-box-full"):
                self.fan_authority_box.remove_css_class(cls)

            is_this_full = self.full_fan_active and (
                self.editing_fan_profile == self.config.profile
            )
            if is_this_full:
                self.fan_authority_box.add_css_class("authority-box-full")
                self.fan_authority_title.set_text(i18n.t("fan_authority_full"))
                self.fan_authority_desc.set_text(i18n.t("fan_authority_full_desc"))
                self.btn_return_factory.set_sensitive(True)
            elif fc.enabled:
                self.fan_authority_box.add_css_class("authority-box-custom")
                self.fan_authority_title.set_text(i18n.t("fan_authority_custom"))
                self.fan_authority_desc.set_text(i18n.t("fan_authority_custom_desc"))
                self.btn_return_factory.set_sensitive(True)
            else:
                self.fan_authority_box.add_css_class("authority-box-factory")
                self.fan_authority_title.set_text(i18n.t("fan_authority_factory"))
                self.fan_authority_desc.set_text(i18n.t("fan_authority_factory_desc"))
                self.btn_return_factory.set_sensitive(False)

            self.cpu_curve_editor.set_points(fc.cpu)
            self.gpu_curve_editor.set_points(fc.gpu)
        finally:
            self._updating_ui = False

    def _apply_telemetry_to_ui(self, t: dict[str, Any]) -> None:
        if not t:
            return
        cpu_t = float(t.get("cpu_temp", 0.0))
        cpu_rpm = int(t.get("cpu_fan_rpm", 0))
        gpu_rpm = int(t.get("gpu_fan_rpm", 0))
        dgpu_state = t.get("dgpu_state", "active")
        dgpu_t = t.get("dgpu_temp")
        igpu_t = float(t.get("igpu_temp", 0.0))
        dgpu_w = t.get("dgpu_power_w")

        bat_pct = t.get("battery_percent", 100)
        self.gauge_cpu_temp.update_metric(
            cpu_t,
            f"{cpu_t:.1f} °C",
            f"Pil %{bat_pct}" if i18n.lang == "tr" else f"Bat {bat_pct}%",
        )

        if dgpu_state == "disabled":
            self.gauge_gpu_temp.update_metric(igpu_t, f"{igpu_t:.1f} °C", i18n.t("dgpu_disabled"))
            eff_gpu_t = igpu_t
        elif dgpu_state == "sleeping" or dgpu_t is None:
            self.gauge_gpu_temp.update_metric(igpu_t, f"{igpu_t:.1f} °C", i18n.t("dgpu_sleeping"))
            eff_gpu_t = igpu_t
        else:
            w_sub = (
                f"{dgpu_w:.0f} W" if dgpu_w is not None else i18n.t("dgpu_active")
            )
            self.gauge_gpu_temp.update_metric(float(dgpu_t), f"{float(dgpu_t):.1f} °C", w_sub)
            eff_gpu_t = float(dgpu_t)

        self.gauge_cpu_fan.update_metric(float(cpu_rpm), f"{cpu_rpm} {i18n.t('rpm_unit')}", "PWM1")
        self.gauge_gpu_fan.update_metric(float(gpu_rpm), f"{gpu_rpm} {i18n.t('rpm_unit')}", "PWM2")

        if "full_fan" in t and bool(t["full_fan"]) != self.full_fan_active:
            self.full_fan_active = bool(t["full_fan"])
            self._sync_ui_from_state()

        self.cpu_curve_editor.update_live_telemetry(cpu_t, cpu_rpm)
        self.gpu_curve_editor.update_live_telemetry(eff_gpu_t, gpu_rpm)

    # ------------------------------------------------------------------
    # Telemetry Polling Lifecycle
    # ------------------------------------------------------------------
    def _on_window_map(self, *_args: object) -> None:
        self.refresh_full_state()
        if self._poll_timer_id is None:
            self._poll_timer_id = GLib.timeout_add(900, self._on_poll_tick)

    def _on_window_unmap(self, *_args: object) -> None:
        if self._poll_timer_id is not None:
            GLib.source_remove(self._poll_timer_id)
            self._poll_timer_id = None

    def _on_poll_tick(self) -> bool:
        if not self.get_mapped():
            self._poll_timer_id = None
            return False
        try:
            if self.client.is_available():
                t = self.client.request("get_telemetry")
                self.daemon_online = True
            else:
                t = self.local_hw.get_telemetry()
                self.daemon_online = False
            self._apply_telemetry_to_ui(t)
        except Exception:
            pass
        return True

    # ------------------------------------------------------------------
    # App Preferences, Theme, Sidebar & Hotkey Profile Handlers
    # ------------------------------------------------------------------
    def _rpc_async(
        self,
        action: str,
        on_done: Callable[[dict[str, Any]], None] | None = None,
        **params: Any,
    ) -> None:
        if not self.client.is_available():
            return

        def worker() -> None:
            try:
                res = self.client.request(action, **params)
                if on_done:
                    GLib.idle_add(on_done, res)
            except Exception as exc:
                log.warning("RPC %s error: %s", action, exc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_toggle_sidebar(self, *_args: object) -> None:
        self.config.sidebar_collapsed = not self.config.sidebar_collapsed
        self._apply_sidebar_collapsed(self.config.sidebar_collapsed)
        self._rpc_async("set_app_prefs", sidebar_collapsed=self.config.sidebar_collapsed)

    def _on_select_theme(self, theme_id: str) -> None:
        if self._updating_ui or theme_id not in THEME_SPECS:
            return
        self.config.theme = theme_id
        apply_app_theme(theme_id)
        self._sync_ui_from_state()
        self._rpc_async("set_app_prefs", theme=theme_id)

    def _on_select_hotkey_profile(self, profile_id: str) -> None:
        if self._updating_ui:
            return
        self.config.hotkey_profile = profile_id
        self.hotkey_profile_info = resolve_hotkey_profile(profile_id).to_dict()
        self._sync_ui_from_state()
        self._rpc_async("set_app_prefs", hotkey_profile=profile_id)

    def _select_language(self, lang: str) -> None:
        i18n.set_lang(lang)
        self.config.language = lang
        self._rpc_async("set_language", language=lang)

    # ------------------------------------------------------------------
    # Hardware Action Handlers
    # ------------------------------------------------------------------
    def _on_select_profile(self, profile: str) -> None:
        if self._updating_ui:
            return
        self.full_fan_active = False
        self.config.profile = profile
        self.editing_fan_profile = profile
        self._sync_ui_from_state()
        self._rpc_async("set_profile", profile=profile, show_osd=False)

    def _on_toggle_full_fan(self, *_args: object) -> None:
        if self._updating_ui:
            return
        target = not self.full_fan_active
        self.full_fan_active = target
        self._sync_ui_from_state()
        self._rpc_async("set_full_fan", enabled=target, show_osd=False)

    def _on_select_gpu_mode(self, mode: str) -> None:
        if self._updating_ui or mode not in GPU_MODES:
            return
        self.config.desired_gpu_mode = mode
        self._sync_ui_from_state()

        def after_gpu(res: dict[str, Any]) -> None:
            self.gpu_status = res
            self.gpu_transition_note = res.get("transition_note", "")
            self._sync_ui_from_state()

        self._rpc_async("set_gpu_mode", on_done=after_gpu, mode=mode)

    def _on_set_aura(self, show_osd: bool = False, **changes: Any) -> None:
        if self._updating_ui:
            return
        for k, v in changes.items():
            setattr(self.config.aura, k, v)
        self._sync_ui_from_state()
        self._rpc_async("set_aura", show_osd=show_osd, **changes)

    def _on_add_color_to_palette(self, *_args: object) -> None:
        if self._updating_ui:
            return
        rgb = [self.config.aura.red, self.config.aura.green, self.config.aura.blue]
        saved = [list(c) for c in self.config.aura.saved_colors]
        if rgb not in saved and len(saved) < 24:
            saved.append(rgb)
            self._on_set_aura(saved_colors=saved)

    def _on_remove_selected_color(self, *_args: object) -> None:
        rgb = (self.config.aura.red, self.config.aura.green, self.config.aura.blue)
        self._remove_color_rgb(rgb)

    def _remove_color_rgb(self, rgb: tuple[int, int, int]) -> None:
        if self._updating_ui:
            return
        target = [rgb[0], rgb[1], rgb[2]]
        saved = [list(c) for c in self.config.aura.saved_colors if list(c) != target]
        if not saved:
            return
        self._on_set_aura(saved_colors=saved)

    def _on_hex_entry_committed(self, entry: Gtk.Entry) -> None:
        if self._updating_ui:
            return
        m = HEX_COLOR_RE.match(entry.get_text().strip())
        if not m:
            self._sync_ui_from_state()
            return
        hx = m.group(1)
        self._on_set_aura(
            red=int(hx[0:2], 16),
            green=int(hx[2:4], 16),
            blue=int(hx[4:6], 16),
        )

    def _on_rgb_slider_changed(self, _scale: Gtk.Scale) -> None:
        if self._updating_ui:
            return
        r = max(0, min(255, int(round(self.scale_r.get_value()))))
        g = max(0, min(255, int(round(self.scale_g.get_value()))))
        b = max(0, min(255, int(round(self.scale_b.get_value()))))
        if (r, g, b) == (self.config.aura.red, self.config.aura.green, self.config.aura.blue):
            return
        self.config.aura.red = r
        self.config.aura.green = g
        self.config.aura.blue = b
        self._sync_ui_from_state()
        if self._rgb_slider_debounce_id is not None:
            GLib.source_remove(self._rgb_slider_debounce_id)
        self._rgb_slider_debounce_id = GLib.timeout_add(65, self._flush_debounced_rgb)

    def _flush_debounced_rgb(self) -> bool:
        self._rgb_slider_debounce_id = None
        self._rpc_async(
            "set_aura",
            show_osd=False,
            red=self.config.aura.red,
            green=self.config.aura.green,
            blue=self.config.aura.blue,
        )
        return False

    def _on_custom_color_picked(self, btn: Gtk.ColorDialogButton, _pspec: object) -> None:
        if self._updating_ui:
            return
        rgba = btn.get_rgba()
        r = max(0, min(255, int(round(rgba.red * 255))))
        g = max(0, min(255, int(round(rgba.green * 255))))
        b = max(0, min(255, int(round(rgba.blue * 255))))
        if (r, g, b) != (self.config.aura.red, self.config.aura.green, self.config.aura.blue):
            self._on_set_aura(red=r, green=g, blue=b)

    def _on_kbd_sleep_toggled(self, sw: Gtk.Switch, _pspec: object) -> None:
        if self._updating_ui:
            return
        self._on_set_aura(sleep=sw.get_active())

    def _on_set_charge_limit(self, limit: int) -> None:
        if self._updating_ui:
            return
        self.config.charge_limit = limit
        self._sync_ui_from_state()
        self._rpc_async("set_charge_limit", limit=limit)

    def _on_overdrive_toggled(self, sw: Gtk.Switch, _pspec: object) -> None:
        if self._updating_ui:
            return
        val = sw.get_active()
        self.config.panel_overdrive = val
        self._sync_ui_from_state()
        self._rpc_async("set_panel_overdrive", enabled=val)

    def _select_fan_edit_profile(self, prof: str) -> None:
        self.editing_fan_profile = prof
        self._sync_ui_from_state()

    def _on_fan_custom_switch(self, sw: Gtk.Switch, _pspec: object) -> None:
        if self._updating_ui:
            return
        fc = self.config.fan_curves[self.editing_fan_profile]
        fc.enabled = sw.get_active()
        if not fc.enabled:
            self.full_fan_active = False
        self._sync_ui_from_state()
        self._commit_fan_curves(activate_profile=True)

    def _load_fan_preset(self, preset_id: str) -> None:
        preset = FAN_PRESETS.get(preset_id)
        if not preset:
            return
        fc = self.config.fan_curves[self.editing_fan_profile]
        fc.cpu = [list(pt) for pt in preset["cpu"]]
        fc.gpu = [list(pt) for pt in preset["gpu"]]
        fc.enabled = True
        self.full_fan_active = preset_id == "full_blast"
        self._sync_ui_from_state()
        self._commit_fan_curves(activate_profile=True)

    def _on_reset_fan_recommended(self, *_args: object) -> None:
        rec_preset_id = DEFAULT_PROFILE_PRESET.get(self.editing_fan_profile, "ac_balanced")
        self._load_fan_preset(rec_preset_id)

    def _on_curve_dragged(self) -> None:
        if self._updating_ui:
            return
        prof = self.editing_fan_profile
        fc = self.config.fan_curves[prof]
        fc.enabled = True
        fc.cpu = self.cpu_curve_editor.get_points()
        fc.gpu = self.gpu_curve_editor.get_points()
        self.full_fan_active = (
            all(p >= 98 for _, p in fc.cpu) and all(p >= 98 for _, p in fc.gpu)
        )
        self._sync_ui_from_state()
        self._commit_fan_curves(activate_profile=True)

    def _on_apply_fan_curves(self, *_args: object) -> None:
        prof = self.editing_fan_profile
        fc = self.config.fan_curves[prof]
        fc.enabled = True
        fc.cpu = self.cpu_curve_editor.get_points()
        fc.gpu = self.gpu_curve_editor.get_points()
        self.full_fan_active = (
            all(p >= 98 for _, p in fc.cpu) and all(p >= 98 for _, p in fc.gpu)
        )
        self._sync_ui_from_state()
        self._commit_fan_curves(activate_profile=True)

    def _commit_fan_curves(self, activate_profile: bool = True) -> None:
        prof = self.editing_fan_profile
        fc = self.config.fan_curves[prof]
        if activate_profile:
            self.config.profile = prof
            self._sync_ui_from_state()
        self._rpc_async(
            "set_fan_curve",
            profile=prof,
            enabled=fc.enabled,
            cpu=fc.cpu,
            gpu=fc.gpu,
            activate_profile=activate_profile,
        )

    def _on_reset_fan_bios(self, *_args: object) -> None:
        self.full_fan_active = False
        prof = self.editing_fan_profile
        self.config.fan_curves[prof].enabled = False
        self._sync_ui_from_state()
        self._rpc_async(
            "reset_fan_curve_bios",
            on_done=lambda _r: self.refresh_full_state(),
            profile=prof,
        )

    def _on_test_osd(self, *_args: object) -> None:
        self.osd.show_from_event(
            {
                "kind": "profile",
                "profile": self.config.profile,
                "custom_curve": self.config.fan_curves[self.config.profile].enabled,
                "full_fan": self.full_fan_active,
            }
        )
