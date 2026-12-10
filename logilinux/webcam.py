"""Logitech webcams: image controls through the V4L2 API (ioctl, no extra tools)."""
from __future__ import annotations

import fcntl
import glob
import os
import struct
from dataclasses import dataclass, field

from .hidraw import LOGITECH_VID


def _iowr(nr: int, size: int) -> int:
    return (3 << 30) | (size << 16) | (ord("V") << 8) | nr


_QUERYCTRL_FMT = "<II32siiiiI2I"      # struct v4l2_queryctrl (68 bytes)
_QUERYMENU_FMT = "<II32sI"            # struct v4l2_querymenu (44 bytes, packed)
_CONTROL_FMT = "<Ii"                  # struct v4l2_control
VIDIOC_G_CTRL = _iowr(27, struct.calcsize(_CONTROL_FMT))
VIDIOC_S_CTRL = _iowr(28, struct.calcsize(_CONTROL_FMT))
VIDIOC_QUERYCTRL = _iowr(36, struct.calcsize(_QUERYCTRL_FMT))
VIDIOC_QUERYMENU = _iowr(37, struct.calcsize(_QUERYMENU_FMT))

FLAG_NEXT_CTRL = 0x80000000
FLAG_DISABLED = 0x0001
FLAG_READ_ONLY = 0x0004
FLAG_INACTIVE = 0x0010

TYPE_INTEGER, TYPE_BOOLEAN, TYPE_MENU, TYPE_BUTTON = 1, 2, 3, 4
TYPE_CTRL_CLASS = 6
TYPE_INTEGER_MENU = 9


@dataclass
class CamControl:
    id: int
    type: int
    name: str
    minimum: int
    maximum: int
    step: int
    default: int
    flags: int
    menu: dict[int, str] = field(default_factory=dict)
    section: str = ""

    @property
    def inactive(self) -> bool:
        return bool(self.flags & (FLAG_INACTIVE | FLAG_READ_ONLY))

    @property
    def key(self) -> str:
        return "".join(c if c.isalnum() else "_" for c in self.name.lower()).strip("_")


@dataclass
class Webcam:
    path: str        # /dev/videoN
    name: str
    serial: str
    pid: int

    @property
    def key(self) -> str:
        return f"cam:{self.pid:04x}:{self.serial or self.name}"

    def _open(self) -> int:
        return os.open(self.path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)

    def controls(self) -> list[CamControl]:
        fd = self._open()
        out: list[CamControl] = []
        section = ""
        try:
            cid = FLAG_NEXT_CTRL
            while True:
                buf = bytearray(struct.pack(_QUERYCTRL_FMT, cid, 0, b"", 0, 0, 0, 0, 0, 0, 0))
                try:
                    fcntl.ioctl(fd, VIDIOC_QUERYCTRL, buf)
                except OSError:
                    break
                (qid, qtype, name, mn, mx, step, default, flags, _r1, _r2) = struct.unpack(_QUERYCTRL_FMT, buf)
                cid = qid | FLAG_NEXT_CTRL
                label = name.split(b"\x00")[0].decode("utf-8", "replace")
                if qtype == TYPE_CTRL_CLASS:
                    section = label
                    continue
                if flags & FLAG_DISABLED or qtype not in (TYPE_INTEGER, TYPE_BOOLEAN, TYPE_MENU, TYPE_INTEGER_MENU):
                    continue
                ctrl = CamControl(qid, qtype, label, mn, mx, step, default, flags, section=section)
                if qtype in (TYPE_MENU, TYPE_INTEGER_MENU):
                    for i in range(mn, mx + 1):
                        mbuf = bytearray(struct.pack(_QUERYMENU_FMT, qid, i, b"", 0))
                        try:
                            fcntl.ioctl(fd, VIDIOC_QUERYMENU, mbuf)
                        except OSError:
                            continue
                        _id, _idx, mname, _res = struct.unpack(_QUERYMENU_FMT, mbuf)
                        if qtype == TYPE_INTEGER_MENU:
                            ctrl.menu[i] = str(struct.unpack("<q", mname[:8])[0])
                        else:
                            ctrl.menu[i] = mname.split(b"\x00")[0].decode("utf-8", "replace")
                out.append(ctrl)
        finally:
            os.close(fd)
        return out

    def get(self, cid: int) -> int:
        fd = self._open()
        try:
            buf = bytearray(struct.pack(_CONTROL_FMT, cid, 0))
            fcntl.ioctl(fd, VIDIOC_G_CTRL, buf)
            return struct.unpack(_CONTROL_FMT, buf)[1]
        finally:
            os.close(fd)

    def set(self, cid: int, value: int) -> None:
        fd = self._open()
        try:
            fcntl.ioctl(fd, VIDIOC_S_CTRL, bytearray(struct.pack(_CONTROL_FMT, cid, int(value))))
        finally:
            os.close(fd)

    def refresh_flags(self, ctrl: CamControl) -> None:
        fd = self._open()
        try:
            buf = bytearray(struct.pack(_QUERYCTRL_FMT, ctrl.id, 0, b"", 0, 0, 0, 0, 0, 0, 0))
            fcntl.ioctl(fd, VIDIOC_QUERYCTRL, buf)
            ctrl.flags = struct.unpack(_QUERYCTRL_FMT, buf)[7]
        finally:
            os.close(fd)


def _read(path: str) -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def find_webcams(vendor: int = LOGITECH_VID) -> list[Webcam]:
    cams = []
    for sysdir in sorted(glob.glob("/sys/class/video4linux/video*"), key=lambda p: int(p.rsplit("video", 1)[1] or 0)):
        if _read(os.path.join(sysdir, "index")) not in ("", "0"):
            continue  # metadata nodes
        usb = os.path.realpath(os.path.join(sysdir, "device"))
        while usb != "/" and not os.path.exists(os.path.join(usb, "idVendor")):
            usb = os.path.dirname(usb)
        try:
            vid = int(_read(os.path.join(usb, "idVendor")), 16)
            pid = int(_read(os.path.join(usb, "idProduct")), 16)
        except ValueError:
            continue
        if vendor is not None and vid != vendor:
            continue
        dev = "/dev/" + os.path.basename(sysdir)
        if not os.access(dev, os.R_OK | os.W_OK):
            continue
        cams.append(Webcam(dev, _read(os.path.join(sysdir, "name")) or "Webcam",
                           _read(os.path.join(usb, "serial")), pid))
    return cams
