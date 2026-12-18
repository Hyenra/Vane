#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_PATH="${PROJECT_DIR}/src-tauri/target/release/vane"
ICON_PNG="${PROJECT_DIR}/src-tauri/icons/256x256.png"
ICON_SVG="${PROJECT_DIR}/src-tauri/icons/vane.svg"

ICON_DIR_PNG="${HOME}/.local/share/icons/hicolor/256x256/apps"
ICON_DIR_SVG="${HOME}/.local/share/icons/hicolor/scalable/apps"
APP_DIR="${HOME}/.local/share/applications"
AUTOSTART_DIR="${HOME}/.config/autostart"

mkdir -p "${ICON_DIR_PNG}" "${ICON_DIR_SVG}" "${APP_DIR}" "${AUTOSTART_DIR}"

# Install unified amber V icon under both binary name and Tauri app identifier for COSMIC Dock
cp -f "${ICON_PNG}" "${ICON_DIR_PNG}/vane.png"
cp -f "${ICON_PNG}" "${ICON_DIR_PNG}/io.github.hyenra.vane.png"
cp -f "${ICON_SVG}" "${ICON_DIR_SVG}/vane.svg"
cp -f "${ICON_SVG}" "${ICON_DIR_SVG}/io.github.hyenra.vane.svg"

cat > "${APP_DIR}/vane.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Vane
Comment=ASUS Linux Hardware Control Center
Exec=${BIN_PATH}
Icon=${ICON_DIR_PNG}/vane.png
Terminal=false
Categories=System;Settings;HardwareSettings;
StartupNotify=true
StartupWMClass=vane
EOF

# Wayland app_id alias so COSMIC Dock matches io.github.hyenra.vane without duplicating menu entries
cat > "${APP_DIR}/io.github.hyenra.vane.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Vane
Comment=ASUS Linux Hardware Control Center
Exec=${BIN_PATH}
Icon=${ICON_DIR_PNG}/vane.png
Terminal=false
NoDisplay=true
StartupWMClass=io.github.hyenra.vane
EOF

cat > "${AUTOSTART_DIR}/vane.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Vane
Comment=ASUS Linux Hardware Control Center (Background Tray & Hotkeys)
Exec=${BIN_PATH} --minimized
Icon=${ICON_DIR_PNG}/vane.png
Terminal=false
X-GNOME-Autostart-enabled=true
StartupWMClass=vane
EOF

chmod 644 "${APP_DIR}/vane.desktop" "${APP_DIR}/io.github.hyenra.vane.desktop" "${AUTOSTART_DIR}/vane.desktop"

gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" 2>/dev/null || true
update-desktop-database "${APP_DIR}" 2>/dev/null || true

echo "✓ Vane desktop entries, autostart, and unified COSMIC Dock icons installed."
echo "  Desktop:   ${APP_DIR}/vane.desktop (+ io.github.hyenra.vane.desktop alias)"
echo "  Autostart: ${AUTOSTART_DIR}/vane.desktop"
echo "  Icon:      ${ICON_DIR_PNG}/vane.png"
