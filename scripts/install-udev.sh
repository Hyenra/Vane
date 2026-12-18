#!/usr/bin/env bash
set -euo pipefail

RULE_FILE="/etc/udev/rules.d/90-vane-asus.rules"

if [[ "${EUID}" -ne 0 ]]; then
  exec sudo "$0" "$@"
fi

# Stop legacy Python vaned daemon if present so it does not fight over sysfs controls
if systemctl is-active --quiet vaned.service 2>/dev/null; then
  systemctl disable --now vaned.service 2>/dev/null || true
fi

cat > "${RULE_FILE}" << 'EOF'
# Vane — ASUS Linux Control Center udev permissions (wheel group + uaccess)
ACTION=="add|change", SUBSYSTEM=="platform", KERNEL=="asus-nb-wmi", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy /sys/devices/platform/asus-nb-wmi/gpu_mux_mode /sys/devices/platform/asus-nb-wmi/dgpu_disable /sys/devices/platform/asus-nb-wmi/panel_od /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile /sys/firmware/acpi/platform_profile 2>/dev/null || true; chmod 664 /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy /sys/devices/platform/asus-nb-wmi/gpu_mux_mode /sys/devices/platform/asus-nb-wmi/dgpu_disable /sys/devices/platform/asus-nb-wmi/panel_od /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile /sys/firmware/acpi/platform_profile 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="firmware-attributes", KERNEL=="asus-armoury", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value 2>/dev/null || true; chmod 664 /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="hwmon", ATTR{name}=="asus_custom_fan_curve", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/pwm* 2>/dev/null || true; chmod 664 /sys%p/pwm* 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="hwmon", ATTR{name}=="asus", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/pwm*_enable 2>/dev/null || true; chmod 664 /sys%p/pwm*_enable 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="power_supply", KERNEL=="BAT*", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/charge_control_end_threshold 2>/dev/null || true; chmod 664 /sys%p/charge_control_end_threshold 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="leds", KERNEL=="asus::kbd_backlight", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/brightness /sys%p/kbd_rgb_mode /sys%p/kbd_rgb_state 2>/dev/null || true; chmod 664 /sys%p/brightness /sys%p/kbd_rgb_mode /sys%p/kbd_rgb_state 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="cpu", KERNEL=="cpu0", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || true; chmod 664 /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || true'"
EOF

udevadm control --reload-rules
udevadm trigger \
  --subsystem-match=platform \
  --subsystem-match=hwmon \
  --subsystem-match=power_supply \
  --subsystem-match=leds \
  --subsystem-match=firmware-attributes \
  --subsystem-match=cpu

# Immediate apply for current session
chgrp wheel \
  /sys/firmware/acpi/platform_profile \
  /sys/devices/system/cpu/cpufreq/boost \
  /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value \
  /sys/class/power_supply/BAT*/charge_control_end_threshold \
  /sys/class/leds/asus::kbd_backlight/brightness \
  /sys/class/leds/asus::kbd_backlight/kbd_rgb_mode \
  /sys/class/leds/asus::kbd_backlight/kbd_rgb_state 2>/dev/null || true

chmod 664 \
  /sys/firmware/acpi/platform_profile \
  /sys/devices/system/cpu/cpufreq/boost \
  /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value \
  /sys/class/power_supply/BAT*/charge_control_end_threshold \
  /sys/class/leds/asus::kbd_backlight/brightness \
  /sys/class/leds/asus::kbd_backlight/kbd_rgb_mode \
  /sys/class/leds/asus::kbd_backlight/kbd_rgb_state 2>/dev/null || true

echo "✓ udev rules installed at ${RULE_FILE} (wheel group + uaccess)."
