"""Webcam page: every V4L2 image control the camera offers."""
from __future__ import annotations

from gi.repository import Adw, GLib, Gtk

from .. import config
from ..i18n import _
from ..webcam import TYPE_BOOLEAN, TYPE_INTEGER, CamControl, Webcam
from .common import clamp_page


class WebcamView(Adw.Bin):
    def __init__(self, window, cam: Webcam):
        super().__init__()
        self.win = window
        self.cam = cam
        self.rows: dict[int, tuple[CamControl, Gtk.Widget]] = {}
        self._timers: dict[int, int] = {}
        self._updating = False
        self.toasts = Adw.ToastOverlay()

        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=cam.name, subtitle=cam.path))
        reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text=_("Reset to defaults"))
        reset.connect("clicked", self._reset)
        header.pack_end(reset)
        tv = Adw.ToolbarView(content=self.toasts)
        tv.add_top_bar(header)
        self.set_child(tv)
        self.build()

    def build(self) -> None:
        try:
            controls = self.cam.controls()
            values = {c.id: self.cam.get(c.id) for c in controls}
        except OSError as e:
            self.toasts.set_child(Adw.StatusPage(icon_name="camera-disabled-symbolic", title=_("Error"),
                                                 description=str(e)))
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        hero = Gtk.Box(spacing=18, margin_bottom=6)
        hero.add_css_class("hero")
        hero.append(Gtk.Image(icon_name="camera-web-symbolic", pixel_size=72, css_classes=["hero-icon"]))
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=4)
        title = Gtk.Label(label=self.cam.name, xalign=0, css_classes=["title-1"])
        sub = Gtk.Label(label=_("Settings are re-applied automatically when the camera reconnects (requires the background service)."),
                        xalign=0, wrap=True, css_classes=["dim-label"])
        t.append(title)
        t.append(sub)
        hero.append(t)
        box.append(hero)

        groups: dict[str, Adw.PreferencesGroup] = {}
        self.rows.clear()
        for c in controls:
            g = groups.get(c.section)
            if g is None:
                g = Adw.PreferencesGroup(title=_(c.section) if c.section else _("Camera"))
                groups[c.section] = g
                box.append(g)
            v = values[c.id]
            if c.type == TYPE_BOOLEAN:
                row = Adw.SwitchRow(title=_(c.name), active=bool(v))
                row.connect("notify::active", lambda r, _p, c=c: self._set(c, int(r.get_active())))
            elif c.menu:
                keys = list(c.menu)
                row = Adw.ComboRow(title=_(c.name), model=Gtk.StringList.new([_(c.menu[k]) for k in keys]))
                if v in keys:
                    row.set_selected(keys.index(v))
                row.connect("notify::selected", lambda r, _p, c=c, keys=keys: self._set(c, keys[r.get_selected()]))
            elif c.type == TYPE_INTEGER:
                row = Adw.ActionRow(title=_(c.name))
                scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, c.minimum, c.maximum, max(1, c.step))
                scale.set_value(v)
                scale.set_hexpand(True)
                scale.set_draw_value(True)
                scale.set_value_pos(Gtk.PositionType.LEFT)
                scale.set_digits(0)
                scale.add_mark(c.default, Gtk.PositionType.BOTTOM, None)
                scale.set_size_request(260, -1)
                scale.connect("value-changed", lambda s, c=c: self._set_debounced(c, int(s.get_value())))
                row.add_suffix(scale)
                row._scale = scale
            else:
                continue
            row.set_sensitive(not c.inactive)
            g.add(row)
            self.rows[c.id] = (c, row)
        self.toasts.set_child(clamp_page(box))

    def _set_debounced(self, c: CamControl, value: int) -> None:
        if self._updating:
            return
        old = self._timers.pop(c.id, 0)
        if old:
            GLib.source_remove(old)

        def fire():
            self._timers.pop(c.id, None)
            self._set(c, value)
            return GLib.SOURCE_REMOVE
        self._timers[c.id] = GLib.timeout_add(120, fire)

    def _set(self, c: CamControl, value: int) -> None:
        if self._updating:
            return
        try:
            self.cam.set(c.id, value)
        except OSError as e:
            self.toasts.add_toast(Adw.Toast(title=f"{_('Error')}: {e}", timeout=2))
            return
        config.update_device(self.cam.key, controls={c.key: value})
        self._refresh_sensitivity()

    def _refresh_sensitivity(self) -> None:
        """Auto modes switch other controls on/off (e.g. autofocus -> manual focus)."""
        for c, row in self.rows.values():
            try:
                self.cam.refresh_flags(c)
            except OSError:
                continue
            row.set_sensitive(not c.inactive)

    def _reset(self, _btn) -> None:
        self._updating = True
        try:
            ordered = sorted(self.rows.values(), key=lambda cr: 0 if "auto" in cr[0].key else 1)
            for c, _row in ordered:
                try:
                    self.cam.set(c.id, c.default)
                except OSError:
                    pass
            config.update_device(self.cam.key, controls=None)
        finally:
            self._updating = False
        self.build()
        self.toasts.add_toast(Adw.Toast(title=_("Reset to defaults"), timeout=2))
