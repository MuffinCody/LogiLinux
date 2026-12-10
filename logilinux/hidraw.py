"""Low level access to Linux hidraw nodes.

Only the standard library is used: device discovery goes through sysfs and
I/O goes straight to /dev/hidrawN.
"""
from __future__ import annotations

import glob
import os
import select
from dataclasses import dataclass

LOGITECH_VID = 0x046D
SYSFS_HIDRAW = "/sys/class/hidraw"

# kernel drivers we care about
DRV_DJ_RECEIVER = "logitech-djreceiver"
DRV_HIDPP_DEVICE = "logitech-hidpp-device"


def _read_text(path: str) -> str:
    try:
        with open(path, "r", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _read_bytes(path: str) -> bytes:
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


def parse_report_descriptor(data: bytes) -> tuple[frozenset[int], bool]:
    """Return (report ids, uses a vendor usage page) of a HID report descriptor."""
    ids: set[int] = set()
    vendor = False
    i = 0
    while i < len(data):
        prefix = data[i]
        if prefix == 0xFE:  # long item: FE <size> <tag> <data...>
            if i + 1 >= len(data):
                break
            i += 3 + data[i + 1]
            continue
        size = (0, 1, 2, 4)[prefix & 0x03]
        value = int.from_bytes(data[i + 1:i + 1 + size], "little")
        tag = prefix & 0xFC
        if tag == 0x04 and size >= 2 and value >= 0xFF00:  # Usage Page (vendor)
            vendor = True
        elif tag == 0x84:  # Report ID
            ids.add(value)
        i += 1 + size
    return frozenset(ids), vendor


@dataclass(frozen=True)
class HidrawNode:
    path: str          # /dev/hidrawN
    sysdev: str        # sysfs directory of the HID device
    bus: int           # 0x03 USB, 0x05 Bluetooth
    vid: int
    pid: int
    name: str
    driver: str
    phys: str
    uniq: str
    report_ids: frozenset
    vendor_page: bool

    @property
    def is_hidpp(self) -> bool:
        if self.driver == DRV_HIDPP_DEVICE:
            return True
        return self.vendor_page and bool(self.report_ids & {0x10, 0x11})

    @property
    def is_dj_receiver(self) -> bool:
        return self.driver == DRV_DJ_RECEIVER

    @property
    def is_dj_child(self) -> bool:
        """A device paired to a receiver, exposed by the kernel as its own node."""
        return self.driver == DRV_HIDPP_DEVICE and self.bus == 0x03 and ":" in self.phys.rsplit("/", 1)[-1]

    @property
    def accessible(self) -> bool:
        return os.access(self.path, os.R_OK | os.W_OK)

    @property
    def usb_parent(self) -> str | None:
        """sysfs path of the USB device the node belongs to (None for Bluetooth)."""
        p = self.sysdev
        while p and p != "/":
            if os.path.exists(os.path.join(p, "idVendor")):
                return p
            p = os.path.dirname(p)
        return None


def enumerate_nodes(vendor: int | None = LOGITECH_VID) -> list[HidrawNode]:
    nodes = []
    paths = glob.glob(os.path.join(SYSFS_HIDRAW, "hidraw*"))
    for sys in sorted(paths, key=lambda p: int(p.rsplit("hidraw", 1)[1] or 0)):
        dev = os.path.realpath(os.path.join(sys, "device"))
        uevent = {}
        for line in _read_text(os.path.join(dev, "uevent")).splitlines():
            k, _, v = line.partition("=")
            uevent[k] = v
        try:
            bus, vid, pid = (int(x, 16) for x in uevent.get("HID_ID", "").split(":"))
        except ValueError:
            continue
        if vendor is not None and vid != vendor:
            continue
        drv_link = os.path.join(dev, "driver")
        driver = os.path.basename(os.path.realpath(drv_link)) if os.path.exists(drv_link) else ""
        ids, vendor_page = parse_report_descriptor(_read_bytes(os.path.join(dev, "report_descriptor")))
        nodes.append(HidrawNode(
            path="/dev/" + os.path.basename(sys),
            sysdev=dev,
            bus=bus, vid=vid, pid=pid,
            name=uevent.get("HID_NAME", ""),
            driver=driver,
            phys=uevent.get("HID_PHYS", ""),
            uniq=uevent.get("HID_UNIQ", ""),
            report_ids=ids,
            vendor_page=vendor_page,
        ))
    return nodes


class HidrawChannel:
    """An open hidraw node."""

    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)

    def write(self, data: bytes) -> None:
        os.write(self.fd, data)

    def read(self, timeout: float) -> bytes | None:
        if self.fd < 0:
            raise OSError("channel closed")
        ready, _, _ = select.select([self.fd], [], [], max(0.0, timeout))
        if not ready:
            return None
        try:
            return os.read(self.fd, 64)
        except BlockingIOError:
            return None

    def close(self) -> None:
        if self.fd >= 0:
            try:
                os.close(self.fd)
            finally:
                self.fd = -1
