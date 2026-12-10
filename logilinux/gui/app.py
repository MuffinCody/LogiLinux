"""Main window: device list on the left, device page on the right."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys

from .common import Worker, battery_icon, battery_text, load_css  # also sets gi versions
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import __version__
from ..devices import DeviceManager, LogiDevice, ScanResult
from ..i18n import _
from ..webcam import Webcam, find_webcams
from .device_view import DeviceView
from .webcam_view import WebcamView

APP_ID = "io.github.logilinux.LogiLinux"
RULE_CMD = ("sudo install -m 644 {rules} /etc/udev/rules.d/ && sudo udevadm control --reload-rules "
            "&& sudo udevadm trigger --subsystem-match=hidraw")
SERVICE = "logilinux.service"


def _rules_path() -> str:
    for p in (os.path.join(os.path.dirname(__file__), "..", "..", "data", "42-logilinux.rules"),
              "/usr/share/logilinux/42-logilinux.rules",
              os.path.expanduser("~/.local/share/logilinux/data/42-logilinux.rules")):
        if os.path.exists(p):
            return os.path.realpath(p)
    return "42-logilinux.rules"


class DeviceRow(Gtk.ListBoxRow):
    def __init__(self, key: str, name: str, icon: str, subtitle: str):
        super().__init__()
        self.key = key
        box = Gtk.Box(spacing=12, css_classes=["device-row"])
        img = Gtk.Image(icon_name=icon, pixel_size=32, css_classes=["device-icon"])
        box.append(img)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        title = Gtk.Label(label=name, xalign=0, ellipsize=3)
        title.add_css_class("heading")
        self.subtitle = Gtk.Label(label=subtitle, xalign=0, css_classes=["dim-label", "caption"])
        text.append(title)
        text.append(self.subtitle)
        box.append(text)
        self.batt = Gtk.Image(visible=False)
        box.append(self.batt)
        self.set_child(box)

    def set_battery(self, b) -> None:
        if b:
            self.batt.set_from_icon_name(battery_icon(b.level, b.charging))
            self.batt.set_tooltip_text(battery_text(b))
            self.batt.set_visible(True)
            self.subtitle.set_label(battery_text(b))


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="LogiLinux", default_width=1180, default_height=780)
        self.worker = Worker()
        self.manager = DeviceManager()
        self.rows: dict[str, DeviceRow] = {}
        self.views: dict[str, Gtk.Widget] = {}
        self.items: dict[str, object] = {}
        self._signature = None
        self._scanning = False
        self._offline = False
        self._ticks = 0

        # sidebar
        self.listbox = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.listbox.connect("row-selected", self._on_select)
        side_header = Adw.HeaderBar(title_widget=Gtk.Label(label="LogiLinux", css_classes=["brand"]))
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=_("Refresh"))
        refresh.connect("clicked", lambda _b: self.scan(force=True))
        side_header.pack_start(refresh)
        menu = Gio.Menu()
        menu.append(_("Settings"), "app.settings")
        menu.append(_("About LogiLinux"), "app.about")
        side_header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu))
        side = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.listbox, vexpand=True))
        side.add_top_bar(side_header)

        self.content = Adw.NavigationPage(title=_("Devices"), child=self._status_loading())
        self.split = Adw.NavigationSplitView(
            sidebar=Adw.NavigationPage(title=_("Devices"), child=side),
            content=self.content, min_sidebar_width=260, max_sidebar_width=320)
        self.set_content(self.split)

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 700sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)

        self.scan(force=True)
        GLib.timeout_add_seconds(2, self._hotplug_tick)
        GLib.timeout_add_seconds(60, self._battery_tick)
        self.connect("close-request", self._on_close)

    # -- status pages ------------------------------------------------------------
    def _status_loading(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=12)
        box.append(Adw.Spinner(width_request=48, height_request=48))
        return box

    def _status_empty(self, res: ScanResult) -> Gtk.Widget:
        if res.inaccessible:
            cmd = RULE_CMD.format(rules=shlex.quote(_rules_path()))
            page = Adw.StatusPage(icon_name="dialog-password-symbolic", title=_("No permission to access your devices"),
                                  description=_("LogiLinux needs a udev rule so it can talk to Logitech devices without root. "
                                                "Run this once in a terminal, then click Refresh:"))
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
            lbl = Gtk.Label(label=cmd, selectable=True, wrap=True, max_width_chars=70, css_classes=["monospace", "card"])
            lbl.set_margin_start(12)
            lbl.set_margin_end(12)
            box.append(lbl)
            copy = Gtk.Button(label=_("Copy command"), halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])

            def do_copy(_b):
                Gdk.Display.get_default().get_clipboard().set(cmd)
                copy.set_label(_("Copied"))
            copy.connect("clicked", do_copy)
            box.append(copy)
            page.set_child(box)
        else:
            page = Adw.StatusPage(icon_name="input-mouse-symbolic", title=_("No devices found"),
                                  description=_("Connect a Logitech mouse, keyboard, headset or webcam."))
        tv = Adw.ToolbarView(content=page)
        tv.add_top_bar(Adw.HeaderBar(show_title=False))
        return tv

    # -- scanning ----------------------------------------------------------------
    def _signature_now(self):
        try:
            return (self.manager.node_signature(), tuple(c.path for c in find_webcams()))
        except OSError:
            return None

    def scan(self, force: bool = False) -> None:
        if self._scanning:
            return
        self._scanning = True
        self._signature = self._signature_now()

        def work():
            res = self.manager.scan()
            batteries = {}
            for d in res.devices:
                if d.has_battery:
                    try:
                        batteries[d.key] = d.battery()
                    except Exception:  # noqa: BLE001
                        pass
            return res, batteries
        self.worker.run(work, self._scanned, self._scan_failed)

    def _scan_failed(self, e) -> None:
        self._scanning = False
        print("scan failed:", e, file=sys.stderr)

    def _scanned(self, result) -> None:
        self._scanning = False
        res, batteries = result
        cams = find_webcams()
        items: dict[str, object] = {}
        for d in res.devices:
            items[d.key] = d
        for c in cams:
            items[c.key] = c
        selected = self.listbox.get_selected_row()
        selected_key = selected.key if selected else None

        # drop vanished devices, add new ones
        for key in list(self.rows):
            if key.startswith("!"):
                continue
            if key not in items or items[key] != self.items.get(key):
                self.listbox.remove(self.rows.pop(key))
                self.views.pop(key, None)
        for key, item in items.items():
            if key in self.rows:
                continue
            if isinstance(item, LogiDevice):
                row = DeviceRow(key, item.name, item.icon, f"{_(item.kind).capitalize()} · {_(item.connection)}")
                row.set_battery(batteries.get(key))
            else:
                row = DeviceRow(key, item.name, "camera-web-symbolic", _("webcam").capitalize())
            self.rows[key] = row
            self.listbox.append(row)

        for key, b in batteries.items():
            if key in self.rows:
                self.rows[key].set_battery(b)

        # devices we see but may not open: offer the udev fix as its own entry
        perm_key = "!permission"
        if res.inaccessible and items:
            if perm_key not in self.rows:
                row = DeviceRow(perm_key, _("Permission needed"), "dialog-password-symbolic",
                                _("Some Logitech devices cannot be accessed"))
                self.rows[perm_key] = row
                self.listbox.prepend(row)
            self.views[perm_key] = self._status_empty(res)
            items[perm_key] = res
        elif perm_key in self.rows:
            self.listbox.remove(self.rows.pop(perm_key))
            self.views.pop(perm_key, None)

        # paired devices that are switched off or out of range
        offline_keys = set()
        for name in res.offline:
            key = "!offline:" + name
            offline_keys.add(key)
            items[key] = res
            if key not in self.rows:
                row = DeviceRow(key, name.replace("Logitech ", ""), "network-wireless-offline-symbolic",
                                _("Offline"))
                row.add_css_class("dim-label")
                self.rows[key] = row
                self.listbox.append(row)
                page = Adw.StatusPage(icon_name="network-wireless-offline-symbolic", title=_("Offline"),
                                      description=_("Switch the device on or move it to wake it up. It appears here automatically."))
                tv = Adw.ToolbarView(content=page)
                tv.add_top_bar(Adw.HeaderBar(show_title=False))
                self.views[key] = tv
        for key in [k for k in self.rows if k.startswith("!offline:") and k not in offline_keys]:
            self.listbox.remove(self.rows.pop(key))
            self.views.pop(key, None)
        self._offline = bool(offline_keys)
        self.items = items

        if not items:
            self.content.set_child(self._status_empty(res))
            self.content.set_title(_("Devices"))
            return
        target = self.rows.get(selected_key) or next(
            (r for k, r in self.rows.items() if not k.startswith("!")), next(iter(self.rows.values())))
        if self.listbox.get_selected_row() is not target:
            self.listbox.select_row(target)
        elif selected_key not in self.views:
            self._show(selected_key)

    def _on_select(self, _lb, row) -> None:
        if row is not None:
            self._show(row.key)
            self.split.set_show_content(True)

    def _show(self, key: str) -> None:
        item = self.items.get(key)
        if item is None:
            return
        view = self.views.get(key)
        if view is None:
            view = DeviceView(self, item) if isinstance(item, LogiDevice) else WebcamView(self, item)
            self.views[key] = view
        if view.get_parent() is not None and view.get_parent() is not self.content:
            view.unparent()
        self.content.set_child(view)
        self.content.set_title(getattr(item, "name", None) or _("Devices"))

    def _hotplug_tick(self) -> bool:
        self._ticks += 1
        if self._scanning:
            return GLib.SOURCE_CONTINUE
        if self._signature_now() != self._signature or (self._offline and self._ticks % 3 == 0):
            self.scan()
        return GLib.SOURCE_CONTINUE

    def _battery_tick(self) -> bool:
        for key, item in self.items.items():
            if isinstance(item, LogiDevice) and item.has_battery:
                def done(b, key=key):
                    if key in self.rows:
                        self.rows[key].set_battery(b)
                    view = self.views.get(key)
                    if isinstance(view, DeviceView):
                        view.update_battery(b)
                # no answer: the device went to sleep or was switched off -> rescan shows it as offline
                self.worker.run(item.battery, done, lambda _e: self.scan())
        return GLib.SOURCE_CONTINUE

    def _on_close(self, *_a):
        self.worker.stop()
        self.manager.close()
        return False


# ---------------------------------------------------------------------------
# settings dialog (background service)
# ---------------------------------------------------------------------------
def _systemctl(*args) -> subprocess.CompletedProcess | None:
    if not shutil.which("systemctl"):
        return None
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


class SettingsDialog(Adw.PreferencesDialog):
    def __init__(self):
        super().__init__(title=_("Settings"))
        page = Adw.PreferencesPage()
        g = Adw.PreferencesGroup(title=_("Background service"), description=_("Runs as a systemd user service."))
        installed = _systemctl("cat", SERVICE)
        row = Adw.SwitchRow(title=_("Re-apply settings when devices reconnect"))
        if installed is None or installed.returncode != 0:
            row.set_sensitive(False)
            row.set_subtitle(_("Service not installed. Run install.sh to install it."))
        else:
            enabled = _systemctl("is-enabled", SERVICE)
            row.set_active(enabled is not None and enabled.stdout.strip() == "enabled")
            row.connect("notify::active", lambda r, _p: _systemctl(
                "enable" if r.get_active() else "disable", "--now", SERVICE))
        g.add(row)
        page.add(g)
        self.add(page)


class LogiApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", self._activate)
        self.connect("startup", self._startup)

    def _startup(self, _app):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        load_css()
        for name, cb in (("about", self._about), ("settings", self._settings),
                         ("quit", lambda *_: self.quit())):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", cb)
            self.add_action(action)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    def _activate(self, _app):
        win = self.props.active_window or MainWindow(self)
        win.present()

    def _about(self, *_a):
        Adw.AboutDialog(
            application_name="LogiLinux", application_icon=APP_ID, version=__version__,
            developer_name="LogiLinux contributors", license_type=Gtk.License.MIT_X11,
            comments=_("Configure Logitech mice, keyboards, headsets and webcams on Linux.")
            + "\n\nNot affiliated with Logitech.",
        ).present(self.props.active_window)

    def _settings(self, *_a):
        SettingsDialog().present(self.props.active_window)


def run() -> int:
    return LogiApp().run([sys.argv[0]])
