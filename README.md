# Vane

**Sleek, lightweight, native Linux hardware control center and Wayland Layer-Shell OSD for ASUS laptops.**

Vane is an independent, community-built, G-Helper-inspired Linux control suite designed for **TUF Gaming, ROG (Zephyrus / Strix / Flow), Zenbook, Vivobook, and ProArt** laptops. Instead of relying on heavy web runtimes or legacy daemons, Vane talks directly to the mainline Linux kernel's `asus-armoury` (`firmware-attributes`), `asus-nb-wmi`, `platform-profile`, `asus_custom_fan_curve`, and `asus::kbd_backlight` drivers.

> **Status:** Early active development (`v0.1.0`). Initially developed and hardware-tested on **TUF Gaming A15 (FA507NU)** running **CachyOS + COSMIC Wayland** (`Linux 7.3`). Community reports and PRs for additional models and compositors are very welcome!

---

## Why Vane?

- **Clean, Grown-Up Industrial UI**: Minimalist obsidian/graphite GTK4 + Libadwaita + custom Cairo vector widgets (~30 MB RAM, 0% CPU when hidden) — no bloated Electron/CEF processes and no gaudy gamer clutter.
- **Dedicated Top-Left Control Key & Hardware Hotkeys**: Non-exclusive kernel `evdev` listener (`Asus WMI hotkeys`) ensures the physical top-left control button (`KEY_PROG3` / `KEY_PROG1`) opens, focuses, or hides Vane instantaneously on any Wayland compositor (COSMIC, Hyprland, Sway, KDE, GNOME).
- **Native Wayland Layer-Shell OSD (`vane-osd`)**: A 42 KB C11 + `zwlr_layer_shell_v1` + Cairo/Pango HUD pill that appears when switching **Thermal/Fan Profiles (`Fn + F5`)**, **Keyboard Lighting Effects (`Fn + F4`)**, or **GPU Modes** — completely focusless and click-through (`empty wl_region`), without overlapping your desktop's built-in volume/brightness OSD.
- **8-Point Hardware Fan Curve Studio**: Interactive drag-and-drop Cairo curve editors for CPU (`PWM1`) and GPU (`PWM2`) with monotonic EC safety clamping, live temperature crosshair, BIOS factory curve reset (`pwmX_enable = 3`), and calibrated presets (*Zero-RPM Silent*, *Balanced*, *Turbo*, *Max Airflow*).
- **D3cold-Safe GPU Routing**: Switch between **Eco** (`dgpu_disable`), **Hybrid / Optimus**, and **Ultimate (Hardware MUX)**. Unlike naive pollers that run `nvidia-smi` while the dGPU is suspended, Vane checks PCI `D3cold` runtime status first so it never wakes a sleeping GPU on battery.
- **Keyboard RGB & Battery Care**: Live animated keyboard preview, curated architectural color swatches, custom RGB picker, suspend-blink toggle, **60% / 80% / 100% battery charge limit**, and **Panel Overdrive**.
- **Bilingual Out of the Box**: Auto-detects system locale with an instant `TR | EN` toggle in the header bar.

---

## Türkçe Özet

**Vane**, Linux kullanan ASUS dizüstü bilgisayarlar (TUF, ROG, Zenbook, Vivobook, ProArt) için geliştirilmiş; sade, şık ve hafif bir yerel donanım kontrol merkezi ve **Wayland OSD** bildirim katmanıdır.

- **Fiziksel Kontrol Tuşu & Kısayollar**: Sol üstteki kontrol (Armoury Crate / ROG / MyASUS) tuşu pencereyi her koşulda anında açar veya gizler. `Fn + F5` (Performans/Fan modu) ve `Fn + F4` (Klavye aydınlatma efekti) tam ekran oyunlarda bile odak çalmayan şık bir **Wayland Layer-Shell OSD** bildirimi gösterir ve COSMIC'in yerleşik ses/parlaklık OSD'si ile çakışmaz.
- **8 Noktalı Fan Eğrisi Stüdyosu**: Her güç profili (*Sessiz / Dengeli / Turbo*) için özel CPU & GPU fan eğrisi çizme, canlı sıcaklık imleci, BIOS fabrika eğrisine sıfırlama ve hazır kalibrasyonlar.
- **Ekran Kartı (Eco / Hibrit / Ultimate MUX), Klavye Aydınlatması, Pil Şarj Limiti (%60/%80/%100) ve Panel Overdrive** tek bir sade arayüzde toplanmıştır.

---

## Architecture

```text
┌──────────────────────────────────────────────────────────────┐
│  User Wayland Session (COSMIC / wlroots / KDE / GNOME)       │
│  ┌───────────────────────────┐   ┌────────────────────────┐  │
│  │ vane (GTK4 / Libadwaita)  │──▶│ vane-osd (Native C11)  │  │
│  │ Single-instance UI & Agent│   │ zwlr_layer_shell_v1 HUD│  │
│  └─────────────┬─────────────┘   └────────────────────────┘  │
└────────────────┼─────────────────────────────────────────────┘
                 │ Unix Socket (/run/vane/daemon.sock)
┌────────────────▼─────────────────────────────────────────────┐
│  vaned (Systemd Privileged Service)                          │
│  • /dev/input/event* ("Asus WMI hotkeys" evdev listener)     │
│  • /sys/class/firmware-attributes/asus-armoury/              │
│  • /sys/class/platform-profile/ & asus_custom_fan_curve      │
│  • /sys/class/leds/asus::kbd_backlight/ & BAT* threshold     │
└──────────────────────────────────────────────────────────────┘
```

---

## Installation

### Arch Linux / CachyOS Dependencies

```bash
sudo pacman -S --needed python python-gobject python-cairo gtk4 libadwaita gcc wayland pango cairo pkgconf make
```

### Quick Install

```bash
git clone https://github.com/Hyenra/Vane.git
cd Vane
./install.sh
```

`install.sh` compiles `vane-osd`, installs and enables `vaned.service`, sets up the Wayland session autostart entry, and opens **Vane** immediately.

### Development Preview (No Install / Read-Only Telemetry)

```bash
./run-dev.sh
```

### Uninstall

```bash
./uninstall.sh
```

---

## Roadmap

- [ ] Per-wattage CPU package power sliders (`SPL` / `SPPT` / `FPPT`) & NVIDIA Dynamic Boost / thermal target sliders (`asus-armoury`)
- [ ] Automatic AC vs. Battery profile & refresh-rate switching
- [ ] Multi-zone / per-key USB HID keyboard lighting backend for Strix & Scar models
- [ ] System tray / COSMIC panel applet companion
- [ ] AUR (`vane` / `vane-git`) and Fedora Copr packages

---

## Disclaimer

*Vane is an independent open-source project and is not affiliated with, endorsed by, or sponsored by ASUSTeK Computer Inc. "ASUS", "ROG", "TUF", "Armoury Crate", "Aura", "Zenbook", and "Vivobook" are trademarks of ASUSTeK Computer Inc., referenced strictly to describe hardware compatibility.*

## License

[MIT](LICENSE)
