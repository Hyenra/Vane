"""Main GTK4 / Libadwaita window for Vane — Apple StandBy & Control Center inspired UI."""

from __future__ import annotations

import logging
import math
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
from .widgets.icons import VectorIcon
from .widgets.keyboard_preview import KeyboardAuraPreview
from .widgets.standby_hero import StandByHeroWidget

log = logging.getLogger("vane.ui")

NAV_PRIMARY: tuple[tuple[str, str, str], ...] = (
    ("overview", "nav_dashboard", "nav_dashboard"),
    ("fans", "fan_turbine", "nav_fans"),
    ("aura", "nav_aura", "nav_aura"),
    ("system", "nav_system", "nav_system"),
)

HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


class AsusControlWindow(Adw.ApplicationWindow):
    """Apple StandBy & Control Center inspired hardware control window."""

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
        self.set_default_size(1140, 720)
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
        self._last_telemetry: dict[str, Any] = {}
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
        self._profile_btns: dict[str, Gtk.Button] = {}
        self._gpu_btns_ov: dict[str, Gtk.Button] = {}
        self._gpu_btns_sys: dict[str, Gtk.Button] = {}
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
        if self._last_telemetry:
            self._apply_telemetry_to_ui(self._last_telemetry)

    # ------------------------------------------------------------------
    # Shell Construction: True Collapsible Left Rail + Right Content Pane
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        shell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        shell.set_hexpand(True)
        shell.set_vexpand(True)
        self.set_content(shell)

        # 1. Collapsible Left Sidebar (strictly hexpand=False so it truly shrinks to 56px)
        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.sidebar.add_css_class("vane-sidebar")
        self.sidebar.set_hexpand(False)
        self.sidebar.set_halign(Gtk.Align.START)
        self.sidebar.set_size_request(196, -1)
        self.sidebar.set_vexpand(True)

        # Sidebar Top: Brand + Collapse/Expand Toggle
        self.sidebar_top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.sidebar_top_row.set_hexpand(False)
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
        self.btn_sidebar_toggle.set_hexpand(False)
        self.btn_sidebar_toggle.set_tooltip_text(i18n.t("sidebar_collapse_tip"))
        self.btn_sidebar_toggle.set_child(self._mono_icon("sidebar_toggle", size=18))
        self.btn_sidebar_toggle.connect("clicked", self._on_toggle_sidebar)
        self.sidebar_top_row.append(self.btn_sidebar_toggle)
        self.sidebar.append(self.sidebar_top_row)

        # Primary Navigation List
        nav_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        nav_list.set_vexpand(True)
        nav_list.set_hexpand(False)
        for tab_id, icon_name, label_key in NAV_PRIMARY:
            nav_list.append(self._make_nav_button(tab_id, icon_name, label_key))
        self.sidebar.append(nav_list)

        # Bottom Utility Navigation: Settings tab
        self.sidebar.append(self._make_nav_button("settings", "nav_settings", "nav_settings"))

        # Compact Device Identity Footer (hidden when collapsed)
        self.dev_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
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
            cpu_lbl.add_css_class("telem-chip")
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
        btn.set_hexpand(False)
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
        self.sidebar.set_hexpand(False)
        self.sidebar.set_size_request(56 if collapsed else 196, -1)
        self.brand_box.set_visible(not collapsed)
        self.dev_card.set_visible(not collapsed)
        self.sidebar_top_row.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.FILL)
        self.btn_sidebar_toggle.set_hexpand(False)
        self.btn_sidebar_toggle.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.END)

        for _tid, (btn, row, _ic, lbl, _key) in self._nav_buttons.items():
            lbl.set_visible(not collapsed)
            row.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.FILL)
            btn.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.FILL)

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

    @staticmethod
    def _clamp_page(child: Gtk.Widget, max_width: int = 1220, tight: int = 900) -> Adw.Clamp:
        clamp = Adw.Clamp()
        clamp.set_maximum_size(max_width)
        clamp.set_tightening_threshold(tight)
        clamp.set_hexpand(True)
        clamp.set_vexpand(True)
        clamp.set_child(child)
        return clamp

    def _update_page_header_title(self) -> None:
        _btn, _row, _ic, _lbl, key = self._nav_buttons[self._active_tab_id]
        self.page_title_lbl.set_text(i18n.t(key))

    def _refresh_all_icon_colors(self) -> None:
        t = get_active_theme()
        muted = (0.43, 0.43, 0.45) if t.is_light else (0.56, 0.56, 0.58)
        for ic in self._all_mono_icons:
            ic.set_color(muted)
        for tid, (_btn, _row, ic, _lbl, _key) in self._nav_buttons.items():
            ic.set_color(t.accent_rgb if tid == self._active_tab_id else muted)
        self.standby_hero.queue_draw()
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
    # Page 1: Apple StandBy 2-Column Stage (Zero AI Slop, Zero Stretching)
    # ------------------------------------------------------------------
    def _build_overview_page(self) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        outer.set_margin_top(16)
        outer.set_margin_bottom(22)
        outer.set_margin_start(22)
        outer.set_margin_end(22)
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_vexpand(True)

        self.offline_banner = Gtk.Label(xalign=0.0)
        self.offline_banner.add_css_class("info-banner")
        self.offline_banner.set_wrap(True)
        self.offline_banner.set_visible(False)
        outer.append(self.offline_banner)

        stage = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        stage.set_homogeneous(True)
        stage.set_hexpand(True)
        stage.set_vexpand(False)

        # LEFT STAGE: Giant Apple StandBy Clock + Paired Circular CPU/GPU Dials + RPM/Bat Strip
        self.standby_hero = StandByHeroWidget()
        self.standby_hero.set_content_height(520)
        stage.append(self.standby_hero)

        # RIGHT STAGE: Clean Stack of Borderless Control Center Squircles
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        right_col.set_hexpand(True)
        right_col.set_valign(Gtk.Align.FILL)

        # Tile 1: Performance & Cooling Mode
        prof_tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        prof_tile.add_css_class("standby-tile")

        prof_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_prof = self._bind_text(Gtk.Label(xalign=0.0), "sec_power_profile")
        lbl_prof.add_css_class("tile-heading")
        lbl_prof.set_hexpand(True)
        prof_hdr.append(lbl_prof)

        self.btn_full_fan = Gtk.Button(label=i18n.t("full_fan_btn"))
        self.btn_full_fan.add_css_class("full-fan-btn")
        self.btn_full_fan.set_valign(Gtk.Align.CENTER)
        self.btn_full_fan.connect("clicked", self._on_toggle_full_fan)
        prof_hdr.append(self.btn_full_fan)

        self.chip_fan_ov = Gtk.Label(label="Fn + F5")
        self.chip_fan_ov.add_css_class("hotkey-chip")
        self.chip_fan_ov.set_valign(Gtk.Align.CENTER)
        prof_hdr.append(self.chip_fan_ov)
        prof_tile.append(prof_hdr)

        prof_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        prof_well.add_css_class("seg-well")
        prof_well.set_homogeneous(True)
        for prof_id, title_k in (
            ("quiet", "profile_quiet"),
            ("balanced", "profile_balanced"),
            ("performance", "profile_performance"),
        ):
            btn = self._bind_text(Gtk.Button(), title_k, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, p=prof_id: self._on_select_profile(p))
            prof_well.append(btn)
            self._profile_btns[prof_id] = btn
        prof_tile.append(prof_well)

        self.prof_active_desc = Gtk.Label(xalign=0.0)
        self.prof_active_desc.add_css_class("tile-sub")
        self.prof_active_desc.set_wrap(True)
        prof_tile.append(self.prof_active_desc)
        right_col.append(prof_tile)

        # Tile 2: GPU Routing (auto-hidden on iGPU-only ultrabooks)
        caps = self.device_info.get("capabilities") or {}
        has_dgpu_ctrl = bool(caps.get("gpu_mux") or caps.get("dgpu_eco"))

        gpu_tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        gpu_tile.add_css_class("standby-tile")
        gpu_tile.set_visible(has_dgpu_ctrl)

        gpu_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_gpu = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_mode")
        lbl_gpu.add_css_class("tile-heading")
        lbl_gpu.set_hexpand(True)
        gpu_hdr.append(lbl_gpu)
        gpu_tile.append(gpu_hdr)

        gpu_tile.append(self._create_gpu_seg_well(self._gpu_btns_ov))

        self.gpu_active_desc_ov = Gtk.Label(xalign=0.0)
        self.gpu_active_desc_ov.add_css_class("tile-sub")
        self.gpu_active_desc_ov.set_wrap(True)
        gpu_tile.append(self.gpu_active_desc_ov)

        self.gpu_banner_ov = Gtk.Label(xalign=0.0)
        self.gpu_banner_ov.add_css_class("info-banner")
        self.gpu_banner_ov.set_wrap(True)
        self.gpu_banner_ov.set_visible(False)
        gpu_tile.append(self.gpu_banner_ov)
        right_col.append(gpu_tile)

        # Tile 3: Quick Keyboard Lighting
        aura_tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        aura_tile.add_css_class("standby-tile")

        qa_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_qa = self._bind_text(Gtk.Label(xalign=0.0), "sec_aura")
        lbl_qa.add_css_class("tile-heading")
        lbl_qa.set_hexpand(True)
        self.chip_aura_ov = Gtk.Label(label="Fn + F4")
        self.chip_aura_ov.add_css_class("hotkey-chip")
        qa_hdr.append(lbl_qa)
        qa_hdr.append(self.chip_aura_ov)
        aura_tile.append(qa_hdr)

        b_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        b_well.add_css_class("seg-well")
        b_well.set_homogeneous(True)
        for lvl in range(4):
            btn = self._bind_text(Gtk.Button(), f"bright_{lvl}", "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=lvl: self._on_set_aura(brightness=v))
            b_well.append(btn)
            self._bright_btns_ov[lvl] = btn
        aura_tile.append(b_well)

        m_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        m_well.add_css_class("seg-well")
        m_well.set_homogeneous(True)
        for m_idx, m_key in AURA_MODES:
            btn = self._bind_text(Gtk.Button(), m_key, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=m_idx: self._on_set_aura(mode=v))
            m_well.append(btn)
            self._aura_btns_ov[m_idx] = btn
        aura_tile.append(m_well)

        self.ov_palette_box = Gtk.FlowBox()
        self.ov_palette_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.ov_palette_box.set_max_children_per_line(14)
        self.ov_palette_box.set_column_spacing(8)
        self.ov_palette_box.set_row_spacing(8)
        self.ov_palette_box.set_halign(Gtk.Align.START)
        aura_tile.append(self.ov_palette_box)
        right_col.append(aura_tile)

        # Tile 4: Battery Care & Display Overdrive
        bd_tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        bd_tile.add_css_class("standby-tile")

        bat_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        lbl_bat = self._bind_text(Gtk.Label(xalign=0.0), "sec_battery")
        lbl_bat.add_css_class("tile-heading")
        lbl_bat.set_hexpand(True)
        bat_row.append(lbl_bat)

        bat_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        bat_well.add_css_class("seg-well")
        bat_well.set_homogeneous(True)
        for lim, l_key in ((60, "bat_60"), (80, "bat_80"), (100, "bat_100")):
            btn = self._bind_text(Gtk.Button(), l_key, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=lim: self._on_set_charge_limit(v))
            bat_well.append(btn)
            self._bat_btns_ov[lim] = btn
        bat_row.append(bat_well)
        bd_tile.append(bat_row)

        od_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        od_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        od_txt.set_hexpand(True)
        od_t = self._bind_text(Gtk.Label(xalign=0.0), "panel_od")
        od_t.add_css_class("card-title")
        od_d = self._bind_text(Gtk.Label(xalign=0.0), "panel_od_desc")
        od_d.add_css_class("tile-sub")
        od_txt.append(od_t)
        od_txt.append(od_d)

        self.sw_overdrive_ov = Gtk.Switch()
        self.sw_overdrive_ov.set_valign(Gtk.Align.CENTER)
        self.sw_overdrive_ov.connect("notify::active", self._on_overdrive_toggled)

        od_row.append(od_txt)
        od_row.append(self.sw_overdrive_ov)
        bd_tile.append(od_row)
        right_col.append(bd_tile)

        stage.append(right_col)
        outer.append(stage)
        return self._clamp_page(outer, max_width=1220, tight=920)

    def _create_gpu_seg_well(self, registry: dict[str, Gtk.Button]) -> Gtk.Box:
        well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        well.add_css_class("seg-well")
        well.set_homogeneous(True)
        for g_id, t_key in (
            ("eco", "gpu_eco"),
            ("hybrid", "gpu_hybrid"),
            ("ultimate", "gpu_ultimate"),
        ):
            btn = self._bind_text(Gtk.Button(), t_key, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, m=g_id: self._on_select_gpu_mode(m))
            well.append(btn)
            registry[g_id] = btn
        return well

    # ------------------------------------------------------------------
    # Page 2: Fan Curves
    # ------------------------------------------------------------------
    def _build_fans_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(22)
        page.set_margin_start(22)
        page.set_margin_end(22)
        page.set_hexpand(True)
        page.set_vexpand(True)

        ctrl_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        ctrl_card.add_css_class("standby-tile")
        ctrl_card.set_hexpand(True)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        titles.set_hexpand(True)
        f_title = self._bind_text(Gtk.Label(xalign=0.0), "sec_fan_studio")
        f_title.add_css_class("tile-heading")
        f_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_fan_sub")
        f_sub.add_css_class("tile-sub")
        titles.append(f_title)
        titles.append(f_sub)
        top_row.append(titles)

        prof_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        prof_well.add_css_class("seg-well")
        prof_well.set_valign(Gtk.Align.CENTER)
        for p_id, p_key in (
            ("quiet", "profile_quiet"),
            ("balanced", "profile_balanced"),
            ("performance", "profile_performance"),
        ):
            btn = self._bind_text(Gtk.Button(), p_key, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, p=p_id: self._select_fan_edit_profile(p))
            prof_well.append(btn)
            self._fan_prof_btns[p_id] = btn
        top_row.append(prof_well)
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
        p_lbl.add_css_class("tile-sub")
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

        editors_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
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
        return self._clamp_page(page, max_width=1360, tight=1000)

    # ------------------------------------------------------------------
    # Page 3: Keyboard Aura
    # ------------------------------------------------------------------
    def _build_aura_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_margin_top(16)
        page.set_margin_bottom(22)
        page.set_margin_start(22)
        page.set_margin_end(22)
        page.set_hexpand(True)

        prev_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        prev_card.add_css_class("standby-tile")
        prev_card.set_hexpand(True)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_box.set_hexpand(True)
        a_title = self._bind_text(Gtk.Label(xalign=0.0), "sec_aura")
        a_title.add_css_class("tile-heading")
        a_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_aura_sub")
        a_sub.add_css_class("tile-sub")
        t_box.append(a_title)
        t_box.append(a_sub)
        hdr.append(t_box)

        self.chip_aura_page = Gtk.Label(label="Fn + F4  •  Fn + ↑/↓")
        self.chip_aura_page.add_css_class("hotkey-chip")
        self.chip_aura_page.set_valign(Gtk.Align.CENTER)
        hdr.append(self.chip_aura_page)
        prev_card.append(hdr)

        self.kbd_preview = KeyboardAuraPreview()
        self.kbd_preview.set_vexpand(False)
        self.kbd_preview.set_content_height(210)
        prev_card.append(self.kbd_preview)
        page.append(prev_card)

        split = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        split.set_homogeneous(True)
        split.set_hexpand(True)

        left_c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        left_c.add_css_class("standby-tile")

        lbl_eff = self._bind_text(Gtk.Label(xalign=0.0), "aura_effect")
        lbl_eff.add_css_class("tile-heading")
        left_c.append(lbl_eff)

        eff_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        eff_well.add_css_class("seg-well")
        eff_well.set_homogeneous(True)
        for m_idx, m_key in AURA_MODES:
            btn = self._bind_text(Gtk.Button(), m_key, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=m_idx: self._on_set_aura(mode=v))
            eff_well.append(btn)
            self._aura_btns_full[m_idx] = btn
        left_c.append(eff_well)

        lbl_br = self._bind_text(Gtk.Label(xalign=0.0), "aura_brightness")
        lbl_br.add_css_class("tile-heading")
        left_c.append(lbl_br)

        br_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        br_well.add_css_class("seg-well")
        br_well.set_homogeneous(True)
        for lvl in range(4):
            btn = self._bind_text(Gtk.Button(), f"bright_{lvl}", "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=lvl: self._on_set_aura(brightness=v))
            br_well.append(btn)
            self._bright_btns_aura[lvl] = btn
        left_c.append(br_well)

        lbl_sp = self._bind_text(Gtk.Label(xalign=0.0), "aura_speed")
        lbl_sp.add_css_class("tile-heading")
        left_c.append(lbl_sp)

        sp_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        sp_well.add_css_class("seg-well")
        sp_well.set_homogeneous(True)
        for s_idx in range(3):
            btn = self._bind_text(Gtk.Button(), f"speed_{s_idx}", "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=s_idx: self._on_set_aura(speed=v))
            sp_well.append(btn)
            self._speed_btns[s_idx] = btn
        left_c.append(sp_well)

        sl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sl_row.set_margin_top(4)
        sl_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        sl_txt.set_hexpand(True)
        sl_t = self._bind_text(Gtk.Label(xalign=0.0), "kbd_sleep_anim")
        sl_t.add_css_class("card-title")
        sl_d = self._bind_text(Gtk.Label(xalign=0.0), "kbd_sleep_anim_desc")
        sl_d.add_css_class("tile-sub")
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
        right_c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right_c.add_css_class("standby-tile")

        pal_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_sw = self._bind_text(Gtk.Label(xalign=0.0), "aura_presets")
        lbl_sw.add_css_class("tile-heading")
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
        p_lbl.add_css_class("tile-sub")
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
        return self._clamp_page(page, max_width=1160, tight=900)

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
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        page.set_margin_top(16)
        page.set_margin_bottom(22)
        page.set_margin_start(22)
        page.set_margin_end(22)
        page.set_hexpand(True)

        g_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        g_card.add_css_class("standby-tile")
        g_card.set_hexpand(True)

        g_t_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        g_title = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_mode")
        g_title.add_css_class("tile-heading")
        g_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_gpu_sub")
        g_sub.add_css_class("tile-sub")
        g_t_col.append(g_title)
        g_t_col.append(g_sub)
        g_card.append(g_t_col)

        g_card.append(self._create_gpu_seg_well(self._gpu_btns_sys))

        self.gpu_active_desc_sys = Gtk.Label(xalign=0.0)
        self.gpu_active_desc_sys.add_css_class("tile-sub")
        self.gpu_active_desc_sys.set_wrap(True)
        g_card.append(self.gpu_active_desc_sys)

        self.gpu_banner_sys = Gtk.Label(xalign=0.0)
        self.gpu_banner_sys.add_css_class("info-banner")
        self.gpu_banner_sys.set_wrap(True)
        self.gpu_banner_sys.set_visible(False)
        g_card.append(self.gpu_banner_sys)
        page.append(g_card)

        b_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        b_card.add_css_class("standby-tile")

        b_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        bt_lbl = self._bind_text(Gtk.Label(xalign=0.0), "battery_limit")
        bt_lbl.add_css_class("tile-heading")
        bd_lbl = self._bind_text(Gtk.Label(xalign=0.0), "battery_limit_desc")
        bd_lbl.add_css_class("tile-sub")
        bd_lbl.set_wrap(True)
        b_hdr.append(bt_lbl)
        b_hdr.append(bd_lbl)
        b_card.append(b_hdr)

        b_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        b_well.add_css_class("seg-well")
        b_well.set_homogeneous(True)
        for lim, l_key in ((60, "bat_60"), (80, "bat_80"), (100, "bat_100")):
            btn = self._bind_text(Gtk.Button(), l_key, "set_label")
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, v=lim: self._on_set_charge_limit(v))
            b_well.append(btn)
            self._bat_btns_sys[lim] = btn
        b_card.append(b_well)

        od_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        od_row.set_margin_top(6)
        od_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        od_txt.set_hexpand(True)
        ot = self._bind_text(Gtk.Label(xalign=0.0), "panel_od")
        ot.add_css_class("card-title")
        od = self._bind_text(Gtk.Label(xalign=0.0), "panel_od_desc")
        od.add_css_class("tile-sub")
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
        return self._clamp_page(page, max_width=880, tight=700)

    # ------------------------------------------------------------------
    # Page 5: App Settings (Themes, Language & Model-Specific Hotkeys)
    # ------------------------------------------------------------------
    def _build_settings_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        page.set_margin_top(16)
        page.set_margin_bottom(22)
        page.set_margin_start(22)
        page.set_margin_end(22)
        page.set_hexpand(True)

        # 1. Appearance & Theme Selector
        th_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        th_card.add_css_class("standby-tile")

        th_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        th_title = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_appearance")
        th_title.add_css_class("tile-heading")
        th_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_appearance_sub")
        th_sub.add_css_class("tile-sub")
        th_hdr.append(th_title)
        th_hdr.append(th_sub)
        th_card.append(th_hdr)

        th_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        th_row.set_homogeneous(True)
        for theme_id in THEMES:
            spec = THEME_SPECS[theme_id]
            btn = Gtk.Button()
            btn.add_css_class("seg-pill")
            inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            inner.set_halign(Gtk.Align.CENTER)

            dot = Gtk.DrawingArea()
            dot.set_content_width(12)
            dot.set_content_height(12)
            dot.set_valign(Gtk.Align.CENTER)
            rgb = spec.accent_rgb

            def _draw_dot(
                _a: Gtk.DrawingArea,
                cr: Any,
                w: int,
                h: int,
                c: tuple[float, float, float] = rgb,
            ) -> None:
                cr.arc(w / 2.0, h / 2.0, 5.0, 0, 2 * math.pi)
                cr.set_source_rgb(*c)
                cr.fill()

            dot.set_draw_func(_draw_dot)
            lbl = self._bind_text(Gtk.Label(), f"theme_{theme_id}")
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
        lang_card.add_css_class("standby-tile")

        lang_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lang_txt.set_hexpand(True)
        l_title = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_language")
        l_title.add_css_class("tile-heading")
        l_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_language_sub")
        l_sub.add_css_class("tile-sub")
        lang_txt.append(l_title)
        lang_txt.append(l_sub)
        lang_card.append(lang_txt)

        lang_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        lang_well.add_css_class("seg-well")
        lang_well.set_valign(Gtk.Align.CENTER)
        self.btn_lang_tr = self._bind_text(Gtk.Button(), "lang_tr", "set_label")
        self.btn_lang_tr.add_css_class("seg-item")
        self.btn_lang_tr.connect("clicked", lambda _b: self._select_language("tr"))

        self.btn_lang_en = self._bind_text(Gtk.Button(), "lang_en", "set_label")
        self.btn_lang_en.add_css_class("seg-item")
        self.btn_lang_en.connect("clicked", lambda _b: self._select_language("en"))

        lang_well.append(self.btn_lang_tr)
        lang_well.append(self.btn_lang_en)
        lang_card.append(lang_well)
        page.append(lang_card)

        # 3. Model-Specific Hardware Hotkey Profile & OSD
        hk_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        hk_card.add_css_class("standby-tile")

        hk_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        hk_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hk_hdr.set_hexpand(True)
        h_title = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_hotkeys")
        h_title.add_css_class("tile-heading")
        h_sub = self._bind_text(Gtk.Label(xalign=0.0), "sec_settings_hotkeys_sub")
        h_sub.add_css_class("tile-sub")
        hk_hdr.append(h_title)
        hk_hdr.append(h_sub)
        hk_top.append(hk_hdr)

        btn_osd = self._bind_text(Gtk.Button(), "osd_test_btn", "set_label")
        btn_osd.add_css_class("subtle-action")
        btn_osd.set_valign(Gtk.Align.CENTER)
        btn_osd.connect("clicked", self._on_test_osd)
        hk_top.append(btn_osd)
        hk_card.append(hk_top)

        hk_well = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        hk_well.add_css_class("seg-well")
        hk_well.set_homogeneous(True)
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
            btn.add_css_class("seg-item")
            btn.connect("clicked", lambda _b, p=pid: self._on_select_hotkey_profile(p))
            hk_well.append(btn)
            self._hk_profile_btns[pid] = btn
        hk_card.append(hk_well)

        self.hk_active_profile_lbl = Gtk.Label(xalign=0.0)
        self.hk_active_profile_lbl.add_css_class("tile-sub")
        hk_card.append(self.hk_active_profile_lbl)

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
        return self._clamp_page(page, max_width=880, tight=700)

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

            # Full-speed fan button & Profile segmented control
            if self.full_fan_active:
                self.btn_full_fan.set_label(i18n.t("full_fan_active"))
                self.btn_full_fan.add_css_class("active")
            else:
                self.btn_full_fan.set_label(i18n.t("full_fan_btn"))
                self.btn_full_fan.remove_css_class("active")

            for p_id, btn in self._profile_btns.items():
                if p_id == self.config.profile:
                    btn.add_css_class("active")
                else:
                    btn.remove_css_class("active")

            prof_desc_key = f"profile_{self.config.profile}_desc"
            fc_active = self.config.fan_curves.get(self.config.profile)
            desc_str = i18n.t(prof_desc_key)
            if fc_active and fc_active.enabled:
                desc_str = f"{desc_str}  •  {i18n.t('fan_custom_active')}"
            self.prof_active_desc.set_text(desc_str)

            # GPU segmented controls
            active_gpu = self.config.desired_gpu_mode or self.gpu_status.get("mode", "hybrid")
            for reg in (self._gpu_btns_ov, self._gpu_btns_sys):
                for g_id, btn in reg.items():
                    if g_id == active_gpu:
                        btn.add_css_class("active")
                    else:
                        btn.remove_css_class("active")

            gpu_desc_txt = i18n.t(f"gpu_{active_gpu}_desc")
            self.gpu_active_desc_ov.set_text(gpu_desc_txt)
            self.gpu_active_desc_sys.set_text(gpu_desc_txt)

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

            if self._last_telemetry:
                self._push_standby_hero(self._last_telemetry)
        finally:
            self._updating_ui = False

    def _push_standby_hero(self, t: dict[str, Any]) -> None:
        cpu_t = float(t.get("cpu_temp", 0.0))
        cpu_rpm = int(t.get("cpu_fan_rpm", 0))
        gpu_rpm = int(t.get("gpu_fan_rpm", 0))
        dgpu_state = t.get("dgpu_state", "active")
        dgpu_t = t.get("dgpu_temp")
        igpu_t = float(t.get("igpu_temp", 0.0))
        dgpu_w = t.get("dgpu_power_w")
        bat_pct = int(t.get("battery_percent", 100))

        if dgpu_state == "disabled":
            eff_gpu_t = igpu_t
            gpu_sub = i18n.t("dgpu_disabled")
        elif dgpu_state == "sleeping" or dgpu_t is None:
            eff_gpu_t = igpu_t
            gpu_sub = i18n.t("dgpu_sleeping")
        else:
            eff_gpu_t = float(dgpu_t)
            gpu_sub = f"{dgpu_w:.0f} W" if dgpu_w is not None else i18n.t("dgpu_active")

        prof_lbl = i18n.t(f"profile_{self.config.profile}")
        self.standby_hero.update_state(
            cpu_temp=cpu_t,
            gpu_temp=eff_gpu_t,
            gpu_sub=gpu_sub,
            cpu_rpm=cpu_rpm,
            gpu_rpm=gpu_rpm,
            bat_pct=bat_pct,
            profile_label=prof_lbl,
            full_fan=self.full_fan_active,
        )

    def _apply_telemetry_to_ui(self, t: dict[str, Any]) -> None:
        if not t:
            return
        self._last_telemetry = t
        cpu_t = float(t.get("cpu_temp", 0.0))
        cpu_rpm = int(t.get("cpu_fan_rpm", 0))
        gpu_rpm = int(t.get("gpu_fan_rpm", 0))
        dgpu_state = t.get("dgpu_state", "active")
        dgpu_t = t.get("dgpu_temp")
        igpu_t = float(t.get("igpu_temp", 0.0))

        if dgpu_state in ("disabled", "sleeping") or dgpu_t is None:
            eff_gpu_t = igpu_t
        else:
            eff_gpu_t = float(dgpu_t)

        if "full_fan" in t and bool(t["full_fan"]) != self.full_fan_active:
            self.full_fan_active = bool(t["full_fan"])
            self._sync_ui_from_state()

        self._push_standby_hero(t)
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
            profile=prof,
            activate_profile=True,
        )

    def _on_test_osd(self, *_args: object) -> None:
        self.osd.show(
            i18n.t("osd_profile_title"),
            i18n.t(f"profile_{self.config.profile}"),
            icon=self.config.profile,
            progress=72,
        )
