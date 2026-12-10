"""Device page: performance (DPI, polling rate, onboard profiles), buttons, lighting, info."""
from __future__ import annotations

import copy

from gi.repository import Adw, Gdk, GLib, Gtk

from .. import config
from .. import features as feat
from ..devices import LogiDevice
from ..features import BTN_FUNCTIONS, CONSUMER_KEYS, EFFECTS, MOUSE_BUTTONS, ButtonAction, MODE_HOST, MODE_ONBOARD
from ..hidpp import FeatureError, HidppError
from ..i18n import _
from ..keys import EVDEV_MODIFIERS, EVDEV_TO_HID, describe_key
from .common import battery_icon, battery_text, clamp_page

DPI_PRESETS = [400, 800, 1200, 1600, 3200]
BUTTON_NAMES = ["Left button", "Right button", "Middle button / wheel", "Back button", "Forward button"]


def button_name(i: int) -> str:
    return _(BUTTON_NAMES[i]) if i < len(BUTTON_NAMES) else _("Button %d") % (i + 1)


def describe_action(a: ButtonAction) -> str:
    if a.kind == "default":
        return _("Default")
    if a.kind == "mouse":
        return _(MOUSE_BUTTONS.get(a.value, f"Mouse 0x{a.value:04X}"))
    if a.kind == "key":
        return describe_key(a.value, a.modifiers)
    if a.kind == "consumer":
        return _(CONSUMER_KEYS.get(a.value, f"Media 0x{a.value:04X}"))
    if a.kind == "function":
        return _("Disabled") if a.value == 0 else _(BTN_FUNCTIONS.get(a.value, f"Function {a.value}"))
    if a.kind == "macro":
        return _("Macro")
    return f"0x{a.value:08X}"


# ---------------------------------------------------------------------------
# dialogs
# ---------------------------------------------------------------------------
class KeyCaptureDialog(Adw.Dialog):
    def __init__(self, on_done):
        super().__init__(title=_("Record keystroke…"), content_width=420, content_height=220)
        self.on_done = on_done
        self.mods = 0
        self.held: set[int] = set()
        self.label = Gtk.Label(label=_("Press a key or key combination"), wrap=True)
        self.label.add_css_class("title-2")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER,
                      margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)
        box.append(self.label)
        tv = Adw.ToolbarView(content=box)
        tv.add_top_bar(Adw.HeaderBar())
        self.set_child(tv)
        ctl = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        ctl.connect("key-pressed", self._pressed)
        ctl.connect("key-released", self._released)
        self.add_controller(ctl)

    def _pressed(self, _ctl, keyval, keycode, _state):
        code = keycode - 8
        if code == 1 and not self.mods:   # Escape alone cancels
            return False
        if code in EVDEV_MODIFIERS:
            self.held.add(code)
            self.mods |= EVDEV_MODIFIERS[code]
            self.label.set_label(describe_key(0, self.mods) + " + …")
            return True
        usage = EVDEV_TO_HID.get(code)
        if usage:
            self.on_done(ButtonAction("key", usage, self.mods))
            self.close()
        return True

    def _released(self, _ctl, keyval, keycode, _state):
        code = keycode - 8
        if code in self.held:
            self.held.discard(code)
            if not self.held and self.mods:   # a modifier on its own
                self.on_done(ButtonAction("key", 0, self.mods))
                self.close()


class ActionDialog(Adw.Dialog):
    def __init__(self, title: str, current: ButtonAction, on_done):
        super().__init__(title=_("Assign action"), content_width=460, content_height=640)
        self.on_done = on_done
        page = Adw.PreferencesPage()
        header = Adw.PreferencesGroup(title=title, description=_("Assign action") + ": " + describe_action(current))
        page.add(header)

        def group(name, items):
            g = Adw.PreferencesGroup(title=name)
            for label, action in items:
                row = Adw.ActionRow(title=label, activatable=True)
                if action == current:
                    row.add_suffix(Gtk.Image(icon_name="object-select-symbolic"))
                row.connect("activated", lambda _r, a=action: self._pick(a))
                g.add(row)
            page.add(g)

        group(_("Mouse"), [(_(n), ButtonAction("mouse", v)) for v, n in MOUSE_BUTTONS.items()]
              + [(_("Scroll up"), ButtonAction("function", 0x11)), (_("Scroll down"), ButtonAction("function", 0x10)),
                 (_("Tilt left"), ButtonAction("function", 0x01)), (_("Tilt right"), ButtonAction("function", 0x02))])
        group(_("DPI & profiles"), [(_(BTN_FUNCTIONS[f]), ButtonAction("function", f))
                                    for f in (0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C)])
        group(_("Media"), [(_(n), ButtonAction("consumer", v)) for v, n in CONSUMER_KEYS.items()])

        kb = Adw.PreferencesGroup(title=_("Keyboard"))
        rec = Adw.ActionRow(title=_("Record keystroke…"), activatable=True)
        if current.kind == "key":
            rec.set_subtitle(describe_action(current))
        rec.add_suffix(Gtk.Image(icon_name="input-keyboard-symbolic"))
        rec.connect("activated", self._record)
        kb.add(rec)
        page.add(kb)
        group(_("Other"), [(_("Default"), ButtonAction("default")), (_("Disabled"), ButtonAction("function", 0))])

        tv = Adw.ToolbarView(content=page)
        tv.add_top_bar(Adw.HeaderBar())
        self.set_child(tv)

    def _pick(self, action):
        self.on_done(action)
        self.close()

    def _record(self, _row):
        KeyCaptureDialog(self._pick).present(self)


# ---------------------------------------------------------------------------
# the device view
# ---------------------------------------------------------------------------
class DeviceView(Adw.Bin):
    def __init__(self, window, dev: LogiDevice):
        super().__init__()
        self.win = window
        self.dev = dev
        self.state: dict = {}
        self.profile: feat.Profile | None = None     # profile being edited (copy)
        self._dpi_timer = 0
        self._light_timers: dict[int, int] = {}
        self._building = False

        self.toasts = Adw.ToastOverlay()
        self.stack = Adw.ViewStack(vexpand=True)
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        self.header = Adw.HeaderBar(title_widget=switcher)
        self.bottom_switcher = Adw.ViewSwitcherBar(stack=self.stack)

        self.banner = Adw.Banner(title=_("Unsaved changes"), button_label=_("Save to device"))
        self.banner.connect("button-clicked", lambda *_: self._save_profile())

        self.hero = self._build_hero()
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.banner)
        content.append(self.hero)
        content.append(self.stack)
        self.toasts.set_child(content)

        tv = Adw.ToolbarView(content=self.toasts)
        tv.add_top_bar(self.header)
        tv.add_bottom_bar(self.bottom_switcher)
        self.set_child(tv)

        spinner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=12)
        spinner.append(Adw.Spinner(width_request=48, height_request=48))
        spinner.append(Gtk.Label(label=_("Loading…")))
        self.stack.add_named(spinner, "loading")
        self.reload()

    # -- helpers -------------------------------------------------------------------
    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=text, timeout=2))

    def fail(self, e: Exception) -> None:
        if isinstance(e, FeatureError) and e.code in (5, 9) and self.state.get("mode") == MODE_ONBOARD:
            self.toast(_("The device rejected this setting in onboard mode. Switch to software mode to change it live."))
        else:
            self.toast(f"{_('Error')}: {e}")

    def run(self, fn, done=None):
        self.win.worker.run(fn, done, self.fail)

    # -- hero ---------------------------------------------------------------------
    def _build_hero(self) -> Gtk.Widget:
        box = Gtk.Box(spacing=18, margin_top=18, margin_bottom=6, margin_start=24, margin_end=24)
        box.add_css_class("hero")
        icon = Gtk.Image(icon_name=self.dev.icon, pixel_size=72)
        icon.add_css_class("hero-icon")
        box.append(icon)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER, hexpand=True)
        title = Gtk.Label(label=self.dev.name, xalign=0)
        title.add_css_class("title-1")
        sub = Gtk.Label(label=f"{_(self.dev.kind).capitalize()} · {_(self.dev.connection)}", xalign=0)
        sub.add_css_class("dim-label")
        text.append(title)
        text.append(sub)
        box.append(text)
        self.batt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER,
                                visible=False, width_request=160)
        row = Gtk.Box(spacing=6)
        self.batt_icon = Gtk.Image()
        self.batt_label = Gtk.Label(xalign=0)
        row.append(self.batt_icon)
        row.append(self.batt_label)
        self.batt_bar = Gtk.LevelBar(min_value=0, max_value=100)
        self.batt_bar.add_offset_value("low", 20)
        self.batt_bar.add_offset_value("high", 50)
        self.batt_bar.add_offset_value("full", 100)
        self.batt_box.append(row)
        self.batt_box.append(self.batt_bar)
        box.append(self.batt_box)
        return box

    def update_battery(self, b) -> None:
        if not b:
            return
        self.batt_box.set_visible(True)
        self.batt_icon.set_from_icon_name(battery_icon(b.level, b.charging))
        self.batt_label.set_label(battery_text(b))
        self.batt_bar.set_value(b.level or 0)

    def refresh_battery(self) -> None:
        if self.dev.has_battery:
            self.win.worker.run(self.dev.battery, self.update_battery)

    # -- loading ------------------------------------------------------------------
    def _load(self) -> dict:
        d = self.dev
        s: dict = {"errors": []}

        def guard(name, fn):
            try:
                s[name] = fn()
            except (HidppError, ValueError, IndexError) as e:
                s["errors"].append(f"{name}: {e}")

        if d.has_battery:
            guard("battery", d.battery)
        if d.has_onboard:
            def onboard():
                ob = d.onboard()
                s["mode"] = ob.get_mode()
                profiles = ob.load()
                s["active"] = ob.get_active()
                try:
                    s["dpi_index"] = ob.get_dpi_index()
                except HidppError:
                    pass
                return ob
            guard("onboard", onboard)
            if "onboard" in s:
                s["profiles"] = [copy.deepcopy(p) for p in s["onboard"].profiles]
        if d.has_dpi:
            def dpi():
                obj = d.dpi()
                s["dpi_value"] = obj.get()
                return obj
            guard("dpi", dpi)
        if d.has_report_rate:
            def rate():
                obj = d.report_rate()
                s["rate_value"] = obj.get()
                return obj
            guard("rate", rate)
        if d.has_lighting:
            guard("lighting", d.lighting)
        if feat.Sidetone.supported(d.hidpp):
            def sidetone():
                obj = feat.Sidetone(d.hidpp)
                s["sidetone_value"] = obj.get()
                return obj
            guard("sidetone", sidetone)
        if feat.Equalizer.supported(d.hidpp):
            def equalizer():
                obj = feat.Equalizer(d.hidpp)
                s["eq_gains"] = obj.get()
                return obj
            guard("equalizer", equalizer)
        return s

    def reload(self) -> None:
        self.stack.set_visible_child_name("loading")
        self.run(self._load, self._loaded)

    def _loaded(self, s: dict) -> None:
        self.state = s
        for e in s["errors"]:
            print("load:", e)
        self.update_battery(s.get("battery"))
        visible = self.stack.get_visible_child_name()
        for name in ("performance", "audio", "buttons", "lighting", "info"):
            old = self.stack.get_child_by_name(name)
            if old:
                self.stack.remove(old)
        self.profile = None
        if s.get("profiles"):
            active = s.get("active")
            self.profile = copy.deepcopy(next((p for p in s["profiles"] if p.sector == active), s["profiles"][0]))
        self.banner.set_revealed(False)

        if "dpi" in s or "rate" in s or "onboard" in s:
            self.stack.add_titled_with_icon(self._performance_page(), "performance", _("Performance"),
                                            "speedometer-symbolic")
        if "sidetone" in s or "equalizer" in s:
            self.stack.add_titled_with_icon(self._audio_page(), "audio", _("Audio"), "audio-headset-symbolic")
        if self.profile and s["onboard"].button_count:
            self.stack.add_titled_with_icon(self._buttons_page(), "buttons", _("Buttons"), "input-mouse-symbolic")
        if "lighting" in s and s["lighting"].zones:
            self.stack.add_titled_with_icon(self._lighting_page(), "lighting", _("Lighting"),
                                            "display-brightness-symbolic")
        self.stack.add_titled_with_icon(self._info_page(), "info", _("Info"), "help-about-symbolic")
        target = visible if visible and visible != "loading" and self.stack.get_child_by_name(visible) else None
        first = next((n for n in ("performance", "audio") if self.stack.get_child_by_name(n)), "info")
        self.stack.set_visible_child_name(target or first)

    # -- performance --------------------------------------------------------------
    def _performance_page(self) -> Gtk.Widget:
        s = self.state
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        onboard_mode = "onboard" in s and s.get("mode") == MODE_ONBOARD

        if "onboard" in s:
            g = Adw.PreferencesGroup(title=_("Mode"))
            sw = Adw.SwitchRow(title=_("Onboard memory"), active=onboard_mode)
            sw.set_subtitle(_("Settings are stored in the device and work everywhere, even without LogiLinux.")
                            if onboard_mode else _("Software mode: LogiLinux sets DPI and polling rate while it runs."))
            sw.connect("notify::active", self._on_mode)
            g.add(sw)
            page.append(g)

        if onboard_mode and self.profile:
            page.append(self._profile_editor())
        else:
            if "dpi" in s:
                page.append(self._host_dpi())
            if "rate" in s:
                page.append(self._host_rate())
        return clamp_page(page)

    def _on_mode(self, row, _pspec):
        mode = MODE_ONBOARD if row.get_active() else MODE_HOST
        ob = self.state["onboard"]

        def work():
            ob.set_mode(mode)
            config.update_device(self.dev.key, onboard_mode="onboard" if mode == MODE_ONBOARD else "host")
        self.run(work, lambda _r: self.reload())

    def _host_dpi(self) -> Gtk.Widget:
        dpi: feat.Dpi = self.state["dpi"]
        g = Adw.PreferencesGroup(title=_("Sensitivity"))
        row = Adw.SpinRow.new_with_range(dpi.minimum, dpi.maximum, dpi.step)
        row.set_title(_("DPI"))
        row.set_value(self.state.get("dpi_value", dpi.minimum))
        row.connect("notify::value", self._on_host_dpi)
        g.add(row)
        presets = Gtk.Box(spacing=6, homogeneous=True, margin_top=12)
        for v in DPI_PRESETS:
            if dpi.minimum <= v <= dpi.maximum:
                b = Gtk.Button(label=str(v))
                b.add_css_class("pill")
                b.connect("clicked", lambda _b, v=v: row.set_value(v))
                presets.append(b)
        g.add(presets)
        return g

    def _on_host_dpi(self, row, _pspec):
        if self._dpi_timer:
            GLib.source_remove(self._dpi_timer)
        value = int(row.get_value())

        def fire():
            self._dpi_timer = 0
            dpi = self.state["dpi"]

            def work():
                v = dpi.set(value)
                config.update_device(self.dev.key, dpi=v)
                return v
            self.run(work, lambda v: self.toast(f"{_('Applied')}: {v} DPI"))
            return GLib.SOURCE_REMOVE
        self._dpi_timer = GLib.timeout_add(350, fire)

    def _host_rate(self) -> Gtk.Widget:
        rr: feat.ReportRate = self.state["rate"]
        g = Adw.PreferencesGroup()
        labels = [f"{hz} Hz" for hz, _raw in rr.choices]
        row = Adw.ComboRow(title=_("Polling rate"), model=Gtk.StringList.new(labels))
        current = self.state.get("rate_value")
        for i, (hz, _raw) in enumerate(rr.choices):
            if hz == current:
                row.set_selected(i)
        row.connect("notify::selected", self._on_host_rate)
        g.add(row)
        return g

    def _on_host_rate(self, row, _pspec):
        rr = self.state["rate"]
        hz = rr.choices[row.get_selected()][0]

        def work():
            rr.set(hz)
            config.update_device(self.dev.key, report_rate=hz)
        self.run(work, lambda _r: self.toast(f"{_('Applied')}: {hz} Hz"))

    # -- onboard profile editor -----------------------------------------------------
    def _mark_dirty(self) -> None:
        if not self._building:
            self.banner.set_revealed(True)

    def _profile_editor(self) -> Gtk.Widget:
        s = self.state
        ob: feat.OnboardProfiles = s["onboard"]
        p = self.profile
        self._building = True
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)

        if not ob.writable:
            ro = Adw.PreferencesGroup()
            ro.add(Adw.ActionRow(title=_("Read-only"), subtitle=_(
                "This device's onboard memory format is not supported for writing yet. Values are shown read-only.")))
            box.append(ro)

        g = Adw.PreferencesGroup(title=_("Profile"))
        # only enabled profiles can be activated
        self._selectable = [q for q in s["profiles"] if q.enabled or q.sector == p.sector]
        names = [f"{q.number}. {q.name or _('Profile')}" for q in self._selectable]
        sel = Adw.ComboRow(title=_("Active profile"), model=Gtk.StringList.new(names))
        sel.set_selected(next((i for i, q in enumerate(self._selectable) if q.sector == p.sector), 0))
        sel.connect("notify::selected", self._on_select_profile)
        g.add(sel)
        if p.has_name:
            name = Adw.EntryRow(title=_("Profile name"), text=p.name, sensitive=ob.writable)
            name.connect("changed", lambda e: (setattr(p, "name", e.get_text()), self._mark_dirty()))
            g.add(name)
        box.append(g)

        g = Adw.PreferencesGroup(title=_("DPI levels"),
                                 description=_("Up to five levels, switched with the DPI button. 0 disables a level."))
        dpi = s.get("dpi")
        lo, hi, step = (dpi.minimum, dpi.maximum, dpi.step) if dpi else (100, 32000, 50)
        step = max(step, 50) if hi > 10000 else step   # 1-DPI steps make the +/- buttons useless
        levels = p.dpi_levels
        for i in range(5):
            row = Adw.SpinRow.new_with_range(0, hi, step)
            row.set_title(_("Level %d") % (i + 1))
            v = levels[i]
            row.set_value(0 if v in (0, 0xFFFF) else v)
            row.set_sensitive(ob.writable)
            row.connect("notify::value", self._on_level, i, lo)
            g.add(row)

        active_levels = [(i, v) for i, v in enumerate(levels) if v not in (0, 0xFFFF)]
        if "dpi_index" in s and active_levels:
            cur = Adw.ComboRow(title=_("Active DPI level"), subtitle=_("Takes effect immediately."),
                               model=Gtk.StringList.new([f"{_('Level %d') % (i + 1)} · {v} DPI" for i, v in active_levels]))
            cur.set_selected(next((n for n, (i, _v) in enumerate(active_levels) if i == s["dpi_index"]), 0))
            cur.connect("notify::selected", lambda r, _p: self._on_dpi_index(active_levels[r.get_selected()][0]))
            g.add(cur)
        level_names = Gtk.StringList.new([_("Level %d") % (i + 1) for i in range(5)])
        if p.has_default_dpi:
            dflt = Adw.ComboRow(title=_("Default level"), model=level_names, sensitive=ob.writable)
            dflt.set_selected(min(p.default_dpi_index, 4))
            dflt.connect("notify::selected", lambda r, _p: (setattr(p, "default_dpi_index", r.get_selected()),
                                                             self._mark_dirty()))
            g.add(dflt)
            shift = Adw.ComboRow(title=_("DPI shift (sniper) level"), model=level_names, sensitive=ob.writable)
            shift.set_selected(min(p.shift_dpi_index, 4))
            shift.connect("notify::selected", lambda r, _p: (setattr(p, "shift_dpi_index", r.get_selected()),
                                                              self._mark_dirty()))
            g.add(shift)
        box.append(g)

        g = Adw.PreferencesGroup()
        device_rates = [hz for hz, _raw in s["rate"].choices] if "rate" in s else None
        rates = p.rate_choices(device_rates)
        current = p.report_rate_hz
        if current not in rates:
            rates.append(current)
        labels = [f"{hz} Hz" if hz else "?" for hz in rates]
        rate = Adw.ComboRow(title=_("Polling rate"), model=Gtk.StringList.new(labels), sensitive=ob.writable)
        rate.set_selected(rates.index(current))

        def on_rate(r, _p):
            hz = rates[r.get_selected()]
            if hz:
                p.report_rate_hz = hz
                self._mark_dirty()
        rate.connect("notify::selected", on_rate)
        g.add(rate)
        box.append(g)

        if ob.writable:
            actions = Gtk.Box(spacing=12, halign=Gtk.Align.END)
            discard = Gtk.Button(label=_("Discard changes"))
            discard.connect("clicked", lambda _b: self.reload())
            save = Gtk.Button(label=_("Save to device"))
            save.add_css_class("suggested-action")
            save.add_css_class("pill")
            save.connect("clicked", lambda _b: self._save_profile())
            actions.append(discard)
            actions.append(save)
            box.append(actions)
        self._building = False
        return box

    def _on_level(self, row, _pspec, i, lo):
        v = int(row.get_value())
        if 0 < v < lo:
            row.set_value(lo)
            return
        levels = self.profile.dpi_levels
        levels[i] = v
        self.profile.dpi_levels = levels
        self._mark_dirty()

    def _on_select_profile(self, row, _pspec):
        if self._building:
            return
        target = self._selectable[row.get_selected()]
        ob = self.state["onboard"]
        self.run(lambda: ob.set_active(target.sector), lambda _r: self.reload())

    def _on_dpi_index(self, index: int) -> None:
        if self._building:
            return
        ob = self.state["onboard"]
        self.state["dpi_index"] = index
        self.run(lambda: ob.set_dpi_index(index), lambda _r: self.toast(_("Applied")))

    def _save_profile(self) -> None:
        ob = self.state["onboard"]
        edited = self.profile
        original = next(q for q in ob.profiles if q.number == edited.number)

        def work():
            original.raw[:] = edited.raw
            ob.save(original)
        self.run(work, lambda _r: (self.toast(_("Saved to onboard memory")), self.reload()))

    # -- buttons -----------------------------------------------------------------
    def _buttons_page(self) -> Gtk.Widget:
        ob: feat.OnboardProfiles = self.state["onboard"]
        p = self.profile
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        editable = ob.writable and self.state.get("mode") == MODE_ONBOARD
        if not editable:
            g = Adw.PreferencesGroup()
            g.add(Adw.ActionRow(title=_("Read-only"), subtitle=_(
                "Button assignments are stored in onboard memory. Turn on onboard memory on the Performance page to edit them.")
                if ob.writable else _("This device's onboard memory format is not supported for writing yet. Values are shown read-only.")))
            box.append(g)

        def add_group(title, desc, count, get, setter):
            g = Adw.PreferencesGroup(title=title, description=desc)
            for i in range(count):
                row = Adw.ActionRow(title=button_name(i))
                btn = Gtk.Button(label=describe_action(get(i)), valign=Gtk.Align.CENTER, sensitive=editable)
                btn.add_css_class("flat")
                btn.connect("clicked", self._on_button, i, get, setter)
                row.add_suffix(btn)
                row.set_activatable_widget(btn)
                g.add(row)
            box.append(g)

        add_group(_("Button assignments"), _("Assignments are stored in the active onboard profile."),
                  ob.button_count, p.button, p.set_button)
        if ob.gshift_count:
            add_group(_("G-Shift layer"), _("Actions while the G-Shift button is held."),
                      ob.gshift_count, p.gshift_button, p.set_gshift_button)
        return clamp_page(box)

    def _on_button(self, btn, i, get, setter):
        def done(action):
            setter(i, action)
            btn.set_label(describe_action(action))
            self._mark_dirty()
        ActionDialog(button_name(i), get(i), done).present(self.win)

    # -- lighting ------------------------------------------------------------------
    def _lighting_page(self) -> Gtk.Widget:
        light: feat.Lighting = self.state["lighting"]
        saved = config.device_settings(self.dev.key).get("lighting", {})
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        for zone in light.zones:
            z = saved.get(str(zone.index), {})
            g = Adw.PreferencesGroup(title=_(zone.location))
            effects = [eid for _idx, eid in zone.effects]
            labels = [_(EFFECTS.get(e, f"Effect {e:#x}")) for e in effects]
            eff = Adw.ComboRow(title=_("Effect"), model=Gtk.StringList.new(labels))
            if z.get("effect") in effects:
                eff.set_selected(effects.index(z["effect"]))
            g.add(eff)
            color_btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
            rgba = Gdk.RGBA()
            r, gg, b = z.get("color", (0, 184, 252))
            rgba.parse(f"rgb({r},{gg},{b})")
            color_btn.set_rgba(rgba)
            crow = Adw.ActionRow(title=_("Color"))
            crow.add_suffix(color_btn)
            g.add(crow)
            speed = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1000, 20000, 500)
            speed.set_inverted(True)
            speed.set_hexpand(True)
            speed.set_value(z.get("period", 5000))
            srow = Adw.ActionRow(title=_("Speed"))
            srow.add_suffix(speed)
            g.add(srow)
            bright = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
            bright.set_hexpand(True)
            bright.set_value(z.get("brightness", 100))
            brow = Adw.ActionRow(title=_("Brightness"))
            brow.add_suffix(bright)
            g.add(brow)

            widgets = (eff, color_btn, speed, bright, effects)
            eff.connect("notify::selected", lambda *_a, zone=zone, w=widgets: self._on_light(zone, w))
            color_btn.connect("notify::rgba", lambda *_a, zone=zone, w=widgets: self._on_light(zone, w))
            speed.connect("value-changed", lambda *_a, zone=zone, w=widgets: self._on_light(zone, w))
            bright.connect("value-changed", lambda *_a, zone=zone, w=widgets: self._on_light(zone, w))
            box.append(g)
        return clamp_page(box)

    def _on_light(self, zone, widgets):
        eff, color_btn, speed, bright, effects = widgets
        old = self._light_timers.pop(zone.index, 0)
        if old:
            GLib.source_remove(old)
        c = color_btn.get_rgba()
        values = {"effect": effects[eff.get_selected()],
                  "color": [round(c.red * 255), round(c.green * 255), round(c.blue * 255)],
                  "period": int(speed.get_value()), "brightness": int(bright.get_value())}
        light = self.state["lighting"]

        def fire():
            self._light_timers.pop(zone.index, None)

            def work():
                light.take_control()
                light.set_effect(zone, values["effect"], tuple(values["color"]), values["period"], values["brightness"])
                config.update_device(self.dev.key, lighting={str(zone.index): values})
            self.run(work)
            return GLib.SOURCE_REMOVE
        self._light_timers[zone.index] = GLib.timeout_add(250, fire)

    # -- audio (headsets) -----------------------------------------------------------
    def _audio_page(self) -> Gtk.Widget:
        s = self.state
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self._audio_timers: dict[str, int] = {}

        if "equalizer" in s:
            eq: feat.Equalizer = s["equalizer"]
            g = Adw.PreferencesGroup(title=_("Equalizer"),
                                     description=_("Applied directly in the headset."))
            presets = list(feat.EQ_PRESETS)
            dd = Gtk.DropDown(model=Gtk.StringList.new([_(n) for n in presets]), valign=Gtk.Align.CENTER)
            current = s.get("eq_gains", [0] * eq.count)
            match = next((i for i, n in enumerate(presets) if eq.preset(n) == current), None)
            if match is None:
                dd.set_model(Gtk.StringList.new([_(n) for n in presets] + [_("Custom")]))
                dd.set_selected(len(presets))
            else:
                dd.set_selected(match)
            g.set_header_suffix(dd)

            bands = Gtk.Box(spacing=6, homogeneous=True, margin_top=12, margin_bottom=12,
                            margin_start=12, margin_end=12, css_classes=["eq-bands"])
            sliders = []
            for i, hz in enumerate(eq.frequencies):
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                value = Gtk.Label(label=f"{current[i]:+d} dB", css_classes=["caption", "numeric"])
                sc = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, eq.db_min, eq.db_max, 1)
                sc.set_inverted(True)
                sc.set_draw_value(False)
                sc.set_value(current[i])
                sc.set_size_request(-1, 200)
                sc.add_mark(0, Gtk.PositionType.RIGHT, None)
                sc.set_halign(Gtk.Align.CENTER)
                col.append(value)
                col.append(sc)
                col.append(Gtk.Label(label=eq.label(hz), css_classes=["caption", "dim-label"]))
                bands.append(col)
                sliders.append((sc, value))
            frame = Gtk.Frame(child=bands, css_classes=["card"])
            g.add(frame)
            box.append(g)
            self._eq_ui = (eq, sliders, dd, presets)
            self._eq_setting = False

            def on_slider(_sc, i):
                sc, value = sliders[i]
                value.set_label(f"{int(sc.get_value()):+d} dB")
                if self._eq_setting:
                    return
                n = dd.get_model().get_n_items()
                if n == len(presets):
                    dd.set_model(Gtk.StringList.new([_(p) for p in presets] + [_("Custom")]))
                self._eq_setting = True
                dd.set_selected(len(presets))
                self._eq_setting = False
                self._apply_eq()
            for i, (sc, _v) in enumerate(sliders):
                sc.connect("value-changed", on_slider, i)

            def on_preset(d, _p):
                idx = d.get_selected()
                if self._eq_setting or idx >= len(presets):
                    return
                self._eq_setting = True
                for (sc, _v), gain in zip(sliders, eq.preset(presets[idx])):
                    sc.set_value(gain)
                self._eq_setting = False
                self._apply_eq()
            dd.connect("notify::selected", on_preset)

        if "sidetone" in s:
            g = Adw.PreferencesGroup(title=_("Microphone"))
            row = Adw.ActionRow(title=_("Sidetone"), subtitle=_("Hear your own voice in the headset."))
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            sc.set_value(s.get("sidetone_value", 0))
            sc.set_hexpand(True)
            sc.set_size_request(240, -1)
            sc.set_draw_value(True)
            sc.set_value_pos(Gtk.PositionType.LEFT)
            sc.set_digits(0)
            sc.connect("value-changed", lambda w: self._debounce_audio("sidetone", lambda: self._set_sidetone(int(w.get_value()))))
            row.add_suffix(sc)
            g.add(row)
            box.append(g)
        return clamp_page(box)

    def _debounce_audio(self, key: str, fn) -> None:
        old = self._audio_timers.pop(key, 0)
        if old:
            GLib.source_remove(old)

        def fire():
            self._audio_timers.pop(key, None)
            fn()
            return GLib.SOURCE_REMOVE
        self._audio_timers[key] = GLib.timeout_add(200, fire)

    def _apply_eq(self) -> None:
        eq, sliders, _dd, _presets = self._eq_ui
        gains = [int(sc.get_value()) for sc, _v in sliders]

        def work():
            eq.set(gains)
            config.update_device(self.dev.key, equalizer=gains)
        self._debounce_audio("eq", lambda: self.run(work))

    def _set_sidetone(self, level: int) -> None:
        sidetone = self.state["sidetone"]

        def work():
            sidetone.set(level)
            config.update_device(self.dev.key, sidetone=level)
        self.run(work)

    # -- info ---------------------------------------------------------------------
    def _info_page(self) -> Gtk.Widget:
        d = self.dev
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        g = Adw.PreferencesGroup(title=_("Device"))

        def row(title, value):
            r = Adw.ActionRow(title=title, subtitle=value or "—", subtitle_selectable=True)
            r.add_css_class("property")
            g.add(r)

        row(_("Name"), d.name)
        row(_("Type"), _(d.kind))
        row(_("Connection"), f"{_(d.connection)} ({d.node.path})")
        row(_("Product ID"), f"046D:{d.wpid:04X}")
        row(_("Model ID"), ", ".join(d.info.model_ids))
        row(_("Serial number"), d.serial)
        if d.hidpp.protocol:
            row(_("Protocol"), "HID++ %d.%d" % d.hidpp.protocol)
        for fw in d.info.firmware:
            kind, _sep, ver = fw.partition(": ")
            row(_(kind), ver)
        box.append(g)

        g2 = Adw.PreferencesGroup()
        exp = Adw.ExpanderRow(title=_("Supported features"), subtitle=str(len(d.hidpp.features)))
        for fid, (idx, ftype, ver) in sorted(d.hidpp.features.items(), key=lambda x: x[1][0]):
            exp.add_row(Adw.ActionRow(title=feat.feature_name(fid), subtitle=f"0x{fid:04X} · v{ver} · #{idx}"))
        g2.add(exp)
        box.append(g2)
        return clamp_page(box)
