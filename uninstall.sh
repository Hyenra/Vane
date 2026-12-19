#!/usr/bin/env bash
set -euo pipefail

TARGET_USER="${SUDO_USER:-$(id -un)}"
TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"

if [[ "${EUID}" -ne 0 ]]; then
  exec sudo "$0" "$@"
fi

echo "==> Stopping Vane & vaned..."
pkill -x vane 2>/dev/null || true
systemctl disable --now vaned.service 2>/dev/null || true
systemctl disable --now vane-permissions.service 2>/dev/null || true

echo "==> Removing binaries, services, icons, and legacy rules..."
rm -f \
  /usr/local/bin/vane \
  /usr/local/bin/vaned \
  /usr/local/bin/vane-osd \
  /usr/bin/vane \
  /usr/bin/vane-osd \
  /run/vaned.sock \
  /run/vaned-gpu-pending.json \
  /etc/systemd/system/vaned.service \
  /etc/systemd/system/vane-permissions.service \
  /usr/local/libexec/vane-apply-permissions.sh \
  /etc/udev/rules.d/90-vane-asus.rules \
  /etc/udev/rules.d/99-vane-asus.rules \
  /etc/xdg/autostart/vane-autostart.desktop \
  /usr/lib/systemd/user/vane-session.service \
  /usr/share/applications/vane.desktop \
  /usr/share/applications/io.github.hyenra.vane.desktop \
  /usr/share/icons/hicolor/256x256/apps/vane.png \
  /usr/share/icons/hicolor/256x256/apps/io.github.hyenra.vane.png \
  /usr/share/icons/hicolor/scalable/apps/vane.svg \
  /usr/share/icons/hicolor/scalable/apps/io.github.hyenra.vane.svg

rm -rf /var/lib/vane
rm -f /run/vaned*

systemctl daemon-reload
gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true

if [[ -n "${TARGET_HOME}" && -d "${TARGET_HOME}" ]]; then
  rm -f \
    "${TARGET_HOME}/.config/autostart/vane.desktop" \
    "${TARGET_HOME}/.local/share/applications/vane.desktop" \
    "${TARGET_HOME}/.local/share/applications/io.github.hyenra.vane.desktop" \
    "${TARGET_HOME}/.local/share/icons/hicolor/256x256/apps/vane.png" \
    "${TARGET_HOME}/.local/share/icons/hicolor/256x256/apps/io.github.hyenra.vane.png" \
    "${TARGET_HOME}/.local/share/icons/hicolor/scalable/apps/vane.svg" \
    "${TARGET_HOME}/.local/share/icons/hicolor/scalable/apps/io.github.hyenra.vane.svg"
fi

echo "✓ Vane completely uninstalled."
