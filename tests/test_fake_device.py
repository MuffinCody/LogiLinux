"""Simulated older HID++ 2.0 mouse (G502-style) to exercise code paths a newer mouse does not use."""
import struct
import unittest

from logilinux import features as feat
from logilinux.hidpp import FeatureError, HidppDevice

FEATURES = [0x0001, 0x0005, 0x1000, 0x2201, 0x8060, 0x8070]   # index 1..n


class FakeTransport:
    """Answers HID++ requests like a simple wired mouse."""

    def __init__(self):
        self.dpi = 1600
        self.rate_ms = 1

    def request(self, devidx, sub, addr, params=b"", **_kw):
        fn = addr >> 4
        p = bytes(params) + bytes(16)
        if sub == 0x00:                                   # root
            if fn == 0:
                fid = struct.unpack(">H", p[:2])[0]
                return bytes([FEATURES.index(fid) + 1 if fid in FEATURES else 0, 0, 0])
            return bytes([4, 2, p[2]])                    # ping: HID++ 4.2
        fid = FEATURES[sub - 1]
        if fid == 0x0001:
            return bytes([len(FEATURES)]) if fn == 0 else struct.pack(">HBB", FEATURES[p[0] - 1], 0, 0)
        if fid == 0x0005:
            name = b"G502 Test"
            return bytes([len(name)]) if fn == 0 else (name[p[0]:] if fn == 1 else bytes([3]))
        if fid == 0x1000:
            return bytes([55, 50, 0])                     # 55 %, discharging
        if fid == 0x2201:
            if fn == 1:                                   # 100..25600 step 50
                return bytes([0]) + struct.pack(">HHHH", 100, 0xE000 | 50, 25600, 0)
            if fn == 2:
                return bytes([0]) + struct.pack(">HH", self.dpi, 800)
            if fn == 3:
                self.dpi = struct.unpack(">H", p[1:3])[0]
                return b""
        if fid == 0x8060:
            if fn == 0:
                return bytes([0b10001011])                # 1, 2, 4, 8 ms
            if fn == 1:
                return bytes([self.rate_ms])
            if fn == 2:
                self.rate_ms = p[0]
                return b""
        if fid == 0x8070 and fn == 0:
            return bytes([0])
        raise FeatureError(7)


class FakeDeviceTests(unittest.TestCase):
    def setUp(self):
        self.t = FakeTransport()
        self.dev = HidppDevice(self.t)
        self.assertEqual(self.dev.ping(), (4, 2))
        self.dev.discover_features()

    def test_identity_and_battery(self):
        self.assertEqual(feat.read_name(self.dev), ("G502 Test", "mouse"))
        b = feat.read_battery(self.dev)
        self.assertEqual((b.level, b.charging), (55, False))

    def test_classic_dpi(self):
        dpi = feat.Dpi(self.dev)
        self.assertFalse(dpi.extended)
        self.assertEqual((dpi.minimum, dpi.maximum, dpi.step), (100, 25600, 50))
        self.assertEqual(dpi.get(), 1600)
        self.assertEqual(dpi.set(3210), 3200)             # snapped to the nearest step
        self.assertEqual(self.t.dpi, 3200)

    def test_classic_report_rate(self):
        rr = feat.ReportRate(self.dev)
        self.assertEqual([hz for hz, _ in rr.choices], [125, 250, 500, 1000])
        self.assertEqual(rr.get(), 1000)
        rr.set(500)
        self.assertEqual(self.t.rate_ms, 2)


if __name__ == "__main__":
    unittest.main()
