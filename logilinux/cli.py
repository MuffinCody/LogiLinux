"""Command line interface: `logilinux <command>`."""
from __future__ import annotations

import argparse
import sys

from . import __version__
from . import features as feat
from .devices import DeviceManager, LogiDevice
from .hidpp import HidppError
from .webcam import find_webcams


def _devices(mgr: DeviceManager) -> list[LogiDevice]:
    res = mgr.scan()
    if res.inaccessible and not res.devices:
        print("No access to Logitech devices. Install the udev rule (see README):", file=sys.stderr)
        print("  sudo install -m 644 data/42-logilinux.rules /etc/udev/rules.d/ && "
              "sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw",
              file=sys.stderr)
    for name in res.offline:
        print(f"(offline: {name})", file=sys.stderr)
    return res.devices


def _pick(devs: list[LogiDevice], sel: str) -> LogiDevice:
    if sel.isdigit() and 1 <= int(sel) <= len(devs):
        return devs[int(sel) - 1]
    for d in devs:
        if sel.lower() in d.name.lower():
            return d
    raise SystemExit(f"device '{sel}' not found")


def cmd_list(args, mgr) -> None:
    devs = _devices(mgr)
    for i, d in enumerate(devs, 1):
        batt = ""
        if d.has_battery:
            try:
                b = d.battery()
                if b:
                    batt = f"  battery {b.level}% ({b.status})"
            except HidppError:
                pass
        print(f"{i}. {d.name} [{d.kind}, {d.connection}, {d.wpid:04X}]{batt}")
    for cam in find_webcams():
        print(f"-  {cam.name} [webcam, {cam.path}]")
    if not devs:
        print("no HID++ devices found")


def cmd_info(args, mgr) -> None:
    d = _pick(_devices(mgr), args.device)
    print(f"Name:       {d.name}")
    print(f"Type:       {d.kind}")
    print(f"Connection: {d.connection} via {d.node.path}")
    print(f"Product id: {d.wpid:04X}   models: {', '.join(d.info.model_ids)}")
    print(f"Serial:     {d.serial}")
    print(f"Protocol:   HID++ {d.hidpp.protocol[0]}.{d.hidpp.protocol[1]}")
    for fw in d.info.firmware:
        print(f"            {fw}")
    if d.has_battery:
        print(f"Battery:    {d.battery()}")
    if d.has_dpi:
        dpi = d.dpi()
        print(f"DPI:        {dpi.get()} (range {dpi.minimum}-{dpi.maximum}, step {dpi.step})")
    if d.has_report_rate:
        rr = d.report_rate()
        print(f"Polling:    {rr.get()} Hz (choices {[c[0] for c in rr.choices]})")
    if d.has_onboard:
        ob = d.onboard()
        print(f"Onboard:    mode={'onboard' if ob.get_mode() == 1 else 'host'} format={ob.profile_format} "
              f"profiles={ob.profile_count} rom={ob.rom_profile_count} buttons={ob.button_count} "
              f"sector={ob.sector_size} active=0x{ob.get_active():04X}")
    print("Features:")
    for fid, (idx, ftype, ver) in sorted(d.hidpp.features.items(), key=lambda x: x[1][0]):
        flags = " hidden" if ftype & 0x40 else ""
        print(f"  [{idx:2d}] 0x{fid:04X} v{ver} {feat.feature_name(fid)}{flags}")


def cmd_dpi(args, mgr) -> None:
    d = _pick(_devices(mgr), args.device)
    dpi = d.dpi()
    if args.value:
        print(f"DPI set to {dpi.set(args.value)}")
    else:
        print(dpi.get())


def cmd_rate(args, mgr) -> None:
    d = _pick(_devices(mgr), args.device)
    rr = d.report_rate()
    if args.hz:
        rr.set(args.hz)
    print(f"{rr.get()} Hz")


def cmd_profiles(args, mgr) -> None:
    d = _pick(_devices(mgr), args.device)
    ob = d.onboard()
    profiles = ob.load()
    active = ob.get_active()
    print(f"format {ob.profile_format}, {'ROM' if ob.from_rom else 'user'} profiles, writable={ob.writable}")
    for p in profiles:
        mark = "*" if p.sector == active else " "
        print(f"{mark} {p.number}. sector 0x{p.sector:04X} '{p.name}' enabled={p.enabled} crc_ok={p.crc_ok}")
        print(f"     rate={p.report_rate_hz}Hz dpi={p.dpi_levels} default#{p.default_dpi_index} shift#{p.shift_dpi_index}")
        for i in range(ob.button_count):
            print(f"     button {i + 1}: {p.button(i)}")
        if args.raw:
            print("     " + p.raw.hex())


def cmd_webcam(args, mgr) -> None:
    for cam in find_webcams():
        print(f"{cam.name} ({cam.path})")
        for c in cam.controls():
            val = cam.get(c.id)
            extra = f" [{c.menu.get(val, val)}]" if c.menu else ""
            print(f"  {c.name}: {val}{extra} (min {c.minimum} max {c.maximum} default {c.default})"
                  f"{' inactive' if c.inactive else ''}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="logilinux", description="Configure Logitech devices on Linux.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("gui", help="start the graphical interface (default)")
    sub.add_parser("daemon", help="apply saved settings whenever devices connect")
    sub.add_parser("list", help="list devices")
    p = sub.add_parser("info", help="show device details and features")
    p.add_argument("device")
    p = sub.add_parser("dpi", help="get or set the DPI")
    p.add_argument("device")
    p.add_argument("value", nargs="?", type=int)
    p = sub.add_parser("rate", help="get or set the polling rate (Hz)")
    p.add_argument("device")
    p.add_argument("hz", nargs="?", type=int)
    p = sub.add_parser("profiles", help="show onboard profiles")
    p.add_argument("device")
    p.add_argument("--raw", action="store_true")
    sub.add_parser("webcam", help="show webcam controls")
    args = ap.parse_args(argv)

    if args.cmd in (None, "gui"):
        from .gui.app import run
        return run()
    if args.cmd == "daemon":
        from .daemon import run as run_daemon
        return run_daemon()

    mgr = DeviceManager()
    try:
        {"list": cmd_list, "info": cmd_info, "dpi": cmd_dpi, "rate": cmd_rate,
         "profiles": cmd_profiles, "webcam": cmd_webcam}[args.cmd](args, mgr)
    except HidppError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    finally:
        mgr.close()
    return 0
