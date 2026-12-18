"""Architectural obsidian & titanium dark GTK4 stylesheet.

Uses strictly valid GTK4 CSS rules (tested warning-free on GTK 4.24).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

APP_CSS = """
window.asus-main-window {
    background-color: #0b0d12;
    color: #eef1f8;
}

.asus-header {
    background-color: #0e1118;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    padding: 6px 14px;
}

.brand-title {
    font-size: 15px;
    font-weight: 700;
    color: #f5f7fc;
}

.model-badge {
    background-color: rgba(255, 255, 255, 0.055);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    color: #9ba4b8;
}

.status-pill-ok {
    background-color: rgba(16, 185, 129, 0.12);
    border: 1px solid rgba(16, 185, 129, 0.34);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    color: #34d399;
}

.status-pill-warn {
    background-color: rgba(245, 158, 11, 0.12);
    border: 1px solid rgba(245, 158, 11, 0.35);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    color: #fbbf24;
}

.nav-rail {
    background-color: #141822;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 11px;
    padding: 3px;
}

button.nav-tab {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12.5px;
    font-weight: 600;
    color: #8f98ad;
    box-shadow: none;
}

button.nav-tab:hover {
    color: #dce2f0;
    background-color: rgba(255, 255, 255, 0.04);
}

button.nav-tab.active {
    background-color: #212736;
    color: #f8fafc;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
}

.lang-box {
    background-color: #141822;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 9px;
    padding: 2px;
}

button.lang-btn {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 4px 9px;
    font-size: 11px;
    font-weight: 700;
    color: #80899e;
    box-shadow: none;
    min-height: 22px;
    min-width: 28px;
}

button.lang-btn.active {
    background-color: #262d3f;
    color: #f4f7fd;
}

.surface-card {
    background-color: #12151e;
    border: 1px solid rgba(255, 255, 255, 0.065);
    border-radius: 16px;
    padding: 16px 18px;
}

.surface-card-compact {
    background-color: #12151e;
    border: 1px solid rgba(255, 255, 255, 0.065);
    border-radius: 15px;
    padding: 13px 15px;
}

.section-eyebrow {
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 1.1px;
    color: #7c869c;
}

.section-sub {
    font-size: 12px;
    color: #727c91;
}

.card-title {
    font-size: 14px;
    font-weight: 700;
    color: #f1f4fb;
}

.card-desc {
    font-size: 11.5px;
    color: #848ea3;
}

/* Tactile mode selector cards */
button.mode-card {
    background-color: #161a25;
    border: 1px solid rgba(255, 255, 255, 0.065);
    border-radius: 14px;
    padding: 14px 16px;
    box-shadow: none;
    transition: background-color 140ms ease, border-color 140ms ease;
}

button.mode-card:hover {
    background-color: #1b202e;
    border-color: rgba(255, 255, 255, 0.13);
}

button.mode-card.active-quiet {
    background-color: rgba(56, 189, 248, 0.11);
    border-color: rgba(56, 189, 248, 0.52);
}

button.mode-card.active-balanced {
    background-color: rgba(16, 185, 129, 0.11);
    border-color: rgba(16, 185, 129, 0.52);
}

button.mode-card.active-performance {
    background-color: rgba(249, 115, 22, 0.12);
    border-color: rgba(249, 115, 22, 0.56);
}

button.mode-card.active-gpu-eco {
    background-color: rgba(16, 185, 129, 0.11);
    border-color: rgba(16, 185, 129, 0.52);
}

button.mode-card.active-gpu-hybrid {
    background-color: rgba(56, 189, 248, 0.11);
    border-color: rgba(56, 189, 248, 0.52);
}

button.mode-card.active-gpu-ultimate {
    background-color: rgba(245, 158, 11, 0.12);
    border-color: rgba(245, 158, 11, 0.56);
}

/* Segmented pills (brightness, battery limit, presets) */
button.seg-pill {
    background-color: #171b26;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 10px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 600;
    color: #9ba5ba;
    box-shadow: none;
}

button.seg-pill:hover {
    background-color: #1e2331;
    color: #e6ebf5;
}

button.seg-pill.active {
    background-color: rgba(235, 240, 255, 0.12);
    border-color: rgba(235, 240, 255, 0.38);
    color: #f8fafc;
}

button.primary-action {
    background-color: #f97316;
    border: 1px solid #fb923c;
    border-radius: 10px;
    padding: 7px 16px;
    font-size: 12.5px;
    font-weight: 700;
    color: #0b0d12;
    box-shadow: none;
}

button.primary-action:hover {
    background-color: #fb923c;
}

button.subtle-action {
    background-color: #1a1f2c;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 600;
    color: #cbd3e3;
    box-shadow: none;
}

button.subtle-action:hover {
    background-color: #23293a;
}

button.full-fan-btn {
    background-color: #1a1f2c;
    border: 1px solid rgba(239, 68, 68, 0.35);
    border-radius: 9px;
    padding: 4px 12px;
    font-size: 11.5px;
    font-weight: 700;
    color: #fca5a5;
    box-shadow: none;
}

button.full-fan-btn:hover {
    background-color: rgba(239, 68, 68, 0.16);
    border-color: rgba(239, 68, 68, 0.6);
}

button.full-fan-btn.active {
    background-color: rgba(239, 68, 68, 0.24);
    border-color: #ef4444;
    color: #ffffff;
}

.info-banner {
    background-color: rgba(245, 158, 11, 0.11);
    border: 1px solid rgba(245, 158, 11, 0.38);
    border-radius: 12px;
    padding: 10px 14px;
    color: #fcd34d;
    font-size: 12px;
    font-weight: 600;
}

.curve-badge {
    background-color: rgba(249, 115, 22, 0.15);
    border: 1px solid rgba(249, 115, 22, 0.38);
    border-radius: 999px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
    color: #fdba74;
}

flowboxchild {
    padding: 0;
    margin: 0;
    background: transparent;
}

button.swatch-btn {
    border-radius: 10px;
    min-width: 34px;
    min-height: 34px;
    padding: 0;
    border: 2px solid rgba(255, 255, 255, 0.16);
    box-shadow: none;
}

button.swatch-btn:hover {
    border-color: rgba(255, 255, 255, 0.55);
}

button.swatch-btn.active {
    border-color: #ffffff;
    box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.25);
}

button.danger-action {
    background-color: rgba(239, 68, 68, 0.11);
    border: 1px solid rgba(239, 68, 68, 0.34);
    border-radius: 10px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    color: #fca5a5;
    box-shadow: none;
}

button.danger-action:hover {
    background-color: rgba(239, 68, 68, 0.22);
    border-color: rgba(239, 68, 68, 0.55);
}

entry.hex-entry {
    background-color: #161a25;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 9px;
    padding: 4px 10px;
    font-family: monospace;
    font-size: 12.5px;
    font-weight: 700;
    color: #f1f5f9;
    min-height: 30px;
}

.authority-box-factory {
    background-color: rgba(56, 189, 248, 0.08);
    border: 1px solid rgba(56, 189, 248, 0.32);
    border-radius: 12px;
    padding: 10px 14px;
}

.authority-box-custom {
    background-color: rgba(249, 115, 22, 0.10);
    border: 1px solid rgba(249, 115, 22, 0.42);
    border-radius: 12px;
    padding: 10px 14px;
}

.authority-box-full {
    background-color: rgba(239, 68, 68, 0.13);
    border: 1px solid rgba(239, 68, 68, 0.50);
    border-radius: 12px;
    padding: 10px 14px;
}

.hotkey-chip {
    background-color: #1a1f2c;
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-radius: 7px;
    padding: 3px 9px;
    font-family: monospace;
    font-size: 11.5px;
    font-weight: 700;
    color: #e2e8f0;
}
"""


def apply_app_theme() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_string(APP_CSS)
    display = Gdk.Display.get_default()
    if display is not None:
        Gtk.StyleContext.add_provider_for_display(
            display,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
