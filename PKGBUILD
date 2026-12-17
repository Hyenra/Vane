# Maintainer: Ahmet Ali Yılmaz <aaliyilmaz0@outlook.com>
pkgname=vane
pkgver=0.1.0
pkgrel=1
pkgdesc="Sleek native GTK4/Libadwaita hardware control center and Wayland Layer-Shell OSD for ASUS laptops"
arch=('x86_64')
url="https://github.com/Hyenra/Vane"
license=('MIT')
depends=('python' 'python-gobject' 'python-cairo' 'gtk4' 'libadwaita' 'wayland' 'pango' 'cairo')
makedepends=('gcc' 'wayland' 'pkgconf' 'make')
source=()

build() {
  cd "${startdir}"
  make -C native/osd
}

package() {
  cd "${startdir}"
  install -d "${pkgdir}/usr/lib/vane"
  cp -r src/vane "${pkgdir}/usr/lib/vane/vane"
  install -Dm755 native/osd/vane-osd "${pkgdir}/usr/lib/vane/vane-osd"
  install -d "${pkgdir}/usr/bin"
  ln -sf /usr/lib/vane/vane-osd "${pkgdir}/usr/bin/vane-osd"

  cat > "${pkgdir}/usr/bin/vane" <<'EOF'
#!/usr/bin/env python3
import sys
sys.path.insert(0, "/usr/lib/vane")
from vane.app import main
if __name__ == "__main__":
    main()
EOF
  chmod 755 "${pkgdir}/usr/bin/vane"

  cat > "${pkgdir}/usr/bin/vaned" <<'EOF'
#!/usr/bin/env python3
import sys
sys.path.insert(0, "/usr/lib/vane")
from vane.daemon import main
if __name__ == "__main__":
    main()
EOF
  chmod 755 "${pkgdir}/usr/bin/vaned"

  install -Dm644 data/vane.svg "${pkgdir}/usr/share/icons/hicolor/scalable/apps/vane.svg"
  install -Dm644 data/vane.desktop "${pkgdir}/usr/share/applications/vane.desktop"
  install -Dm644 data/vane-autostart.desktop "${pkgdir}/etc/xdg/autostart/vane-autostart.desktop"
  install -Dm644 data/systemd/vaned.service "${pkgdir}/usr/lib/systemd/system/vaned.service"
  install -Dm644 data/systemd/vane-session.service "${pkgdir}/usr/lib/systemd/user/vane-session.service"
  install -Dm644 LICENSE "${pkgdir}/usr/share/licenses/${pkgname}/LICENSE"
}
