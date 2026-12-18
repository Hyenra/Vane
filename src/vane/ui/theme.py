"""Apple StandBy & Control Center inspired multi-theme GTK4 stylesheet engine.

Pure matte black (#000000) StandBy default with borderless tonal squircles (#141416),
zero neon glow shadows, zero AI-slop nested borders, and 5 live themes.
"""

from __future__ import annotations

from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gtk


@dataclass(frozen=True)
class ThemeSpec:
    id: str
    is_light: bool
    bg: str
    sidebar_bg: str
    tile_bg: str
    well_bg: str
    well_hover: str
    pill_active_bg: str
    pill_active_fg: str
    text: str
    text_muted: str
    accent: str
    accent_rgb: tuple[float, float, float]
    accent_soft: str
    danger: str
    danger_rgb: tuple[float, float, float]
    success: str
    success_rgb: tuple[float, float, float]
    hairline: str


THEME_SPECS: dict[str, ThemeSpec] = {
    "graphite": ThemeSpec(
        id="graphite",
        is_light=False,
        bg="#000000",
        sidebar_bg="#0a0a0c",
        tile_bg="#141416",
        well_bg="#1f1f23",
        well_hover="#2a2a30",
        pill_active_bg="#f5f5f7",
        pill_active_fg="#000000",
        text="#f5f5f7",
        text_muted="#8e8e93",
        accent="#ff9f0a",
        accent_rgb=(1.0, 0.62, 0.04),
        accent_soft="rgba(255, 159, 10, 0.16)",
        danger="#ff453a",
        danger_rgb=(1.0, 0.27, 0.23),
        success="#30d158",
        success_rgb=(0.19, 0.82, 0.35),
        hairline="rgba(255, 255, 255, 0.06)",
    ),
    "midnight": ThemeSpec(
        id="midnight",
        is_light=False,
        bg="#000000",
        sidebar_bg="#090b10",
        tile_bg="#11131a",
        well_bg="#1c202b",
        well_hover="#252b38",
        pill_active_bg="#0a84ff",
        pill_active_fg="#ffffff",
        text="#f5f7fa",
        text_muted="#868d9e",
        accent="#0a84ff",
        accent_rgb=(0.04, 0.52, 1.0),
        accent_soft="rgba(10, 132, 255, 0.18)",
        danger="#ff453a",
        danger_rgb=(1.0, 0.27, 0.23),
        success="#30d158",
        success_rgb=(0.19, 0.82, 0.35),
        hairline="rgba(255, 255, 255, 0.06)",
    ),
    "nord": ThemeSpec(
        id="nord",
        is_light=False,
        bg="#1e222a",
        sidebar_bg="#232832",
        tile_bg="#2b313d",
        well_bg="#363e4d",
        well_hover="#414b5c",
        pill_active_bg="#88c0d0",
        pill_active_fg="#1e222a",
        text="#eceff4",
        text_muted="#9aa5b8",
        accent="#88c0d0",
        accent_rgb=(0.53, 0.75, 0.82),
        accent_soft="rgba(136, 192, 208, 0.18)",
        danger="#bf616a",
        danger_rgb=(0.75, 0.38, 0.42),
        success="#a3be8c",
        success_rgb=(0.64, 0.75, 0.55),
        hairline="rgba(255, 255, 255, 0.06)",
    ),
    "amber": ThemeSpec(
        id="amber",
        is_light=False,
        bg="#080706",
        sidebar_bg="#100e0c",
        tile_bg="#171412",
        well_bg="#241f1c",
        well_hover="#302925",
        pill_active_bg="#ff6b2b",
        pill_active_fg="#080706",
        text="#f6f1eb",
        text_muted="#9c9186",
        accent="#ff6b2b",
        accent_rgb=(1.0, 0.42, 0.17),
        accent_soft="rgba(255, 107, 43, 0.18)",
        danger="#ff453a",
        danger_rgb=(1.0, 0.27, 0.23),
        success="#32d74b",
        success_rgb=(0.20, 0.84, 0.29),
        hairline="rgba(255, 255, 255, 0.06)",
    ),
    "light": ThemeSpec(
        id="light",
        is_light=True,
        bg="#f2f2f7",
        sidebar_bg="#e8e8ed",
        tile_bg="#ffffff",
        well_bg="#ececf0",
        well_hover="#e0e0e6",
        pill_active_bg="#1c1c1e",
        pill_active_fg="#ffffff",
        text="#1c1c1e",
        text_muted="#6e6e73",
        accent="#007aff",
        accent_rgb=(0.0, 0.48, 1.0),
        accent_soft="rgba(0, 122, 255, 0.12)",
        danger="#ff3b30",
        danger_rgb=(1.0, 0.23, 0.19),
        success="#34c759",
        success_rgb=(0.20, 0.78, 0.35),
        hairline="rgba(0, 0, 0, 0.07)",
    ),
}

_active_provider: Gtk.CssProvider | None = None
_active_theme: ThemeSpec = THEME_SPECS["graphite"]


def get_active_theme() -> ThemeSpec:
    return _active_theme


def _render_css(t: ThemeSpec) -> str:
    return f"""
window.asus-main-window {{
    background-color: {t.bg};
    color: {t.text};
}}

/* Minimal Collapsible Rail */
.vane-sidebar {{
    background-color: {t.sidebar_bg};
    padding: 14px 8px;
}}

.brand-wordmark {{
    font-size: 16px;
    font-weight: 800;
    color: {t.text};
}}

button.sidebar-toggle-btn {{
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 7px;
    min-width: 34px;
    min-height: 34px;
    box-shadow: none;
    color: {t.text_muted};
}}

button.sidebar-toggle-btn:hover {{
    background-color: {t.well_bg};
    color: {t.text};
}}

button.sidebar-nav-btn {{
    background: transparent;
    border: none;
    border-radius: 12px;
    padding: 9px 10px;
    font-size: 13.5px;
    font-weight: 600;
    color: {t.text_muted};
    box-shadow: none;
}}

button.sidebar-nav-btn:hover {{
    background-color: {t.well_bg};
    color: {t.text};
}}

button.sidebar-nav-btn.active {{
    background-color: {t.well_bg};
    color: {t.text};
}}

.sidebar-device-card {{
    background-color: {t.tile_bg};
    border-radius: 14px;
    padding: 10px 12px;
}}

.device-name-lbl {{
    font-size: 12px;
    font-weight: 700;
    color: {t.text};
}}

.device-meta-lbl {{
    font-size: 10.5px;
    color: {t.text_muted};
}}

/* Seamless Top Window Header */
.vane-content-header {{
    background-color: {t.bg};
    border: none;
    padding: 6px 18px 0 18px;
}}

.page-header-title {{
    font-size: 16px;
    font-weight: 700;
    color: {t.text};
}}

/* Apple StandBy Borderless Tonal Squircles */
.standby-tile {{
    background-color: {t.tile_bg};
    border-radius: 24px;
    padding: 18px 20px;
}}

.surface-card {{
    background-color: {t.tile_bg};
    border-radius: 22px;
    padding: 18px 20px;
}}

.tile-heading {{
    font-size: 14px;
    font-weight: 700;
    color: {t.text};
}}

.tile-sub {{
    font-size: 12px;
    color: {t.text_muted};
}}

.card-title {{
    font-size: 13.5px;
    font-weight: 600;
    color: {t.text};
}}

.card-desc {{
    font-size: 12px;
    color: {t.text_muted};
}}

/* Apple Segmented Control Well */
.seg-well {{
    background-color: {t.well_bg};
    border-radius: 14px;
    padding: 4px;
}}

button.seg-item {{
    background: transparent;
    border: none;
    border-radius: 11px;
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 600;
    color: {t.text_muted};
    box-shadow: none;
}}

button.seg-item:hover {{
    color: {t.text};
}}

button.seg-item.active {{
    background-color: {t.pill_active_bg};
    color: {t.pill_active_fg};
    font-weight: 700;
}}

/* Compact Pills & Actions */
button.seg-pill {{
    background-color: {t.well_bg};
    border: none;
    border-radius: 12px;
    padding: 8px 13px;
    font-size: 12.5px;
    font-weight: 600;
    color: {t.text_muted};
    box-shadow: none;
}}

button.seg-pill:hover {{
    background-color: {t.well_hover};
    color: {t.text};
}}

button.seg-pill.active {{
    background-color: {t.pill_active_bg};
    color: {t.pill_active_fg};
    font-weight: 700;
}}

button.primary-action {{
    background-color: {t.pill_active_bg};
    border: none;
    border-radius: 12px;
    padding: 8px 16px;
    font-size: 12.5px;
    font-weight: 700;
    color: {t.pill_active_fg};
    box-shadow: none;
}}

button.subtle-action {{
    background-color: {t.well_bg};
    border: none;
    border-radius: 12px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
    color: {t.text};
    box-shadow: none;
}}

button.subtle-action:hover {{
    background-color: {t.well_hover};
}}

button.full-fan-btn {{
    background-color: {t.well_bg};
    border: none;
    border-radius: 12px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 700;
    color: {t.text_muted};
    box-shadow: none;
}}

button.full-fan-btn:hover {{
    background-color: {t.well_hover};
    color: {t.text};
}}

button.full-fan-btn.active {{
    background-color: {t.danger};
    color: #ffffff;
}}

.status-pill-ok {{
    color: {t.success};
    font-size: 11px;
    font-weight: 600;
}}

.status-pill-warn {{
    color: {t.danger};
    font-size: 11px;
    font-weight: 600;
}}

.telem-chip {{
    background-color: {t.well_bg};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
    color: {t.text_muted};
}}

.hotkey-chip {{
    background-color: {t.well_bg};
    border-radius: 8px;
    padding: 3px 9px;
    font-family: monospace;
    font-size: 11px;
    font-weight: 700;
    color: {t.text_muted};
}}

.info-banner {{
    background-color: {t.accent_soft};
    border-radius: 14px;
    padding: 10px 14px;
    color: {t.text};
    font-size: 12px;
    font-weight: 600;
}}

.authority-box-factory {{
    background-color: {t.well_bg};
    border-radius: 14px;
    padding: 11px 14px;
}}

.authority-box-custom {{
    background-color: {t.accent_soft};
    border-radius: 14px;
    padding: 11px 14px;
}}

.authority-box-full {{
    background-color: rgba(255, 69, 58, 0.16);
    border-radius: 14px;
    padding: 11px 14px;
}}

flowboxchild {{
    padding: 0;
    margin: 0;
    background: transparent;
}}

button.swatch-btn {{
    border-radius: 999px;
    min-width: 30px;
    min-height: 30px;
    padding: 0;
    border: 2px solid transparent;
    box-shadow: none;
}}

button.swatch-btn.active {{
    border-color: {t.text};
}}

button.danger-action {{
    background-color: rgba(255, 69, 58, 0.14);
    border: none;
    border-radius: 12px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 600;
    color: {t.danger};
    box-shadow: none;
}}

entry.hex-entry {{
    background-color: {t.well_bg};
    border: none;
    border-radius: 10px;
    padding: 5px 10px;
    font-family: monospace;
    font-size: 12.5px;
    font-weight: 700;
    color: {t.text};
    min-height: 32px;
}}

scale trough {{
    background-color: {t.well_bg};
    border-radius: 999px;
    min-height: 6px;
}}

scale highlight {{
    background-color: {t.accent};
    border-radius: 999px;
}}

scale slider {{
    background-color: {t.text};
    border: none;
    border-radius: 999px;
    min-width: 16px;
    min-height: 16px;
    margin: -5px 0;
}}

.settings-row {{
    padding: 10px 0;
    border-bottom: 1px solid {t.hairline};
}}
"""


def apply_app_theme(theme_id: str = "graphite") -> ThemeSpec:
    """Apply the selected theme live across GTK4 CSS and Libadwaita color scheme."""
    global _active_provider, _active_theme
    spec = THEME_SPECS.get(theme_id, THEME_SPECS["graphite"])
    _active_theme = spec

    style_mgr = Adw.StyleManager.get_default()
    style_mgr.set_color_scheme(
        Adw.ColorScheme.FORCE_LIGHT if spec.is_light else Adw.ColorScheme.FORCE_DARK
    )

    if _active_provider is None:
        _active_provider = Gtk.CssProvider()
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                _active_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    _active_provider.load_from_string(_render_css(spec))
    return spec
