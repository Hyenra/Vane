#!/usr/bin/env bash
set -euo pipefail

RULE_FILE="/etc/udev/rules.d/90-vane-asus.rules"
PERM_HELPER="/usr/local/libexec/vane-apply-permissions.sh"
PERM_SERVICE="/etc/systemd/system/vane-permissions.service"

if [[ "${EUID}" -ne 0 ]]; then
  exec sudo "$0" "$@"
fi

# Stop and remove legacy Python Vane installation if present so it never conflicts on reboot
if systemctl is-active --quiet vaned.service 2>/dev/null || systemctl is-enabled --quiet vaned.service 2>/dev/null; then
  systemctl disable --now vaned.service 2>/dev/null || true
fi
pkill -f "python3 /usr/bin/vane" 2>/dev/null || true
rm -f \
  /etc/xdg/autostart/vane-autostart.desktop \
  /usr/bin/vane \
  /usr/share/applications/vane.desktop \
  /usr/lib/systemd/user/vane-session.service \
  /etc/systemd/system/vaned.service \
  /usr/bin/vane-osd

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -x "${PROJECT_DIR}/src-tauri/target/release/vane" ]]; then
  ln -sf "${PROJECT_DIR}/src-tauri/target/release/vane" /usr/local/bin/vane
fi

# 1. Install udev rules for ASUS sysfs + WMI / N-KEY / ITE5570 input devices
cat > "${RULE_FILE}" << 'EOF'
# Vane — ASUS Linux Control Center udev permissions (wheel group + uaccess)
ACTION=="add|change", SUBSYSTEM=="platform", KERNEL=="asus-nb-wmi", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy /sys/devices/platform/asus-nb-wmi/gpu_mux_mode /sys/devices/platform/asus-nb-wmi/dgpu_disable /sys/devices/platform/asus-nb-wmi/panel_od /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile /sys/firmware/acpi/platform_profile 2>/dev/null || true; chmod 664 /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy /sys/devices/platform/asus-nb-wmi/gpu_mux_mode /sys/devices/platform/asus-nb-wmi/dgpu_disable /sys/devices/platform/asus-nb-wmi/panel_od /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile /sys/firmware/acpi/platform_profile 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="firmware-attributes", KERNEL=="asus-armoury", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value 2>/dev/null || true; chmod 664 /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="hwmon", ATTR{name}=="asus_custom_fan_curve", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/pwm* 2>/dev/null || true; chmod 664 /sys%p/pwm* 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="hwmon", ATTR{name}=="asus", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/pwm*_enable 2>/dev/null || true; chmod 664 /sys%p/pwm*_enable 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="power_supply", KERNEL=="BAT*", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/charge_control_end_threshold 2>/dev/null || true; chmod 664 /sys%p/charge_control_end_threshold 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="leds", KERNEL=="asus::kbd_backlight", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys%p/brightness /sys%p/kbd_rgb_mode /sys%p/kbd_rgb_state 2>/dev/null || true; chmod 664 /sys%p/brightness /sys%p/kbd_rgb_mode /sys%p/kbd_rgb_state 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="cpu", KERNEL=="cpu0", TAG+="uaccess", RUN+="/bin/sh -c 'chgrp wheel /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || true; chmod 664 /sys/devices/system/cpu/cpufreq/boost 2>/dev/null || true'"
ACTION=="add|change", SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="Asus WMI hotkeys", GROUP="wheel", MODE="0640", TAG+="uaccess"
ACTION=="add|change", SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="*N-KEY Device*", GROUP="wheel", MODE="0640", TAG+="uaccess"
ACTION=="add|change", SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="*ITE5570*", GROUP="wheel", MODE="0640", TAG+="uaccess"
EOF

# 2. Install boot-time systemd oneshot helper & service so late-loading sysfs/hwmon/input nodes ALWAYS get permissions
mkdir -p "$(dirname "${PERM_HELPER}")"
cat > "${PERM_HELPER}" << 'EOF'
#!/usr/bin/env bash
set -u

apply_rw() {
  for p in "$@"; do
    if [[ -e "$p" ]]; then
      chgrp wheel "$p" 2>/dev/null || true
      chmod 664 "$p" 2>/dev/null || true
    fi
  done
}

apply_rw \
  /sys/firmware/acpi/platform_profile \
  /sys/devices/platform/asus-nb-wmi/throttle_thermal_policy \
  /sys/devices/platform/asus-nb-wmi/gpu_mux_mode \
  /sys/devices/platform/asus-nb-wmi/dgpu_disable \
  /sys/devices/platform/asus-nb-wmi/panel_od \
  /sys/devices/platform/asus-nb-wmi/platform-profile/*/profile \
  /sys/class/firmware-attributes/asus-armoury/attributes/*/current_value \
  /sys/class/power_supply/BAT*/charge_control_end_threshold \
  /sys/class/leds/asus::kbd_backlight/brightness \
  /sys/class/leds/asus::kbd_backlight/kbd_rgb_mode \
  /sys/class/leds/asus::kbd_backlight/kbd_rgb_state \
  /sys/devices/system/cpu/cpufreq/boost

for h in /sys/class/hwmon/hwmon*; do
  [[ -r "$h/name" ]] || continue
  n="$(cat "$h/name" 2>/dev/null || true)"
  if [[ "$n" == "asus_custom_fan_curve" ]]; then
    apply_rw "$h"/pwm*
  elif [[ "$n" == "asus" ]]; then
    apply_rw "$h"/pwm*_enable
  fi
done

# Grant wheel read access to Asus WMI hotkeys, N-KEY Device, and ITE5570 input nodes
awk '
  /^N: Name=/ { name = tolower($0) }
  /^H: Handlers=/ {
    if (name ~ /asus wmi hotkeys|asus-nb-wmi|n-key device|ite5570/) {
      for (i = 1; i <= NF; i++) {
        if ($i ~ /^event[0-9]+$/) print "/dev/input/" $i
      }
    }
    name = ""
  }
' /proc/bus/input/devices | while read -r dev; do
  if [[ -e "$dev" ]]; then
    chgrp wheel "$dev" 2>/dev/null || true
    chmod 640 "$dev" 2>/dev/null || true
  fi
done
EOF
chmod 755 "${PERM_HELPER}"

cat > "${PERM_SERVICE}" << EOF
[Unit]
Description=Vane ASUS Hardware Sysfs & Input Permissions
After=multi-user.target systemd-udev-settle.service

[Service]
Type=oneshot
ExecStart=${PERM_HELPER}
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

udevadm control --reload-rules
udevadm trigger \
  --subsystem-match=platform \
  --subsystem-match=hwmon \
  --subsystem-match=power_supply \
  --subsystem-match=leds \
  --subsystem-match=firmware-attributes \
  --subsystem-match=cpu \
  --subsystem-match=input

systemctl daemon-reload
systemctl enable --now vane-permissions.service

echo "✓ udev rules & systemd service (vane-permissions.service) installed and applied."
