# Vane — Open-Source Linux Hardware Control Center for ASUS Laptops

A fast, native Linux hardware control center for ASUS laptops built with **Tauri v2 (Rust)** and **React 19 + TypeScript + Tailwind CSS**, using clean **privilege separation (`vaned` + `vane`)** for reliable, passwordless control across Wayland and X11 desktops.

---

## Architecture (`vane` + `vaned`)

```text
┌─────────────────────────────┐         /run/vaned.sock         ┌──────────────────────────────┐
│   vane (Unprivileged GUI)   │ ◄──── Strictly-Typed JSON ────► │   vaned (Root Rust Daemon)   │
│  Tauri v2 + React 19 + TW   │        Request / Event Push     │  sysfs / hwmon / evdev keys  │
└─────────────────────────────┘                                 └──────────────────────────────┘
```

- **`vaned` (systemd root service):** Lightweight Rust daemon that owns all privileged writes (`asus-armoury`, `asus-nb-wmi`, `asus_custom_fan_curve`, `power_supply/BAT*`, `asus::kbd_backlight`, `cpufreq/boost`) and listens to ASUS hardware hotkeys (`Asus WMI hotkeys`, `ITE5570`, `N-KEY Device`). Never accepts arbitrary file paths or shell commands — only strictly whitelisted, bounds-checked RPC variants.
- **`vane` (unprivileged desktop app):** Runs as your normal desktop user with zero `sudo`/`pkexec` prompts, zero `udev` hacks, and zero `input` group workarounds. Automatically pauses telemetry polling while minimized to the system tray.

---

## Supported ASUS Hardware Features

Controls are discovered dynamically from Linux `sysfs` / `hwmon` / `drm` — unsupported features on a given model are hidden cleanly.

- **Operating Modes:** Silent (`quiet`), Balanced (`balanced`), Turbo (`performance`), and Manual, plus automatic AC / Battery profile switching.
- **8-Point CPU & GPU Fan Curves (`asus_custom_fan_curve`):** Interactive SVG editor (`30°C–98°C`, `0%–100%`) with per-profile saved curves, 3 built-in presets, monotonic safety lock, mandatory `≥ 85°C → ≥ 50%` protection, and one-click BIOS Auto reset.
- **CPU & GPU Power Limits (`asus-armoury`):** `SPL (PL1)`, `sPPT (PL2)`, `fPPT (PL3)`, NVIDIA Dynamic Boost, GPU Temp Target, and one-click Reset Defaults.
- **True Hardware GPU Mode Detection (`/sys/class/drm`):** Eco, Standard (Hybrid), Optimized (AC/BAT auto), and Ultimate (MUX switch with reboot & instant cancel bar). D3cold-safe — never wakes a sleeping dGPU on battery.
- **Battery Care & Telemetry:** Charge limit (`60%–100%`), live wattage, voltage, and battery health percentage.
- **Keyboard Lighting & Aura RGB:** Brightness (`0–3`), effects (`Static`, `Breathing`, `Color Cycle`, `Strobe`), speed, color picker, and power state lighting (`Boot`, `Awake`, `Sleep`, `Shutdown`).
- **System Configuration:** Panel Overdrive, CPU Turbo Boost, and Boot Sound (when supported).
- **Hardware Hotkeys:** Armoury Crate / ROG key (toggle window), `Fn + F5` / `Fn + F` (cycle profile), `Fn + F4` (cycle Aura), and `Fn + ↑/↓` (sync brightness).
- **Themes & Localization:** 5 themes (*Amber Carbon*, *Crimson Graphite*, *Deep Teal*, *Midnight Silver*, *Studio Light*) + Auto, 3 background styles, and instant Turkish / English switching.

> **Linux / Wayland Note (Eco & Optimized GPU Modes):** Wayland compositors and sessions (`cosmic-comp`, `Xwayland`, etc.) often hold open handles on `/dev/nvidia*` or `/dev/dri/renderD*` throughout a desktop session. To prevent NVIDIA kernel lockups (`NVRM: Attempting to remove device ... with non-zero usage count!`), Vane only performs live `dgpu_disable=1` hot-removal when the dGPU is completely idle; if any process holds the dGPU, Vane safely queues the mode into `/var/lib/vane/boot-gpu-mode` and applies it cleanly at next boot (`Before=display-manager.service`).

---

## Dependencies

### Arch Linux / CachyOS
```bash
sudo pacman -S --needed rust nodejs npm webkit2gtk-4.1 gtk3 libayatana-appindicator
```

### Fedora
```bash
sudo dnf install rust cargo nodejs npm webkit2gtk4.1-devel gtk3-devel libayatana-appindicator-gtk3-devel
```

### Ubuntu / Debian
```bash
sudo apt install cargo rustc nodejs npm libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev
```

---

## Installation & Removal

### Install (One Command)
```bash
git clone https://github.com/Hyenra/Vane.git
cd Vane
./install.sh
```
This builds `vane` and `vaned` (if not already built), installs both to `/usr/local/bin/`, enables `vaned.service`, installs desktop icons and `.desktop` entries, and configures tray autostart (`~/.config/autostart/vane.desktop`).

### Uninstall
```bash
./uninstall.sh
```

---

## License

MIT — see [LICENSE](LICENSE).
