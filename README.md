# Vane — Open-Source Linux Hardware Control Center for ASUS Laptops

A fast, compact, G-Helper–inspired Linux control center built with **Tauri v2 (Rust)** and **React 19 + TypeScript + Tailwind CSS**. Designed for modern Wayland desktops (COSMIC, GNOME, KDE Plasma, Hyprland) with zero fake controls — every toggle is dynamically discovered from Linux `sysfs` / `hwmon` / `asus-armoury`.

> **[Screenshot Placeholder]** — Add a screenshot of the Dashboard and Fan Curves tabs here after local testing.

---

## Features

- **Zero-Bloat Hardware Discovery:** Automatically reads DMI (`product_name`, `board_name`) and hides controls unsupported by your kernel/model.
- **Live Telemetry (`tabular-nums`):** Real-time CPU & GPU temperatures (D3cold-safe — never wakes a sleeping NVIDIA dGPU on battery), CPU/GPU Fan RPM, AC/Battery status, and live Watt readout.
- **Performance Profiles:** Instant `Silent`, `Balanced`, and `Turbo` switching via `platform_profile` / `asus-nb-wmi`, synced with the System Tray.
- **Safe 8-Point Interactive Fan Curves (CPU & GPU):**
  - Real `asus_custom_fan_curve` hwmon control (`pwm1_*` / `pwm2_*`) with accurate `0–255` PWM conversion.
  - Enforces monotonic curves and mandatory thermal protection (`≥ 85°C` cannot drop below `50%`).
  - Per-profile saved curves + one-click **Factory Defaults** reset.
- **Battery Charge Limit:** Slider + quick `60%` / `80%` / `100%` thresholds via `charge_control_end_threshold`.
- **GPU & Display:** `Eco` / `Hybrid` / `Ultimate` MUX routing (`asus-armoury` / `asus-nb-wmi`) + Panel Overdrive toggle.
- **Keyboard Lighting & Aura RGB:** Brightness levels (`0–3`), Aura effects (`Static`, `Breathing`, `Cycle`, `Strobe`), speed, and custom color picker.
- **4 Themes + Auto & 3 Background Styles:** `Obsidian`, `COSMIC Teal`, `TUF Graphite`, `Daylight`, plus `Solid`, `Ambient Mesh`, and `Translucent`.
- **Bilingual (TR / EN):** Auto-detects OS locale on first launch with instant switching in Settings.
- **Single-Instance & Wayland CLI Shortcuts:**
  - `vane --toggle` — Show/hide window (bind to Armoury Crate / M4 key in COSMIC).
  - `vane --cycle-profile` — Cycle Silent → Balanced → Turbo.
- **Wayland + Hybrid NVIDIA Protection:** Automatically sets `WEBKIT_DISABLE_DMABUF_RENDERER=1` when unset to prevent WebKitGTK blank-screen issues.

---

## Installation (CachyOS / Arch Linux)

### 1. Install Build Dependencies
```bash
sudo pacman -S --needed rust nodejs npm webkit2gtk-4.1 gtk3 libayatana-appindicator
```

### 2. Install Passwordless `udev` Rules (Recommended)
```bash
./scripts/install-udev.sh
```
*(You can also install them with one click inside the app under **Settings & Shortcuts**; without udev rules, Vane automatically falls back to `pkexec`.)*

### 3. Run in Development or Build Release
```bash
npm install

# Run in dev mode
npm run tauri dev

# Build optimized release binary
npm run tauri build
```

---

## Architecture

```text
src-tauri/src/
├── main.rs                 # Wayland + NVIDIA DMABUF guard & entry point
├── lib.rs                  # Tauri v2 commands, System Tray & Single-Instance CLI
├── config.rs               # Persistent ~/.config/asus-tuf-control/config.json
└── hardware/
    ├── dmi.rs              # Automatic laptop model & series detection
    ├── sensors.rs          # Dynamic hwmon + D3cold-safe GPU + Watt telemetry
    ├── profiles.rs         # platform_profile & throttle_thermal_policy
    ├── fan_curve.rs        # 8-point asus_custom_fan_curve + thermal safety guards
    ├── battery.rs          # charge_control_end_threshold (60–100%)
    ├── keyboard.rs         # asus::kbd_backlight brightness & Aura RGB
    ├── gpu.rs              # gpu_mux_mode, dgpu_disable & panel_overdrive
    └── shortcuts.rs        # Model-specific key maps & COSMIC CLI commands
```

---

## License

MIT — see [LICENSE](LICENSE).
