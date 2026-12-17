#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" != "--root-phase" ]]; then
    if [[ "${EUID}" -eq 0 ]]; then
        set -- "--root-phase"
    else
        echo "==> [1/4] Compiling native Wayland Layer-Shell OSD (vane-osd)..."
        make -C "${REPO_DIR}/native/osd"

        echo "==> [2/4] Requesting sudo to install system files and start vaned..."
        sudo bash "${BASH_SOURCE[0]}" --root-phase

        echo "==> [4/4] Restarting Wayland session agent and opening Vane..."
        pkill -u "${USER}" -f "/usr/bin/asus-control" 2>/dev/null || true
        pkill -u "${USER}" -f "asus-control-osd" 2>/dev/null || true
        pkill -u "${USER}" -f "/usr/bin/vane" 2>/dev/null || true
        pkill -u "${USER}" -f "vane-osd" 2>/dev/null || true
        sleep 0.25

        systemctl --user daemon-reload 2>/dev/null || true
        nohup /usr/bin/vane --background >/dev/null 2>&1 &
        sleep 0.45
        nohup /usr/bin/vane >/dev/null 2>&1 &

        echo ""
        echo "Vane installed & launched!"
        echo "  • Top-left Control key -> Open / Hide Vane window"
        echo "  • Fn + F5              -> Performance & Fan Mode + Wayland OSD"
        echo "  • Fn + F4              -> Keyboard Lighting Mode + Wayland OSD"
        exit 0
    fi
fi

# ----------------------------------------------------------------------
# Root installation phase
# ----------------------------------------------------------------------
INSTALL_LIB="/usr/lib/vane"

if [[ ! -x "${REPO_DIR}/native/osd/vane-osd" ]]; then
    make -C "${REPO_DIR}/native/osd"
fi

# Cleanly migrate & remove legacy prototype (`asus-controld`) if present
if systemctl list-unit-files asus-controld.service >/dev/null 2>&1; then
    systemctl disable --now asus-controld.service 2>/dev/null || true
fi
if [[ -f /etc/asus-control/config.json && ! -f /etc/vane/config.json ]]; then
    install -d /etc/vane
    cp /etc/asus-control/config.json /etc/vane/config.json
fi
rm -rf /usr/lib/asus-control
rm -f /usr/bin/asus-control /usr/bin/asus-controld /usr/bin/asus-control-osd
rm -f /usr/lib/systemd/system/asus-controld.service
rm -f /usr/lib/systemd/user/asus-control-session.service
rm -f /etc/xdg/autostart/asus-control-autostart.desktop
rm -f /usr/share/applications/asus-control.desktop
rm -f /usr/share/icons/hicolor/scalable/apps/asus-control.svg

echo "==> Installing Vane files to ${INSTALL_LIB}..."
install -d "${INSTALL_LIB}"
rm -rf "${INSTALL_LIB}/vane"
cp -r "${REPO_DIR}/src/vane" "${INSTALL_LIB}/vane"
install -Dm755 "${REPO_DIR}/native/osd/vane-osd" "${INSTALL_LIB}/vane-osd"
ln -sf "${INSTALL_LIB}/vane-osd" /usr/bin/vane-osd

cat > /usr/bin/vane <<'EOF'
#!/usr/bin/env python3
import sys
sys.path.insert(0, "/usr/lib/vane")
from vane.app import main
if __name__ == "__main__":
    main()
EOF
chmod 755 /usr/bin/vane

cat > /usr/bin/vaned <<'EOF'
#!/usr/bin/env python3
import sys
sys.path.insert(0, "/usr/lib/vane")
from vane.daemon import main
if __name__ == "__main__":
    main()
EOF
chmod 755 /usr/bin/vaned

install -Dm644 "${REPO_DIR}/data/vane.svg" /usr/share/icons/hicolor/scalable/apps/vane.svg
install -Dm644 "${REPO_DIR}/data/vane.desktop" /usr/share/applications/vane.desktop
install -Dm644 "${REPO_DIR}/data/vane-autostart.desktop" /etc/xdg/autostart/vane-autostart.desktop
install -Dm644 "${REPO_DIR}/data/systemd/vaned.service" /usr/lib/systemd/system/vaned.service
install -Dm644 "${REPO_DIR}/data/systemd/vane-session.service" /usr/lib/systemd/user/vane-session.service

gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || true

echo "==> [3/4] Starting vaned hardware daemon..."
systemctl daemon-reload
systemctl enable vaned.service
systemctl restart vaned.service
