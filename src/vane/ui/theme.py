"""Flagship dark hardware studio GTK4 stylesheet (NZXT CAM / ProArt inspired).

Uses strictly valid GTK 4.24 CSS rules (linear-gradient surfaces, specular top
highlights, custom styled RGB scales, sidebar navigation rail, and glowing cards).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

APP_CSS = """
window.asus-main-window {
    background-color: #090b10;
    color: #eef2f9;
}

/* Left Fixed Navigation Sidebar */
.vane-sidebar {
    background-image: linear-gradient(180deg, #0d1018 0%, #090b11 100%);
    border-right: 1px solid rgba(255, 255, 255, 0.065);
    padding: 16px 12px 14px 12px;
}

.brand-wordmark {
    font-size: 17px;
    font-weight: 800;
    letter-spacing: 1.4px;
    color: #f8fafc;
}

.brand-sub {
    font-size: 9.5px;
    font-weight: 700;
    letter-spacing: 1.3px;
    color: #6c778f;
}

button.sidebar-nav-btn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 600;
    color: #8c96ac;
    box-shadow: none;
    transition: background-color 130ms ease, border-color 130ms ease;
}

button.sidebar-nav-btn:hover {
    background-color: rgba(255, 255, 255, 0.04);
    color: #e2e8f4;
}

button.sidebar-nav-btn.active {
    background-image: linear-gradient(90deg, rgba(249, 115, 22, 0.16) 0%, rgba(249, 115, 22, 0.04) 100%);
    border-color: rgba(249, 115, 22, 0.36);
    color: #ffffff;
}

.sidebar-device-card {
    background-image: linear-gradient(180deg, #131722 0%, #0f121b 100%);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 14px;
    padding: 11px 12px;
}

.device-name-lbl {
    font-size: 12px;
    font-weight: 700;
    color: #eef2fa;
}

.device-meta-lbl {
    font-size: 10.5px;
    color: #7d879d;
}

/* Right Content Top Header */
.vane-content-header {
    background-color: #090b10;
    border-bottom: 1px solid rgba(255, 255, 255, 0.055);
    padding: 4px 16px;
}

.page-header-title {
    font-size: 15px;
    font-weight: 800;
    color: #f4f7fd;
}

/* Status Badges */
.model-badge {
    background-color: rgba(255, 255, 255, 0.055);
    border: 1px solid rgba(255, 255, 255, 0.085);
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    color: #9ba5ba;
}

.telem-chip {
    background-color: rgba(255, 255, 255, 0.055);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 10.5px;
    font-weight: 700;
    color: #a6b0c5;
}

.telem-title {
    font-size: 12px;
    font-weight: 700;
    color: #9aa4ba;
}

.status-pill-ok {
    background-color: rgba(16, 185, 129, 0.12);
    border: 1px solid rgba(16, 185, 129, 0.34);
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 700;
    color: #34d399;
}

.status-pill-warn {
    background-color: rgba(245, 158, 11, 0.12);
    border: 1px solid rgba(245, 158, 11, 0.35);
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 700;
    color: #fbbf24;
}

/* Language Toggle */
.lang-box {
    background-color: #141824;
    border: 1px solid rgba(255, 255, 255, 0.075);
    border-radius: 9px;
    padding: 2px;
}

button.lang-btn {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 3px 8px;
    font-size: 10.5px;
    font-weight: 800;
    color: #7e889e;
    box-shadow: none;
    min-height: 20px;
    min-width: 26px;
}

button.lang-btn.active {
    background-color: #262e42;
    color: #f8fafc;
}

/* Layered Hardware Cards with Specular Top Highlight */
.telemetry-card {
    background-image: linear-gradient(180deg, #151925 0%, #10131c 100%);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-top-color: rgba(255, 255, 255, 0.12);
    border-radius: 16px;
    padding: 13px 15px 11px 15px;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.28);
}

.surface-card {
    background-image: linear-gradient(180deg, #141823 0%, #0f121b 100%);
    border: 1px solid rgba(255, 255, 255, 0.068);
    border-top-color: rgba(255, 255, 255, 0.11);
    border-radius: 17px;
    padding: 15px 18px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.26);
}

.section-eyebrow {
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 1.15px;
    color: #8893aa;
}

.section-sub {
    font-size: 11.5px;
    color: #6d778d;
}

.card-title {
    font-size: 14px;
    font-weight: 700;
    color: #f3f6fc;
}

.card-desc {
    font-size: 11.5px;
    color: #828ca2;
}

/* Tactile Mode & GPU Selector Cards */
button.mode-card {
    background-image: linear-gradient(180deg, #181d2b 0%, #131722 100%);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-top-color: rgba(255, 255, 255, 0.11);
    border-radius: 15px;
    padding: 13px 15px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.22);
    transition: background-color 140ms ease, border-color 140ms ease;
}

button.mode-card:hover {
    background-image: linear-gradient(180deg, #1e2436 0%, #171c29 100%);
    border-color: rgba(255, 255, 255, 0.16);
}

button.mode-card.active-quiet {
    background-image: linear-gradient(180deg, rgba(56, 189, 248, 0.17) 0%, rgba(56, 189, 248, 0.05) 100%);
    border-color: rgba(56, 189, 248, 0.62);
    box-shadow: 0 0 16px rgba(56, 189, 248, 0.12);
}

button.mode-card.active-balanced {
    background-image: linear-gradient(180deg, rgba(16, 185, 129, 0.17) 0%, rgba(16, 185, 129, 0.05) 100%);
    border-color: rgba(16, 185, 129, 0.62);
    box-shadow: 0 0 16px rgba(16, 185, 129, 0.12);
}

button.mode-card.active-performance {
    background-image: linear-gradient(180deg, rgba(249, 115, 22, 0.19) 0%, rgba(249, 115, 22, 0.05) 100%);
    border-color: rgba(249, 115, 22, 0.68);
    box-shadow: 0 0 16px rgba(249, 115, 22, 0.14);
}

button.mode-card.active-gpu-eco {
    background-image: linear-gradient(180deg, rgba(16, 185, 129, 0.17) 0%, rgba(16, 185, 129, 0.05) 100%);
    border-color: rgba(16, 185, 129, 0.62);
}

button.mode-card.active-gpu-hybrid {
    background-image: linear-gradient(180deg, rgba(56, 189, 248, 0.17) 0%, rgba(56, 189, 248, 0.05) 100%);
    border-color: rgba(56, 189, 248, 0.62);
}

button.mode-card.active-gpu-ultimate {
    background-image: linear-gradient(180deg, rgba(245, 158, 11, 0.19) 0%, rgba(245, 158, 11, 0.05) 100%);
    border-color: rgba(245, 158, 11, 0.66);
}

/* Segmented Pills & Action Buttons */
button.seg-pill {
    background-color: #171c28;
    border: 1px solid rgba(255, 255, 255, 0.075);
    border-radius: 10px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
    color: #9aa4ba;
    box-shadow: none;
}

button.seg-pill:hover {
    background-color: #1f2535;
    color: #eef2fa;
}

button.seg-pill.active {
    background-image: linear-gradient(180deg, rgba(249, 115, 22, 0.22) 0%, rgba(249, 115, 22, 0.10) 100%);
    border-color: rgba(251, 146, 60, 0.55);
    color: #ffffff;
}

button.primary-action {
    background-image: linear-gradient(180deg, #fb923c 0%, #ea580c 100%);
    border: 1px solid #fdba74;
    border-radius: 10px;
    padding: 7px 16px;
    font-size: 12px;
    font-weight: 800;
    color: #090b10;
    box-shadow: 0 2px 8px rgba(234, 88, 12, 0.28);
}

button.primary-action:hover {
    background-image: linear-gradient(180deg, #fdba74 0%, #f97316 100%);
}

button.subtle-action {
    background-color: #191e2c;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 600;
    color: #d2dae9;
    box-shadow: none;
}

button.subtle-action:hover {
    background-color: #232a3d;
}

button.full-fan-btn {
    background-color: rgba(239, 68, 68, 0.10);
    border: 1px solid rgba(239, 68, 68, 0.38);
    border-radius: 10px;
    padding: 5px 13px;
    font-size: 11.5px;
    font-weight: 700;
    color: #fca5a5;
    box-shadow: none;
}

button.full-fan-btn:hover {
    background-color: rgba(239, 68, 68, 0.20);
    border-color: rgba(239, 68, 68, 0.65);
}

button.full-fan-btn.active {
    background-image: linear-gradient(180deg, #ef4444 0%, #dc2626 100%);
    border-color: #fca5a5;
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
    background-color: rgba(249, 115, 22, 0.16);
    border: 1px solid rgba(249, 115, 22, 0.42);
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
    box-shadow: 0 2px 5px rgba(0, 0, 0, 0.3);
}

button.swatch-btn:hover {
    border-color: rgba(255, 255, 255, 0.6);
}

button.swatch-btn.active {
    border-color: #ffffff;
    box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.28);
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
    background-color: #161b27;
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 9px;
    padding: 4px 10px;
    font-family: monospace;
    font-size: 12.5px;
    font-weight: 700;
    color: #f1f5f9;
    min-height: 30px;
}

/* Custom Sleek RGB Scales */
scale trough {
    background-color: #1a2030;
    border-radius: 999px;
    min-height: 6px;
}

scale highlight {
    background-image: linear-gradient(90deg, #f97316 0%, #fb923c 100%);
    border-radius: 999px;
}

scale slider {
    background-color: #f8fafc;
    border: 2px solid #f97316;
    border-radius: 999px;
    min-width: 15px;
    min-height: 15px;
    margin: -5px 0;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.45);
}

.authority-box-factory {
    background-color: rgba(56, 189, 248, 0.08);
    border: 1px solid rgba(56, 189, 248, 0.34);
    border-radius: 12px;
    padding: 10px 14px;
}

.authority-box-custom {
    background-color: rgba(249, 115, 22, 0.10);
    border: 1px solid rgba(249, 115, 22, 0.44);
    border-radius: 12px;
    padding: 10px 14px;
}

.authority-box-full {
    background-color: rgba(239, 68, 68, 0.13);
    border: 1px solid rgba(239, 68, 68, 0.52);
    border-radius: 12px;
    padding: 10px 14px;
}

.hotkey-chip {
    background-color: #191f2e;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-bottom-width: 2px;
    border-radius: 7px;
    padding: 3px 9px;
    font-family: monospace;
    font-size: 11px;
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
