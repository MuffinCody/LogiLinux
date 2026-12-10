"""Offline tests for protocol helpers (no device needed): python3 -m unittest discover tests"""
import struct
import unittest

from logilinux import features as feat
from logilinux.hidraw import parse_report_descriptor


class ProtocolTests(unittest.TestCase):
    def test_crc16_ccitt_false(self):
        self.assertEqual(feat.crc16(b"123456789"), 0x29B1)

    def test_dpi_list_with_range(self):
        data = struct.pack(">HHHH", 100, 0xE000 | 50, 400, 0)
        self.assertEqual(feat._parse_dpi_list(data), [100, 150, 200, 250, 300, 350, 400])

    def test_dpi_list_plain(self):
        data = struct.pack(">HHHH", 400, 800, 1600, 0)
        self.assertEqual(feat._parse_dpi_list(data), [400, 800, 1600])

    def test_button_roundtrip(self):
        for action in (feat.ButtonAction("default"), feat.ButtonAction("mouse", 0x0008),
                       feat.ButtonAction("key", 0x06, 0x01), feat.ButtonAction("consumer", 0x00E9),
                       feat.ButtonAction("function", 0x05)):
            self.assertEqual(feat.ButtonAction.decode(action.encode()), action)

    def test_profile_fields(self):
        raw = bytearray(b"\xff" * 255)
        p = feat.Profile(1, 1, True, raw, 5, 0)
        p.dpi_levels = [400, 800, 1600, 0, 0]
        p.report_rate_hz = 1000
        self.assertEqual(p.raw[0], 1)
        p.name = "Gaming"
        self.assertEqual(p.active_dpi_levels, [400, 800, 1600])
        self.assertEqual(p.name, "Gaming")
        p.raw[:] = p.to_bytes()
        self.assertTrue(p.crc_ok)

    def test_report_descriptor(self):
        # vendor page 0xFF00 with report ids 0x10 and 0x11 (receiver HID++ interface)
        desc = bytes.fromhex("0600ff0901a1018510950675081500 26ff00090181000901910 0c0".replace(" ", ""))
        ids, vendor = parse_report_descriptor(desc)
        self.assertTrue(vendor)
        self.assertIn(0x10, ids)


    def test_voltage_curve(self):
        self.assertEqual(feat._voltage_to_percent(4200), 100)
        self.assertEqual(feat._voltage_to_percent(3811), 50)
        self.assertEqual(feat._voltage_to_percent(3400), 0)

    def test_format7_layout(self):
        # profile 1 as read from a PRO X 2 (format 7)
        raw = bytearray(bytes.fromhex(
            "030300002003200302b004b0040240064006026009600902800c800c0200000000ff00ffffffffffffffffff3c002c01"
            "80010001800100028001000480010008800100 10".replace(" ", "")) + b"\xff" * (255 - 68))
        p = feat.Profile(1, 1, True, raw, 5, 0, feat.PROFILE_LAYOUTS[7])
        self.assertEqual(p.dpi_levels, [800, 1200, 1600, 2400, 3200])
        self.assertEqual(p.report_rate_hz, 1000)
        self.assertEqual(p.button(0), feat.ButtonAction("mouse", 1))
        self.assertEqual(p.button(4), feat.ButtonAction("mouse", 0x10))
        p.dpi_levels = [400, 800, 0, 0, 0]
        self.assertEqual(bytes(p.raw[4:9]), bytes.fromhex("9001900102"))   # X, Y, lift-off kept
        p.report_rate_hz = 8000
        self.assertEqual(p.raw[1], 6)


if __name__ == "__main__":
    unittest.main()
