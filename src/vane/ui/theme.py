"""Multi-theme GTK4 stylesheet engine (Graphite, Midnight, Nord, Amber, Light).

Designed for clean, restrained native desktop aesthetics (COSMIC / Linear / macOS)
with zero neon clutter and instant live theme switching.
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
    card_bg: str
    item_bg: str
    item_hover: str
    border: str
    border_strong: str
    text: str
    text_muted: str
    accent: str
    accent_rgb: tuple[float, float, float]
    accent_soft: str
    accent_border: str
    accent_fg: str
    danger: str
    danger_soft: str
    success: str
    success_soft: str
    swatch_hex: str


THEME_SPECS: dict[str, ThemeSpec] = {
    "graphite": ThemeSpec(
        id="graphite",
        is_light=False,
        bg="#111317",
        sidebar_bg="#0d0f13",
        card_bg="#171a20",
        item_bg="#1d2129",
        item_hover="#242934",
        border="#262b35",
        border_strong="#363d4c",
        text="#eef1f6",
        text_muted="#8b93a6",
        accent="#4e8df5",
        accent_rgb=(0.31, 0.55, 0.96),
        accent_soft="rgba(78, 141, 245, 0.14)",
        accent_border="rgba(78, 141, 245, 0.55)",
        accent_fg="#ffffff",
        danger="#e55353",
        danger_soft="rgba(229, 83, 83, 0.14)",
        success="#2eb872",
        success_soft="rgba(46, 184, 114, 0.14)",
        swatch_hex="#4e8df5",
    ),
    "midnight": ThemeSpec(
        id="midnight",
        is_light=False,
        bg="#08090c",
        sidebar_bg="#050608",
        card_bg="#101217",
        item_bg="#161921",
        item_hover="#1d212b",
        border="#20242f",
        border_strong="#303647",
        text="#f2f4f8",
        text_muted="#848c9e",
        accent="#38bdf8",
        accent_rgb=(0.22, 0.74, 0.97),
        accent_soft="rgba(56, 189, 248, 0.13)",
        accent_border="rgba(56, 189, 248, 0.52)",
        accent_fg="#08090c",
        danger="#f05252",
        danger_soft="rgba(240, 82, 82, 0.14)",
        success="#10b981",
        success_soft="rgba(16, 185, 129, 0.14)",
        swatch_hex="#38bdf8",
    ),
    "nord": ThemeSpec(
        id="nord",
        is_light=False,
        bg="#242933",
        sidebar_bg="#1f242d",
        card_bg="#2e3440",
        item_bg="#353c4a",
        item_hover="#3f4758",
        border="#3e4656",
        border_strong="#4f596e",
        text="#eceff4",
        text_muted="#9aa5b8",
        accent="#88c0d0",
        accent_rgb=(0.53, 0.75, 0.82),
        accent_soft="rgba(136, 192, 208, 0.16)",
        accent_border="rgba(136, 192, 208, 0.55)",
        accent_fg="#1f242d",
        danger="#bf616a",
        danger_soft="rgba(191, 97, 106, 0.18)",
        success="#a3be8c",
        success_soft="rgba(163, 190, 140, 0.18)",
        swatch_hex="#88c0d0",
    ),
    "amber": ThemeSpec(
        id="amber",
        is_light=False,
        bg="#121110",
        sidebar_bg="#0d0c0b",
        card_bg="#191715",
        item_bg="#211e1b",
        item_hover="#292521",
        border="#2d2925",
        border_strong="#403a34",
        text="#f3efe9",
        text_muted="#9a9186",
        accent="#e58a3c",
        accent_rgb=(0.90, 0.54, 0.24),
        accent_soft="rgba(229, 138, 60, 0.15)",
        accent_border="rgba(229, 138, 60, 0.55)",
        accent_fg="#121110",
        danger="#e05656",
        danger_soft="rgba(224, 86, 86, 0.15)",
        success="#49b675",
        success_soft="rgba(73, 182, 117, 0.15)",
        swatch_hex="#e58a3c",
    ),
    "light": ThemeSpec(
        id="light",
        is_light=True,
        bg="#f3f4f6",
        sidebar_bg="#eaecf0",
        card_bg="#ffffff",
        item_bg="#f5f6f8",
        item_hover="#ebedf2",
        border="#dcdfe6",
        border_strong="#c5cad4",
        text="#151821",
        text_muted="#5c6475",
        accent="#2563eb",
        accent_rgb=(0.15, 0.39, 0.92),
        accent_soft="rgba(37, 99, 235, 0.10)",
        accent_border="rgba(37, 99, 235, 0.48)",
        accent_fg="#ffffff",
        danger="#dc2626",
        danger_soft="rgba(220, 38, 38, 0.10)",
        success="#16a34a",
        success_soft="rgba(22, 163, 74, 0.12)",
        swatch_hex="#2563eb",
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

.vane-sidebar {{
    background-color: {t.sidebar_bg};
    border-right: 1px solid {t.border};
    padding: 12px 8px;
}}

.brand-wordmark {{
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.4px;
    color: {t.text};
}}

button.sidebar-toggle-btn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px;
    min-width: 30px;
    min-height: 30px;
    box-shadow: none;
    color: {t.text_muted};
}}

button.sidebar-toggle-btn:hover {{
    background-color: {t.item_hover};
    color: {t.text};
}}

button.sidebar-nav-btn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 8px 10px;
    font-size: 13px;
    font-weight: 500;
    color: {t.text_muted};
    box-shadow: none;
}}

button.sidebar-nav-btn:hover {{
    background-color: {t.item_hover};
    color: {t.text};
}}

button.sidebar-nav-btn.active {{
    background-color: {t.accent_soft};
    border-color: {t.accent_border};
    color: {t.text};
    font-weight: 600;
}}

.sidebar-device-card {{
    background-color: {t.card_bg};
    border: 1px solid {t.border};
    border-radius: 10px;
    padding: 9px 10px;
}}

.device-name-lbl {{
    font-size: 12px;
    font-weight: 600;
    color: {t.text};
}}

.device-meta-lbl {{
    font-size: 10.5px;
    color: {t.text_muted};
}}

.vane-content-header {{
    background-color: {t.bg};
    border-bottom: 1px solid {t.border};
    padding: 4px 16px;
}}

.page-header-title {{
    font-size: 14.5px;
    font-weight: 700;
    color: {t.text};
}}

.model-badge {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 7px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 500;
    color: {t.text_muted};
}}

.telem-chip {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10.5px;
    font-weight: 600;
    color: {t.text_muted};
}}

.telem-title {{
    font-size: 12px;
    font-weight: 600;
    color: {t.text_muted};
}}

.telem-value {{
    font-size: 21px;
    font-weight: 700;
    color: {t.text};
}}

.status-pill-ok {{
    background-color: {t.success_soft};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10.5px;
    font-weight: 600;
    color: {t.success};
}}

.status-pill-warn {{
    background-color: {t.danger_soft};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10.5px;
    font-weight: 600;
    color: {t.danger};
}}

.telemetry-card {{
    background-color: {t.card_bg};
    border: 1px solid {t.border};
    border-radius: 12px;
    padding: 13px 15px 10px 15px;
}}

.surface-card {{
    background-color: {t.card_bg};
    border: 1px solid {t.border};
    border-radius: 12px;
    padding: 15px 18px;
}}

.section-eyebrow {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
    color: {t.text_muted};
}}

.section-sub {{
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

button.mode-card {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 10px;
    padding: 13px 15px;
    box-shadow: none;
}}

button.mode-card:hover {{
    background-color: {t.item_hover};
    border-color: {t.border_strong};
}}

button.mode-card.active {{
    background-color: {t.accent_soft};
    border-color: {t.accent_border};
}}

button.seg-pill {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 500;
    color: {t.text_muted};
    box-shadow: none;
}}

button.seg-pill:hover {{
    background-color: {t.item_hover};
    color: {t.text};
}}

button.seg-pill.active {{
    background-color: {t.accent_soft};
    border-color: {t.accent_border};
    color: {t.text};
    font-weight: 600;
}}

button.primary-action {{
    background-color: {t.accent};
    border: 1px solid {t.accent};
    border-radius: 8px;
    padding: 7px 15px;
    font-size: 12px;
    font-weight: 600;
    color: {t.accent_fg};
    box-shadow: none;
}}

button.primary-action:hover {{
    opacity: 0.92;
}}

button.subtle-action {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 8px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 500;
    color: {t.text};
    box-shadow: none;
}}

button.subtle-action:hover {{
    background-color: {t.item_hover};
    border-color: {t.border_strong};
}}

button.full-fan-btn {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 8px;
    padding: 5px 12px;
    font-size: 11.5px;
    font-weight: 600;
    color: {t.text};
    box-shadow: none;
}}

button.full-fan-btn:hover {{
    border-color: {t.danger};
    color: {t.danger};
}}

button.full-fan-btn.active {{
    background-color: {t.danger};
    border-color: {t.danger};
    color: #ffffff;
}}

.info-banner {{
    background-color: {t.accent_soft};
    border: 1px solid {t.accent_border};
    border-radius: 9px;
    padding: 9px 13px;
    color: {t.text};
    font-size: 12px;
    font-weight: 500;
}}

.curve-badge {{
    background-color: {t.accent_soft};
    border: 1px solid {t.accent_border};
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 600;
    color: {t.accent};
}}

flowboxchild {{
    padding: 0;
    margin: 0;
    background: transparent;
}}

button.swatch-btn {{
    border-radius: 8px;
    min-width: 32px;
    min-height: 32px;
    padding: 0;
    border: 2px solid {t.border_strong};
    box-shadow: none;
}}

button.swatch-btn:hover {{
    border-color: {t.text};
}}

button.swatch-btn.active {{
    border-color: {t.accent};
}}

button.danger-action {{
    background-color: {t.danger_soft};
    border: 1px solid {t.danger};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    color: {t.danger};
    box-shadow: none;
}}

entry.hex-entry {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 8px;
    padding: 4px 10px;
    font-family: monospace;
    font-size: 12.5px;
    font-weight: 600;
    color: {t.text};
    min-height: 30px;
}}

scale trough {{
    background-color: {t.item_hover};
    border-radius: 999px;
    min-height: 5px;
}}

scale highlight {{
    background-color: {t.accent};
    border-radius: 999px;
}}

scale slider {{
    background-color: {t.card_bg};
    border: 2px solid {t.accent};
    border-radius: 999px;
    min-width: 14px;
    min-height: 14px;
    margin: -5px 0;
}}

.authority-box-factory {{
    background-color: {t.item_bg};
    border: 1px solid {t.border};
    border-radius: 10px;
    padding: 10px 14px;
}}

.authority-box-custom {{
    background-color: {t.accent_soft};
    border: 1px solid {t.accent_border};
    border-radius: 10px;
    padding: 10px 14px;
}}

.authority-box-full {{
    background-color: {t.danger_soft};
    border: 1px solid {t.danger};
    border-radius: 10px;
    padding: 10px 14px;
}}

.hotkey-chip {{
    background-color: {t.item_bg};
    border: 1px solid {t.border_strong};
    border-radius: 6px;
    padding: 3px 8px;
    font-family: monospace;
    font-size: 11px;
    font-weight: 600;
    color: {t.text};
}}

.settings-row {{
    padding: 8px 0;
    border-bottom: 1px solid {t.border};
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
