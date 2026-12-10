#!/bin/sh
# LogiLinux installer: installs for the current user into ~/.local,
# plus the udev rule (needs sudo once) so devices can be accessed without root.
set -eu

SRC="$(cd "$(dirname "$0")" && pwd)"
PREFIX="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin"
APPDIR="$PREFIX/logilinux"

check() { python3 -c "$1" 2>/dev/null || { echo "Missing dependency: $2"; MISSING=1; }; }
MISSING=0
check "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); from gi.repository import Gtk, Adw" \
      "python-gobject, gtk4 and libadwaita (Arch: pacman -S python-gobject gtk4 libadwaita | Debian/Ubuntu: apt install python3-gi gir1.2-adw-1 | Fedora: dnf install python3-gobject libadwaita)"
[ "$MISSING" = 0 ] || exit 1

case "${1:-install}" in
  uninstall)
    systemctl --user disable --now logilinux.service 2>/dev/null || true
    rm -rf "$APPDIR" "$BIN/logilinux" "$HOME/.config/systemd/user/logilinux.service" \
           "$PREFIX/applications/io.github.logilinux.LogiLinux.desktop" \
           "$PREFIX/icons/hicolor/scalable/apps/io.github.logilinux.LogiLinux.svg"
    echo "Removed. The udev rule stays in /etc/udev/rules.d/42-logilinux.rules (remove it with sudo if wanted)."
    exit 0 ;;
esac

echo "Installing LogiLinux to $APPDIR"
rm -rf "$APPDIR"
mkdir -p "$APPDIR" "$BIN" "$PREFIX/applications" "$PREFIX/icons/hicolor/scalable/apps" "$HOME/.config/systemd/user"
cp -r "$SRC/logilinux" "$SRC/data" "$APPDIR/"
find "$APPDIR" -name __pycache__ -type d -exec rm -rf {} +

cat > "$BIN/logilinux" <<WRAP
#!/bin/sh
PYTHONPATH="$APPDIR\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m logilinux "\$@"
WRAP
chmod +x "$BIN/logilinux"

cp "$SRC/data/io.github.logilinux.LogiLinux.desktop" "$PREFIX/applications/"
cp "$SRC/data/io.github.logilinux.LogiLinux.svg" "$PREFIX/icons/hicolor/scalable/apps/"
cp "$SRC/data/logilinux.service" "$HOME/.config/systemd/user/"
update-desktop-database "$PREFIX/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$PREFIX/icons/hicolor" 2>/dev/null || true

if command -v systemctl >/dev/null; then
  systemctl --user daemon-reload
  systemctl --user enable --now logilinux.service && echo "Background service enabled."
fi

if [ ! -f /etc/udev/rules.d/42-logilinux.rules ] && [ ! -f /usr/lib/udev/rules.d/42-logilinux.rules ]; then
  echo
  echo "Installing the udev rule (needs sudo once)..."
  sudo install -m 644 "$SRC/data/42-logilinux.rules" /etc/udev/rules.d/42-logilinux.rules
  sudo udevadm control --reload-rules
  sudo udevadm trigger --subsystem-match=hidraw
fi

case ":$PATH:" in *":$BIN:"*) ;; *) echo "Note: add $BIN to your PATH to run 'logilinux' from a terminal." ;; esac
echo "Done. Start LogiLinux from your app menu or run: logilinux"
