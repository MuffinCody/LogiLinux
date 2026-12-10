"""Background service: re-applies saved settings whenever a device (re)connects.

Devices in onboard mode keep their settings themselves; this matters for
host-mode settings (DPI, polling rate, lighting) and for webcams, which forget
everything when they are unplugged.
"""
from __future__ import annotations

import logging
import signal
import time

from . import config
from . import features as feat
from .devices import DeviceManager, LogiDevice
from .features import MODE_HOST, MODE_ONBOARD
from .hidpp import HidppError
from .webcam import Webcam, find_webcams

log = logging.getLogger("logilinux.daemon")


def apply_device(dev: LogiDevice) -> list[str]:
    """Apply a device's saved settings. Returns what was applied."""
    s = config.device_settings(dev.key)
    done = []
    if not s:
        return done
    try:
        if "onboard_mode" in s and dev.has_onboard:
            mode = MODE_HOST if s["onboard_mode"] == "host" else MODE_ONBOARD
            ob = dev.onboard()
            if ob.get_mode() != mode:
                ob.set_mode(mode)
                done.append(f"mode={s['onboard_mode']}")
        host = s.get("onboard_mode") == "host" or not dev.has_onboard
        if host and "dpi" in s and dev.has_dpi:
            dev.dpi().set(int(s["dpi"]))
            done.append(f"dpi={s['dpi']}")
        if host and "report_rate" in s and dev.has_report_rate:
            dev.report_rate().set(int(s["report_rate"]))
            done.append(f"rate={s['report_rate']}")
        if "lighting" in s and dev.has_lighting:
            light = dev.lighting()
            light.take_control()
            for zone in light.zones:
                z = s["lighting"].get(str(zone.index))
                if not z:
                    continue
                light.set_effect(zone, int(z["effect"]), tuple(z.get("color", (0, 255, 255))),
                                 int(z.get("period", 3000)), int(z.get("brightness", 100)))
                done.append(f"light{zone.index}")
        if "sidetone" in s and feat.Sidetone.supported(dev.hidpp):
            feat.Sidetone(dev.hidpp).set(int(s["sidetone"]))
            done.append(f"sidetone={s['sidetone']}")
        if "equalizer" in s and feat.Equalizer.supported(dev.hidpp):
            feat.Equalizer(dev.hidpp).set([int(g) for g in s["equalizer"]])
            done.append("equalizer")
    except (HidppError, ValueError, KeyError) as e:
        log.warning("%s: could not apply settings: %s", dev.name, e)
    return done


def apply_webcam(cam: Webcam) -> list[str]:
    s = config.device_settings(cam.key).get("controls", {})
    done = []
    if not s:
        return done
    try:
        controls = {c.key: c for c in cam.controls()}
    except OSError as e:
        log.warning("%s: %s", cam.name, e)
        return done
    # automatic modes first, so that manual values are accepted afterwards
    order = sorted(s.items(), key=lambda kv: 0 if "auto" in kv[0] else 1)
    for key, value in order:
        ctrl = controls.get(key)
        if ctrl is None:
            continue
        try:
            cam.set(ctrl.id, int(value))
            done.append(key)
        except OSError:
            pass  # inactive controls (e.g. manual focus while autofocus is on)
    return done


def run(interval: float = 2.0) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    stop = False

    def _stop(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    mgr = DeviceManager()
    seen_devices: set[str] = set()
    seen_cams: set[str] = set()
    log.info("LogiLinux daemon started")
    while not stop:
        try:
            current = set()
            for dev in mgr.scan().devices:
                current.add(dev.key)
                if dev.key not in seen_devices:
                    applied = apply_device(dev)
                    log.info("%s connected%s", dev.name, f": applied {', '.join(applied)}" if applied else "")
            seen_devices = current
            cams = set()
            for cam in find_webcams():
                cams.add(cam.path)
                if cam.path not in seen_cams:
                    applied = apply_webcam(cam)
                    log.info("%s connected%s", cam.name, f": applied {', '.join(applied)}" if applied else "")
            seen_cams = cams
        except Exception as e:  # noqa: BLE001 - keep the service alive
            log.warning("scan failed: %s", e)
        for _ in range(int(interval * 10)):
            if stop:
                break
            time.sleep(0.1)
    mgr.close()
    return 0
