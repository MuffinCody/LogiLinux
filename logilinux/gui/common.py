"""Shared GUI helpers."""
from __future__ import annotations

import os
import queue
import threading
import traceback

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from ..hidpp import HidppError  # noqa: E402
from ..i18n import _  # noqa: E402


class Worker:
    """Runs all device I/O on one background thread, results go back to the UI thread."""

    def __init__(self):
        self.jobs: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._loop, name="logilinux-io", daemon=True)
        self.thread.start()

    def _loop(self):
        while True:
            fn, done, fail = self.jobs.get()
            if fn is None:
                return
            try:
                result = fn()
            except Exception as e:  # noqa: BLE001
                if not isinstance(e, HidppError):   # device errors are shown in the UI instead
                    traceback.print_exc()
                if fail:
                    GLib.idle_add(_call, fail, e)
                continue
            if done:
                GLib.idle_add(_call, done, result)

    def run(self, fn, done=None, fail=None) -> None:
        self.jobs.put((fn, done, fail))

    def stop(self) -> None:
        self.jobs.put((None, None, None))


def _call(fn, arg):
    fn(arg)
    return GLib.SOURCE_REMOVE


def load_css() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_path(os.path.join(os.path.dirname(__file__), "style.css"))
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def battery_icon(level: int | None, charging: bool) -> str:
    if level is None:
        return "battery-missing-symbolic"
    step = min(100, max(0, round(level / 10) * 10))
    return f"battery-level-{step}{'-charging' if charging else ''}-symbolic"


def battery_text(b) -> str:
    if b is None:
        return ""
    level = f"{b.level} %" if b.level is not None else "?"
    if not b.exact:
        level = "≈ " + level
    return f"{level} · {_(b.status)}"


def section_label(text: str) -> Gtk.Label:
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.add_css_class("heading")
    return lbl


def clamp_page(child: Gtk.Widget) -> Gtk.ScrolledWindow:
    clamp = Adw.Clamp(maximum_size=820, child=child)
    clamp.set_margin_top(18)
    clamp.set_margin_bottom(24)
    clamp.set_margin_start(12)
    clamp.set_margin_end(12)
    return Gtk.ScrolledWindow(child=clamp, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
