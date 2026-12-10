# Maintainer: LogiLinux contributors
pkgname=logilinux
pkgver=0.1.0
pkgrel=1
pkgdesc="Configure Logitech mice, keyboards, headsets and webcams (DPI, polling rate, onboard profiles, buttons, lighting)"
arch=('any')
license=('MIT')
depends=('python' 'python-gobject' 'gtk4' 'libadwaita')
makedepends=('python-build' 'python-installer' 'python-setuptools')
source=()

build() {
  cd "$startdir"
  python -m build --wheel --no-isolation --outdir "$srcdir/dist"
}

package() {
  cd "$startdir"
  python -m installer --destdir="$pkgdir" "$srcdir"/dist/*.whl
  install -Dm644 data/42-logilinux.rules "$pkgdir/usr/lib/udev/rules.d/42-logilinux.rules"
  install -Dm644 data/io.github.logilinux.LogiLinux.desktop "$pkgdir/usr/share/applications/io.github.logilinux.LogiLinux.desktop"
  install -Dm644 data/io.github.logilinux.LogiLinux.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/io.github.logilinux.LogiLinux.svg"
  sed 's|%h/.local/bin/logilinux|/usr/bin/logilinux|' data/logilinux.service | install -Dm644 /dev/stdin "$pkgdir/usr/lib/systemd/user/logilinux.service"
  install -Dm644 data/42-logilinux.rules "$pkgdir/usr/share/logilinux/42-logilinux.rules"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
