# Vane — Open-Source Linux Hardware Control Center for ASUS Laptops

A fast, native, privilege-separated Linux hardware control center for ASUS laptops built with **Rust (`vaned` + Tauri v2)**, **React 19 + TypeScript + Tailwind CSS**, and a native **Wayland `layer-shell` OSD (`vane-osd`)**.

Designed for zero-bloat speed, real kernel hardware telemetry, and passwordless daily control across Wayland and X11 desktops.

![Vane Dashboard](docs/screenshots/dashboard.png)

---

## Interface Gallery

| Manual & Fan Curve Studio | Aura & Keyboard Lighting |
| :---: | :---: |
| ![Fan Curve Studio](docs/screenshots/fans.png) | ![Aura & Keyboard](docs/screenshots/aura.png) |

| System Information | Settings & Model Shortcuts |
| :---: | :---: |
| ![System Info](docs/screenshots/system-info.png) | ![Settings & Shortcuts](docs/screenshots/settings.png) |

<details>
<summary><strong>Theme Gallery (5 Built-in Themes + Auto + 3 Background Styles)</strong></summary>

<br>

| Amber Carbon | Deep Teal |
| :---: | :---: |
| ![Amber Carbon](docs/screenshots/theme-amber-carbon.png) | ![Deep Teal](docs/screenshots/theme-deep-teal.png) |

| Midnight Silver | Studio Light |
| :---: | :---: |
| ![Midnight Silver](docs/screenshots/theme-midnight-silver.png) | ![Studio Light](docs/screenshots/theme-studio-light.png) |

*(Plus **Crimson Graphite** shown in the main dashboard screenshot above, and **Auto** system theme matching.)*

</details>

---

## Architecture (`vane` + `vaned` + `vane-osd`)

```text
┌─────────────────────────────┐      /run/vaned.sock (JSON)      ┌──────────────────────────────┐
│   vane (Unprivileged GUI)   │ ◄──── Request / Event Push ────► │   vaned (Root Rust Daemon)   │
│  Tauri v2 + React 19 + TW   │                                  │  sysfs / hwmon / evdev keys  │
└──────────────┬──────────────┘                                  └──────────────────────────────┘
               │
               ▼
┌─────────────────────────────┐
│  vane-osd (Wayland Overlay) │  C11 zwlr_layer_shell_v1 · Focusless & click-through
└─────────────────────────────┘
```

- **`vaned` (systemd root daemon, `Before=display-manager.service`):** Owns all privileged sysfs writes (`asus-armoury`, `asus-nb-wmi`, `asus_custom_fan_curve`, `power_supply/BAT*`, `asus::kbd_backlight`, `cpufreq/boost`), applies queued boot-time GPU modes before the desktop compositor starts, and listens to ASUS hardware hotkeys via `evdev`. Accepts **only** strictly whitelisted, bounds-checked RPC commands — never arbitrary paths or shell commands.
- **`vane` (unprivileged desktop app):** Runs as your normal user with zero `sudo` / `pkexec` popups, zero `udev` permission hacks, and zero `input` group workarounds. Pauses telemetry polling automatically while minimized to the system tray.
- **`vane-osd` (Wayland `layer-shell` overlay):** Lightweight C11 overlay that shows profile and Aura switches without stealing window focus or creating dock entries. Falls back cleanly to native desktop notifications or can be disabled in Settings.

---

## Key Features

- **Operating Modes & AC/Battery Automation:** Silent (`quiet`), Balanced (`balanced`), Turbo (`performance`), and Manual modes, plus optional automatic profile & keyboard brightness switching on AC/battery changes.
- **Dynamic 1 / 2 / 3 Fan Curves (`asus_custom_fan_curve`):** Automatically discovers `pwm1` (CPU), `pwm2` (GPU), and `pwm3` (Mid/System on 3-fan ROG Strix/Scar laptops). Uses real BIOS factory curve points as initial reference, enforces monotonic ordering and mandatory `≥ 85°C → ≥ 50%` thermal safety, supports per-profile saved curves, 3 built-in presets, and one-click BIOS Auto reset.
- **CPU & GPU Power Limits (`asus-armoury`):** `SPL (PL1)`, `sPPT (PL2)`, `fPPT (PL3)`, NVIDIA Dynamic Boost, GPU Temp Target, and one-click Reset Defaults (automatically hidden on models without `asus-armoury` support).
- **Hardware-Accurate GPU Modes (`/sys/class/drm`):**
  - Detects active `Ultimate` vs `Hybrid` routing directly from the connected internal panel (`card*-eDP-*`) vendor (`0x10de` vs `0x1002`/`0x8086`).
  - Supports **Eco**, **Standard (Hybrid)**, **Optimized**, and **Ultimate (MUX)** with instant pending-reboot cancellation and one-click reboot.
  - D3cold-safe: checks PCI `runtime_status` before querying NVIDIA sensors so sleeping dGPUs are never woken on battery.
- **Battery Care & System Info:** Charge threshold (`60%–100%`), live wattage/voltage/health telemetry, and a full System Information tab with one-click Markdown spec copy.
- **Keyboard Lighting & Aura RGB:** Brightness (`0–3`), Aura effects (`Static`, `Breathing`, `Color Cycle`, `Strobe`), speed, color palette + pipette/HEX picker, and power state lighting (`Boot`, `Awake`, `Sleep`, `Shutdown`). Adapts cleanly to single-color white backlight models.
- **Universal ASUS Hotkeys:** `KEY_PROG1..4` / `XF86Launch1` (Armoury Crate / ROG / MyASUS toggle), `Fn + F5` / `Fn + F` (profile cycle), `Fn + F4` (Aura cycle), keyboard backlight keys, mic mute, and touchpad toggle.
- **Bilingual UI:** Instant **English (`EN`)** and **Turkish (`TR`)** switching with automatic system locale detection.

---

## Hardware Compatibility & Transparency

| Scope | Status | Details |
| :--- | :--- | :--- |
| **Directly Tested Hardware** | Verified | **ASUS TUF Gaming A15 (`FA507NU`)** — Ryzen 7 7735HS + RTX 4050 Laptop + Radeon 680M, CachyOS + COSMIC (Wayland), Linux 7.3+ (`asus-armoury`, `asus-nb-wmi`). Verified 26/26 checks via `./scripts/verify-sensors.sh`. |
| **Universal ASUS Support** | Dynamic Discovery | **TUF, ROG (Strix / Scar / Zephyrus / Flow), Zenbook, Vivobook** — fans (1–3 channels), sensors, power limits, MUX/dGPU controls, keyboard RGB, and model shortcut maps are discovered dynamically from Linux `sysfs`/`hwmon`/`drm`; unsupported controls are hidden cleanly. |

### Known Limitations & Roadmap

1. **ROG 4-Zone / Per-Key USB HID RGB & AniMe Matrix:**
   Currently, Vane supports kernel `sysfs` (`kbd_rgb_mode`) single-zone RGB and universal keyboard brightness (`asus::kbd_backlight`). Multi-zone / per-key USB HID RGB and AniMe Matrix require physical ROG hardware for safe testing — pull requests and hardware testers are very welcome!
2. **Wayland + NVIDIA Live Eco / Optimized Boundary:**
   Wayland compositors and sessions (`cosmic-comp`, `Xwayland`, etc.) commonly keep open file descriptors on `/dev/nvidia*` or `/dev/dri/renderD*` throughout a desktop session. Attempting a live PCI hot-remove (`dgpu_disable=1`) while any process holds the dGPU triggers a kernel lockup (`NVRM: Attempting to remove device ... with non-zero usage count!`).
   - To keep your system safe, Vane scans `/proc/[0-9]*/fd/*` before every `dgpu_disable=1` write: if the dGPU is completely idle, it switches live; if any process holds it, Vane queues the target into `/var/lib/vane/boot-gpu-mode` and applies it cleanly at next boot (`Before=display-manager.service`).
   - Accordingly, **Optimized** mode applies Eco on battery / Standard on AC reliably at boot, and switches live during a session only when the dGPU is idle.

---

## Dependencies

### Arch Linux / CachyOS
```bash
sudo pacman -S --needed rust nodejs npm webkit2gtk-4.1 gtk3 libayatana-appindicator wayland wayland-protocols cairo pango gcc make
```

### Fedora
```bash
sudo dnf install rust cargo nodejs npm webkit2gtk4.1-devel gtk3-devel libayatana-appindicator-gtk3-devel wayland-devel wayland-protocols-devel cairo-devel pango-devel gcc make
```

### Ubuntu / Debian
```bash
sudo apt install cargo rustc nodejs npm libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev libwayland-dev wayland-protocols libcairo2-dev libpango1.0-dev gcc make
```

---

## Installation, Verification & Removal

### Install (One Command)
```bash
git clone https://github.com/Hyenra/Vane.git
cd Vane
./install.sh
```
`install.sh` builds `vane`, `vaned`, and `vane-osd` (if not already built), installs them to `/usr/local/bin/`, enables `vaned.service` (`Before=display-manager.service`), installs icons and `.desktop` entries, and configures tray autostart (`~/.config/autostart/vane.desktop`).

### Verify Live Sensor Accuracy
Compare every live `vaned` reading side-by-side against raw Linux `hwmon`, `/proc/cpuinfo`, `upower`, `free`, `df`, `cosmic-randr`, and `asus-armoury`:
```bash
./scripts/verify-sensors.sh
```

### Uninstall
```bash
./uninstall.sh
```
Stops and removes `vaned.service`, binaries, icons, `.desktop` / autostart entries, `/var/lib/vane`, and `/run/vaned*`.

---

## License

MIT — see [LICENSE](LICENSE).
