# Contributing to Vane

Thank you for helping make **Vane** work seamlessly across every ASUS laptop on Linux!

## Adding or Testing Another Laptop Model

Because Vane dynamically discovers Linux kernel `asus-armoury` (`firmware-attributes`), `asus-nb-wmi`, `platform-profile`, `hwmon`, and `leds` nodes, many models (TUF Gaming, ROG Zephyrus, ROG Strix/Scar, ROG Flow, Zenbook, Vivobook, ProArt) work automatically.

If a feature or hotkey behaves differently on your model, please open an issue with the output of:

```bash
cat /sys/class/dmi/id/{product_name,board_name,bios_version}
uname -r
ls -la /sys/class/firmware-attributes/asus-armoury/attributes/ 2>/dev/null
ls -la /sys/devices/platform/asus-nb-wmi/ 2>/dev/null
ls -la /sys/class/leds/asus::kbd_backlight/ 2>/dev/null
```

## Development Setup

```bash
./run-dev.sh
```
