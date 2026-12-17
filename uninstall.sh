#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    exec sudo bash "${BASH_SOURCE[0]}" "$@"
fi

echo "==> Stopping Vane services..."
systemctl disable --now vaned.service 2>/dev/null || true
pkill -f "/usr/bin/vane" 2>/dev/null || true
pkill -f "vane-osd" 2>/dev/null || true

echo "==> Removing installed files..."
rm -rf /usr/lib/vane
rm -f /usr/bin/vane /usr/bin/vaned /usr/bin/vane-osd
rm -f /usr/lib/systemd/system/vaned.service
rm -f /usr/lib/systemd/user/vane-session.service
rm -f /etc/xdg/autostart/vane-autostart.desktop
rm -f /usr/share/applications/vane.desktop
rm -f /usr/share/icons/hicolor/scalable/apps/vane.svg

systemctl daemon-reload
echo "Vane uninstalled cleanly. (/etc/vane/config.json preserved)"
