#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_USER="${SUDO_USER:-$(id -un)}"
TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6)"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Building Vane & vaned before privileged install..."
  if [[ ! -x "${PROJECT_DIR}/src-tauri/target/release/vane" || ! -x "${PROJECT_DIR}/src-tauri/target/release/vaned" ]]; then
    (
      cd "${PROJECT_DIR}"
      npm install
      npm run tauri build -- --no-bundle
      cargo build --release --manifest-path src-tauri/Cargo.toml --bin vaned
    )
  fi
  if [[ -d "${PROJECT_DIR}/native/osd" && ! -x "${PROJECT_DIR}/native/osd/vane-osd" ]]; then
    make -C "${PROJECT_DIR}/native/osd" || true
  fi
  exec sudo "$0" "$@"
fi

VANE_BIN="${PROJECT_DIR}/src-tauri/target/release/vane"
VANED_BIN="${PROJECT_DIR}/src-tauri/target/release/vaned"

if [[ ! -x "${VANE_BIN}" || ! -x "${VANED_BIN}" ]]; then
  echo "Error: Compiled binaries not found in ${PROJECT_DIR}/src-tauri/target/release/." >&2
  echo "Run './install.sh' as your normal user (without sudo) to build automatically." >&2
  exit 1
fi

echo "==> Cleaning legacy udev/permission workarounds if present..."
systemctl disable --now vane-permissions.service 2>/dev/null || true
rm -f \
  /etc/udev/rules.d/90-vane-asus.rules \
  /etc/udev/rules.d/99-vane-asus.rules \
  /etc/systemd/system/vane-permissions.service \
  /usr/local/libexec/vane-apply-permissions.sh \
  /etc/xdg/autostart/vane-autostart.desktop \
  /usr/bin/vane \
  /usr/bin/vane-osd \
  /usr/lib/systemd/user/vane-session.service

echo "==> Installing binaries to /usr/local/bin/..."
systemctl stop vaned.service 2>/dev/null || true
install -Dm755 "${VANE_BIN}" /usr/local/bin/vane
install -Dm755 "${VANED_BIN}" /usr/local/bin/vaned
if [[ -x "${PROJECT_DIR}/native/osd/vane-osd" ]]; then
  install -Dm755 "${PROJECT_DIR}/native/osd/vane-osd" /usr/local/bin/vane-osd
fi

echo "==> Installing systemd service /etc/systemd/system/vaned.service..."
cat > /etc/systemd/system/vaned.service << 'EOF'
[Unit]
Description=Vane ASUS Hardware Control Daemon
Before=display-manager.service
After=local-fs.target systemd-udev-settle.service

[Service]
Type=simple
ExecStart=/usr/local/bin/vaned
Restart=on-failure
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now vaned.service

echo "==> Installing unified icons and desktop entries..."
install -Dm644 "${PROJECT_DIR}/src-tauri/icons/256x256.png" /usr/share/icons/hicolor/256x256/apps/vane.png
install -Dm644 "${PROJECT_DIR}/src-tauri/icons/256x256.png" /usr/share/icons/hicolor/256x256/apps/io.github.hyenra.vane.png
install -Dm644 "${PROJECT_DIR}/src-tauri/icons/vane.svg" /usr/share/icons/hicolor/scalable/apps/vane.svg
install -Dm644 "${PROJECT_DIR}/src-tauri/icons/vane.svg" /usr/share/icons/hicolor/scalable/apps/io.github.hyenra.vane.svg

cat > /usr/share/applications/vane.desktop << 'EOF'
[Desktop Entry]
Type=Application
Name=Vane
Comment=ASUS Linux Hardware Control Center
Exec=/usr/local/bin/vane
Icon=vane
Terminal=false
Categories=System;Settings;HardwareSettings;
StartupNotify=true
StartupWMClass=vane
EOF

cat > /usr/share/applications/io.github.hyenra.vane.desktop << 'EOF'
[Desktop Entry]
Type=Application
Name=Vane
Comment=ASUS Linux Hardware Control Center
Exec=/usr/local/bin/vane
Icon=vane
Terminal=false
NoDisplay=true
StartupWMClass=io.github.hyenra.vane
EOF

gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true

# Install user autostart entry (minimized to tray) and clean old user-local duplicates
if [[ -n "${TARGET_HOME}" && -d "${TARGET_HOME}" ]]; then
  AUTOSTART_DIR="${TARGET_HOME}/.config/autostart"
  mkdir -p "${AUTOSTART_DIR}"
  cat > "${AUTOSTART_DIR}/vane.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Name=Vane
Comment=ASUS Linux Hardware Control Center (Tray & Hotkeys)
Exec=/usr/local/bin/vane --minimized
Icon=vane
Terminal=false
X-GNOME-Autostart-enabled=true
StartupWMClass=vane
EOF
  chown "${TARGET_USER}:${TARGET_USER}" "${AUTOSTART_DIR}/vane.desktop" 2>/dev/null || true
  rm -f \
    "${TARGET_HOME}/.local/share/applications/vane.desktop" \
    "${TARGET_HOME}/.local/share/applications/io.github.hyenra.vane.desktop"
fi

echo ""
echo "✓ Vane installed successfully!"
echo "  Daemon:    systemctl status vaned"
echo "  Socket:    /run/vaned.sock"
echo "  Launch UI: vane"
