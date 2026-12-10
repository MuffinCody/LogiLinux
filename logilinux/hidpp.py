"""HID++ 1.0 / 2.0 protocol.

HID++ is the vendor protocol Logitech devices speak over a dedicated HID
interface. Version 2.0 is feature based: every capability (battery, DPI,
lighting, ...) has a 16-bit feature id that the device maps to a feature
index at runtime, so we can support devices we have never seen.
"""
from __future__ import annotations

import struct
import threading
import time

from .hidraw import HidrawChannel, HidrawNode

REPORT_SHORT = 0x10
REPORT_LONG = 0x11
REPORT_VERY_LONG = 0x12
REPORT_LEN = {REPORT_SHORT: 7, REPORT_LONG: 20, REPORT_VERY_LONG: 64}

SW_ID = 0x0B          # our software id (1..15); the kernel uses 0x01
INDEX_DIRECT = 0xFF   # device index of a directly connected device

ERRORS_20 = {
    0: "no error", 1: "unknown", 2: "invalid argument", 3: "out of range",
    4: "hardware error", 5: "internal error", 6: "invalid feature index",
    7: "invalid function", 8: "busy", 9: "unsupported",
}
ERRORS_10 = {
    1: "invalid sub id", 2: "invalid address", 3: "invalid value",
    4: "connection failed", 5: "too many devices", 6: "already exists",
    7: "busy", 8: "unknown device", 9: "resource error",
    10: "request unavailable", 11: "invalid parameter", 12: "wrong PIN",
}


class HidppError(Exception):
    pass


# Wireless devices answer slowly while idle (up to ~1.5 s on LIGHTSPEED mice),
# so timeouts must be generous.
class NoResponse(HidppError):
    pass


class DeviceGone(HidppError):
    pass


class FeatureError(HidppError):
    def __init__(self, code: int, feature: int | None = None, function: int | None = None):
        self.code = code
        self.feature = feature
        self.function = function
        where = f" (feature 0x{feature:04X} fn {function})" if feature is not None else ""
        super().__init__(f"HID++ error {code}: {ERRORS_20.get(code, '?')}{where}")


class Hidpp10Error(HidppError):
    def __init__(self, code: int):
        self.code = code
        super().__init__(f"HID++ 1.0 error {code}: {ERRORS_10.get(code, '?')}")


def pack_params(params) -> bytes:
    out = bytearray()
    for p in params:
        if isinstance(p, (bytes, bytearray)):
            out += p
        elif isinstance(p, (list, tuple)):
            out += pack_params(p)
        else:
            out.append(int(p) & 0xFF)
    return bytes(out)


class Transport:
    """A hidraw node that speaks HID++. Shared by all devices behind it."""

    def __init__(self, node: HidrawNode):
        self.node = node
        self.chan = HidrawChannel(node.path)
        self.lock = threading.RLock()
        ids = node.report_ids
        self.has_short = REPORT_SHORT in ids or not ids
        self.has_long = REPORT_LONG in ids or not ids
        self.has_very_long = REPORT_VERY_LONG in ids
        # a node that belongs to exactly one device: the kernel may rewrite
        # the device index, so replies are matched without it
        self.single_device = node.is_dj_child or not node.is_dj_receiver
        self.notification_handlers = []

    def close(self) -> None:
        with self.lock:
            self.chan.close()

    def _dispatch(self, report: bytes) -> None:
        for handler in list(self.notification_handlers):
            try:
                handler(report)
            except Exception:  # noqa: BLE001 - never let a handler break I/O
                pass

    def _drain(self) -> None:
        while True:
            r = self.chan.read(0)
            if not r:
                return
            self._dispatch(r)

    def request(self, devidx: int, sub: int, addr: int, params: bytes = b"",
                timeout: float = 3.0, short: bool = False, match_index: bool | None = None) -> bytes:
        params = bytes(params)
        if (short or not self.has_long) and self.has_short and len(params) <= 3:
            rid = REPORT_SHORT
        elif self.has_long and len(params) <= 16:
            rid = REPORT_LONG
        elif self.has_very_long and len(params) <= 60:
            rid = REPORT_VERY_LONG
        elif self.has_short and len(params) <= 3:
            rid = REPORT_SHORT
        else:
            raise ValueError("parameters too long for this device")
        msg = bytes([rid, devidx, sub, addr]) + params
        msg += bytes(REPORT_LEN[rid] - len(msg))
        if match_index is None:
            match_index = not self.single_device

        with self.lock:
            try:
                self._drain()
                self.chan.write(msg)
            except OSError as e:
                raise DeviceGone(str(e)) from e
            deadline = time.monotonic() + timeout
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise NoResponse(f"no answer from {self.node.path} (dev {devidx:#04x} {sub:#04x}/{addr:#04x})")
                try:
                    r = self.chan.read(left)
                except OSError as e:
                    raise DeviceGone(str(e)) from e
                if not r or len(r) < 5 or r[0] not in REPORT_LEN:
                    continue
                if match_index and r[1] != devidx:
                    self._dispatch(r)
                    continue
                if r[2] == 0x8F and r[3] == sub and r[4] == addr:
                    raise Hidpp10Error(r[5] if len(r) > 5 else 0)
                if r[2] == 0xFF and r[3] == sub and r[4] == addr:
                    raise FeatureError(r[5] if len(r) > 5 else 0)
                if r[2] == sub and r[3] == addr:
                    return bytes(r[4:])
                self._dispatch(r)


class HidppDevice:
    """One HID++ device, addressed through a transport and a device index."""

    def __init__(self, transport: Transport, index: int = INDEX_DIRECT):
        self.transport = transport
        self.index = index
        self.protocol: tuple[int, int] | None = None
        # feature id -> (feature index, type flags, version)
        self.features: dict[int, tuple[int, int, int]] = {}

    # --- root feature -------------------------------------------------------
    def ping(self, timeout: float = 3.0) -> tuple[int, int] | None:
        """Return the protocol version, or None if the device does not answer."""
        try:
            r = self.transport.request(self.index, 0x00, 0x10 | SW_ID, b"\x00\x00\xAA", timeout=timeout)
            self.protocol = (r[0], r[1])
        except Hidpp10Error as e:
            if e.code == 1:  # invalid sub id: an HID++ 1.0 device / receiver
                self.protocol = (1, 0)
            else:
                return None
        except NoResponse:
            return None
        return self.protocol

    def get_feature_index(self, feature_id: int) -> int | None:
        r = self.transport.request(self.index, 0x00, 0x00 | SW_ID, struct.pack(">H", feature_id))
        return r[0] or None

    def discover_features(self) -> dict[int, tuple[int, int, int]]:
        self.features = {0x0000: (0, 0, 0)}
        fs_index = self.get_feature_index(0x0001)
        if not fs_index:
            return self.features
        count = self.transport.request(self.index, fs_index, 0x00 | SW_ID)[0]
        for i in range(1, count + 1):
            r = self.transport.request(self.index, fs_index, 0x10 | SW_ID, bytes([i]))
            fid = (r[0] << 8) | r[1]
            self.features[fid] = (i, r[2], r[3])
        return self.features

    # --- feature calls ------------------------------------------------------
    def has(self, feature_id: int) -> bool:
        return feature_id in self.features

    def version(self, feature_id: int) -> int:
        return self.features[feature_id][2]

    def call(self, feature_id: int, function: int, *params, timeout: float = 3.0) -> bytes:
        """Call function `function` (0..15) of a feature and return the reply payload."""
        try:
            idx = self.features[feature_id][0]
        except KeyError:
            raise FeatureError(9, feature_id, function) from None
        try:
            return self.transport.request(self.index, idx, ((function & 0x0F) << 4) | SW_ID,
                                          pack_params(params), timeout=timeout)
        except FeatureError as e:
            raise FeatureError(e.code, feature_id, function) from None
