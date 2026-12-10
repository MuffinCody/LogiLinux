"""HID++ 2.0 features: ids, names and typed access to the ones we support."""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .hidpp import FeatureError, HidppDevice


class F:
    ROOT = 0x0000
    FEATURE_SET = 0x0001
    DEVICE_INFO = 0x0003
    DEVICE_NAME = 0x0005
    FRIENDLY_NAME = 0x0007
    BATTERY_STATUS = 0x1000
    BATTERY_VOLTAGE = 0x1001
    ADC_MEASUREMENT = 0x1F20      # battery voltage on many wireless headsets
    UNIFIED_BATTERY = 0x1004
    BACKLIGHT2 = 0x1982
    REPROG_CONTROLS_V4 = 0x1B04
    WIRELESS_STATUS = 0x1D4B
    SMART_SHIFT = 0x2110
    SMART_SHIFT_ENHANCED = 0x2111
    HIRES_WHEEL = 0x2121
    ADJUSTABLE_DPI = 0x2201
    EXTENDED_DPI = 0x2202
    ANGLE_SNAPPING = 0x2230
    REPORT_RATE = 0x8060
    EXTENDED_REPORT_RATE = 0x8061
    COLOR_LED_EFFECTS = 0x8070
    RGB_EFFECTS = 0x8071
    PER_KEY_LIGHTING = 0x8080
    PER_KEY_LIGHTING_V2 = 0x8081
    ONBOARD_PROFILES = 0x8100
    SIDETONE = 0x8300
    EQUALIZER = 0x8310


FEATURE_NAMES = {
    0x0000: "Root", 0x0001: "Feature set", 0x0002: "Feature info", 0x0003: "Device info",
    0x0004: "Device unit id", 0x0005: "Device name", 0x0007: "Friendly name",
    0x0008: "Keep alive", 0x0020: "Configuration change", 0x0021: "Unique random id",
    0x0030: "Target software", 0x0080: "Wireless signal strength",
    0x00C0: "DFU control", 0x00C1: "DFU control (unsigned)", 0x00C2: "DFU control (signed)",
    0x00C3: "DFU control (secure)", 0x00D0: "DFU",
    0x1000: "Battery status", 0x1001: "Battery voltage", 0x1004: "Unified battery",
    0x1010: "Charging control", 0x1300: "LED control", 0x1500: "Force pairing",
    0x1814: "Change host", 0x1815: "Hosts info", 0x1981: "Backlight", 0x1982: "Backlight 2",
    0x1983: "Backlight 3", 0x1990: "Illumination", 0x1A00: "Presenter control",
    0x1B00: "Reprogrammable keys", 0x1B01: "Reprogrammable keys v1",
    0x1B02: "Reprogrammable keys v2", 0x1B03: "Reprogrammable keys v3",
    0x1B04: "Reprogrammable keys v4", 0x1BC0: "Report HID usage",
    0x1C00: "Persistent remappable action", 0x1D4B: "Wireless device status",
    0x1DF0: "Remaining pairings", 0x1F1F: "Firmware properties", 0x1F20: "ADC measurement",
    0x2001: "Swap buttons", 0x2005: "Button swap cancel", 0x2006: "Pointer axis orientation",
    0x2100: "Vertical scrolling", 0x2110: "SmartShift", 0x2111: "SmartShift enhanced",
    0x2120: "Hi-res wheel", 0x2121: "Hi-res wheel v2", 0x2130: "Ratchet wheel",
    0x2150: "Thumb wheel", 0x2200: "Mouse pointer", 0x2201: "Adjustable DPI",
    0x2202: "Extended adjustable DPI", 0x2205: "Pointer motion scaling",
    0x2230: "Angle snapping", 0x2240: "Surface tuning", 0x2250: "XY stats",
    0x2251: "Wheel stats", 0x2400: "Hybrid tracking", 0x40A0: "Fn inversion",
    0x40A2: "Fn inversion v2", 0x40A3: "Fn inversion with default", 0x4100: "Encryption",
    0x4220: "Lock key state", 0x4301: "Solar dashboard", 0x4520: "Keyboard layout",
    0x4521: "Disable keys", 0x4522: "Disable keys by usage", 0x4530: "Dual platform",
    0x4531: "Multi platform", 0x4540: "Keyboard international layouts",
    0x4600: "Crown", 0x6010: "Touchpad gestures", 0x6012: "Touchpad gestures v2",
    0x6100: "Touchpad raw XY", 0x6110: "Touchmouse raw points", 0x6120: "Touchpad",
    0x6501: "Gestures", 0x8010: "G-keys", 0x8020: "M-keys", 0x8030: "MR key",
    0x8040: "Brightness control", 0x8060: "Report rate", 0x8061: "Extended report rate",
    0x8070: "Color LED effects", 0x8071: "RGB effects", 0x8080: "Per-key lighting",
    0x8081: "Per-key lighting v2", 0x8090: "Mode status", 0x8100: "Onboard profiles",
    0x8110: "Mouse button spy", 0x8111: "Latency monitoring", 0x8120: "Gaming attachments",
    0x8123: "Force feedback", 0x8300: "Sidetone", 0x8310: "Equalizer", 0x8320: "Headset out",
}


def feature_name(fid: int) -> str:
    return FEATURE_NAMES.get(fid, "Unknown")


# ---------------------------------------------------------------------------
# Device identity
# ---------------------------------------------------------------------------
DEVICE_KINDS = {
    0: "keyboard", 1: "remote", 2: "numpad", 3: "mouse", 4: "touchpad", 5: "trackball",
    6: "presenter", 7: "receiver", 8: "headset", 9: "webcam", 10: "steering wheel",
    11: "joystick", 12: "gamepad", 13: "dock", 14: "speaker", 15: "microphone",
    16: "light", 17: "controller", 18: "pedals", 19: "adapter",
}


def read_name(dev: HidppDevice) -> tuple[str | None, str | None]:
    """Return (name, kind) from feature 0x0005."""
    if not dev.has(F.DEVICE_NAME):
        return None, None
    length = dev.call(F.DEVICE_NAME, 0)[0]
    name = b""
    while len(name) < length:
        chunk = dev.call(F.DEVICE_NAME, 1, len(name))
        if not chunk:
            break
        name += chunk[:length - len(name)]
    kind = None
    try:
        kind = DEVICE_KINDS.get(dev.call(F.DEVICE_NAME, 2)[0])
    except FeatureError:
        pass
    return name.rstrip(b"\x00").decode("utf-8", "replace"), kind


@dataclass
class DeviceInfo:
    unit_id: str = ""
    model_ids: list[str] = field(default_factory=list)
    firmware: list[str] = field(default_factory=list)


FW_TYPES = {0: "Firmware", 1: "Bootloader", 2: "Hardware", 3: "Touchpad", 4: "Optical sensor",
            5: "Softdevice", 6: "RF companion", 7: "Factory app", 8: "RGB", 9: "Audio"}


def read_device_info(dev: HidppDevice) -> DeviceInfo:
    info = DeviceInfo()
    if not dev.has(F.DEVICE_INFO):
        return info
    r = dev.call(F.DEVICE_INFO, 0)
    entities = r[0]
    info.unit_id = r[1:5].hex().upper()
    transports = struct.unpack(">H", r[5:7])[0]
    models = [struct.unpack(">H", r[7 + 2 * i:9 + 2 * i])[0] for i in range(3)]
    tbits = [b for b in range(4) if transports & (1 << b)]
    info.model_ids = [f"{m:04X}" for m in models if m]
    if not info.model_ids and tbits:
        info.model_ids = []
    for e in range(entities):
        try:
            f = dev.call(F.DEVICE_INFO, 1, e)
        except FeatureError:
            continue
        ftype = f[0] & 0x0F
        if ftype == 2:  # hardware revision
            info.firmware.append(f"{FW_TYPES[2]}: {f[1]}")
            continue
        prefix = f[1:4].decode("ascii", "replace").strip("\x00 ")
        ver = f"{prefix} {f[4]:02X}.{f[5]:02X}.B{struct.unpack('>H', f[6:8])[0]:04X}".strip()
        info.firmware.append(f"{FW_TYPES.get(ftype, 'Type %d' % ftype)}: {ver}")
    return info


# ---------------------------------------------------------------------------
# Battery
# ---------------------------------------------------------------------------
@dataclass
class BatteryState:
    level: int | None       # percent (may be an estimate)
    charging: bool
    status: str             # human readable status
    voltage: int | None = None  # mV
    exact: bool = True      # False when the level is coarse (critical/low/good/full)


_BATT_STATUS = {0: "discharging", 1: "charging", 2: "almost full", 3: "full",
                4: "charging slowly", 5: "invalid battery", 6: "thermal error"}
_UNIFIED_CHARGE = {0: "discharging", 1: "charging", 2: "charging slowly", 3: "full", 4: "error"}


def _voltage_to_percent(mv: int) -> int:
    # typical Li-ion discharge curve used by Logitech gaming mice
    curve = [(4186, 100), (4067, 90), (3989, 80), (3922, 70), (3859, 60), (3811, 50),
             (3778, 40), (3751, 30), (3717, 20), (3671, 10), (3646, 5), (3579, 2), (3500, 0)]
    if mv >= curve[0][0]:
        return 100
    for (v1, p1), (v2, p2) in zip(curve, curve[1:]):
        if mv >= v2:
            return round(p2 + (p1 - p2) * (mv - v2) / (v1 - v2))
    return 0


def has_battery(dev: HidppDevice) -> bool:
    return any(dev.has(f) for f in (F.UNIFIED_BATTERY, F.BATTERY_STATUS, F.BATTERY_VOLTAGE, F.ADC_MEASUREMENT))


def read_battery(dev: HidppDevice) -> BatteryState | None:
    if dev.has(F.UNIFIED_BATTERY):
        r = dev.call(F.UNIFIED_BATTERY, 1)
        soc, levels, charge = r[0], r[1], r[2]
        exact = soc > 0 or levels == 0
        if not exact:
            soc = 100 if levels & 8 else 50 if levels & 4 else 20 if levels & 2 else 5
        return BatteryState(soc, charge in (1, 2), _UNIFIED_CHARGE.get(charge, "?"), exact=exact)
    if dev.has(F.BATTERY_STATUS):
        r = dev.call(F.BATTERY_STATUS, 0)
        return BatteryState(r[0] or None, r[2] in (1, 2, 4), _BATT_STATUS.get(r[2], "?"))
    if dev.has(F.BATTERY_VOLTAGE):
        r = dev.call(F.BATTERY_VOLTAGE, 0)
        mv = struct.unpack(">H", r[0:2])[0]
        flags = r[2]
        charging = bool(flags & 0x80)
        status = "charging" if charging else "discharging"
        if charging and (flags & 0x07) == 2:
            status = "full"
        return BatteryState(_voltage_to_percent(mv), charging, status, voltage=mv)
    if dev.has(F.ADC_MEASUREMENT):
        r = dev.call(F.ADC_MEASUREMENT, 0)
        mv, flags = struct.unpack(">HB", r[0:3])
        if not flags & 0x01:          # no valid measurement (e.g. headset switched off)
            return None
        charging = bool(flags & 0x02)
        return BatteryState(_voltage_to_percent(mv), charging, "charging" if charging else "discharging",
                            voltage=mv, exact=False)
    return None


# ---------------------------------------------------------------------------
# DPI
# ---------------------------------------------------------------------------
def _parse_dpi_list(data: bytes) -> list[int]:
    values: list[int] = []
    i = 0
    while i + 1 < len(data):
        v = struct.unpack(">H", data[i:i + 2])[0]
        if v == 0:
            break
        if v >> 13 == 0b111:  # range marker: step, followed by the range end
            step = v & 0x1FFF
            end = struct.unpack(">H", data[i + 2:i + 4])[0] if i + 3 < len(data) else 0
            if values and step and end > values[-1]:
                values.extend(range(values[-1] + step, end + 1, step))
            i += 4
            continue
        values.append(v)
        i += 2
    return values


class Dpi:
    """Sensor resolution through 0x2202 (preferred) or 0x2201."""

    def __init__(self, dev: HidppDevice):
        self.dev = dev
        self.extended = dev.has(F.EXTENDED_DPI)
        self.feature = F.EXTENDED_DPI if self.extended else F.ADJUSTABLE_DPI
        self.values = self._read_list()

    @staticmethod
    def supported(dev: HidppDevice) -> bool:
        return dev.has(F.EXTENDED_DPI) or dev.has(F.ADJUSTABLE_DPI)

    def _read_list(self) -> list[int]:
        data = b""
        for page in range(32):
            if self.extended:
                r = self.dev.call(self.feature, 2, 0, 0, page)  # sensor, direction X, page
                chunk = r[3:]
            else:
                r = self.dev.call(self.feature, 1, 0)
                chunk = r[1:]
            data += chunk
            if not self.extended or b"\x00\x00" in [data[i:i + 2] for i in range(0, len(data) - 1, 2)]:
                break
        return _parse_dpi_list(data)

    @property
    def minimum(self) -> int:
        return self.values[0] if self.values else 100

    @property
    def maximum(self) -> int:
        return self.values[-1] if self.values else 25600

    @property
    def step(self) -> int:
        if len(self.values) > 2:
            return min(b - a for a, b in zip(self.values[:8], self.values[1:9]))
        return 50

    def nearest(self, dpi: int) -> int:
        if not self.values:
            return dpi
        return min(self.values, key=lambda v: abs(v - dpi))

    def get(self) -> int:
        if self.extended:
            r = self.dev.call(self.feature, 5, 0)
            return struct.unpack(">H", r[1:3])[0]
        r = self.dev.call(self.feature, 2, 0)
        return struct.unpack(">H", r[1:3])[0]

    def set(self, dpi: int) -> int:
        dpi = self.nearest(int(dpi))
        if self.extended:
            r = self.dev.call(self.feature, 5, 0)
            lod = r[9] if len(r) > 9 else 0
            self.dev.call(self.feature, 6, 0, struct.pack(">HH", dpi, dpi), lod)
        else:
            self.dev.call(self.feature, 3, 0, struct.pack(">H", dpi))
        return dpi


# ---------------------------------------------------------------------------
# Report rate (polling rate)
# ---------------------------------------------------------------------------
_EXT_RATES = [125, 250, 500, 1000, 2000, 4000, 8000]


class ReportRate:
    """Polling rate via 0x8061 (incl. >1 kHz) or 0x8060."""

    def __init__(self, dev: HidppDevice):
        self.dev = dev
        self.extended = dev.has(F.EXTENDED_REPORT_RATE)
        self.feature = F.EXTENDED_REPORT_RATE if self.extended else F.REPORT_RATE
        self.choices: list[tuple[int, int]] = []  # (Hz, raw value)
        if self.extended:
            r = dev.call(self.feature, 1)
            mask = struct.unpack(">H", r[0:2])[0]
            self.choices = [(hz, i) for i, hz in enumerate(_EXT_RATES) if mask & (1 << i)]
        else:
            mask = dev.call(self.feature, 0)[0]
            self.choices = sorted(((round(1000 / (i + 1)), i + 1) for i in range(8) if mask & (1 << i)),
                                  key=lambda c: c[0])

    @staticmethod
    def supported(dev: HidppDevice) -> bool:
        return dev.has(F.EXTENDED_REPORT_RATE) or dev.has(F.REPORT_RATE)

    def get(self) -> int:
        """Current rate in Hz."""
        raw = self.dev.call(self.feature, 2 if self.extended else 1)[0]
        for hz, value in self.choices:
            if value == raw:
                return hz
        return _EXT_RATES[raw] if self.extended and raw < len(_EXT_RATES) else round(1000 / max(raw, 1))

    def set(self, hz: int) -> None:
        for rate, raw in self.choices:
            if rate == hz:
                self.dev.call(self.feature, 3 if self.extended else 2, raw)
                return
        raise ValueError(f"unsupported rate {hz} Hz")


# ---------------------------------------------------------------------------
# Onboard profiles (0x8100)
# ---------------------------------------------------------------------------
def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE as used for onboard memory sectors."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
        crc &= 0xFFFF
    return crc


MODE_ONBOARD = 1
MODE_HOST = 2

# Button actions as stored in a profile (4 bytes each)
BTN_FUNCTIONS = {
    0x00: "No action", 0x01: "Tilt left", 0x02: "Tilt right", 0x03: "Next DPI",
    0x04: "Previous DPI", 0x05: "Cycle DPI", 0x06: "Default DPI", 0x07: "DPI shift",
    0x08: "Next profile", 0x09: "Previous profile", 0x0A: "Cycle profile", 0x0B: "G-Shift",
    0x0C: "Battery status", 0x0D: "Select profile", 0x0E: "Mode switch", 0x0F: "Host button",
    0x10: "Scroll down", 0x11: "Scroll up",
}
MOUSE_BUTTONS = {0x0001: "Left click", 0x0002: "Right click", 0x0004: "Middle click",
                 0x0008: "Back", 0x0010: "Forward"}
CONSUMER_KEYS = {0x00CD: "Play/Pause", 0x00B5: "Next track", 0x00B6: "Previous track",
                 0x00B7: "Stop", 0x00E2: "Mute", 0x00E9: "Volume up", 0x00EA: "Volume down",
                 0x0192: "Calculator", 0x0223: "Browser home", 0x0224: "Browser back",
                 0x0225: "Browser forward", 0x006F: "Brightness up", 0x0070: "Brightness down"}


@dataclass(frozen=True)
class ButtonAction:
    """Decoded 4-byte button assignment."""
    kind: str          # default | mouse | key | consumer | function | macro | raw
    value: int = 0
    modifiers: int = 0

    @classmethod
    def decode(cls, b: bytes) -> "ButtonAction":
        if b == b"\xff\xff\xff\xff":
            return cls("default")
        behavior = b[0] >> 4
        if behavior == 0x8:
            mtype = b[1]
            if mtype == 0x01:
                return cls("mouse", struct.unpack(">H", b[2:4])[0])
            if mtype == 0x02:
                return cls("key", b[3], b[2])
            if mtype == 0x03:
                return cls("consumer", struct.unpack(">H", b[2:4])[0])
        elif behavior == 0x9:
            return cls("function", b[1], b[3])
        elif behavior in (0x0, 0x1, 0x2) and b != b"\x00\x00\x00\x00":
            return cls("macro", struct.unpack(">I", b)[0])
        return cls("raw", struct.unpack(">I", b)[0])

    def encode(self) -> bytes:
        if self.kind == "default":
            return b"\xff\xff\xff\xff"
        if self.kind == "mouse":
            return bytes([0x80, 0x01]) + struct.pack(">H", self.value)
        if self.kind == "key":
            return bytes([0x80, 0x02, self.modifiers & 0xFF, self.value & 0xFF])
        if self.kind == "consumer":
            return bytes([0x80, 0x03]) + struct.pack(">H", self.value)
        if self.kind == "function":
            return bytes([0x90, self.value & 0xFF, 0x00, self.modifiers & 0xFF])
        return struct.pack(">I", self.value)


@dataclass(frozen=True)
class ProfileLayout:
    """Where a profile format keeps its fields (byte offsets into the sector)."""
    rate_offset: int
    rate_kind: str                 # "ms": interval in ms | "index": 0x8061 rate index
    dpi_offset: int
    dpi_entry: int                 # 2: one LE u16 | 5: X, Y (LE u16) + lift-off byte
    buttons_offset: int
    default_dpi: int | None = None
    shift_dpi: int | None = None
    gshift_offset: int | None = None
    name_offset: int | None = None


# formats 1-4: documented layout shared by older gaming mice/keyboards
# format 7: newer mice (PRO X 2 SUPERSTRIKE / SUPERLIGHT 2 generation), mapped by
# writing test values and reading them back through the live features
PROFILE_LAYOUTS = {
    **{f: ProfileLayout(rate_offset=0, rate_kind="ms", dpi_offset=3, dpi_entry=2, buttons_offset=32,
                        default_dpi=1, shift_dpi=2, gshift_offset=96, name_offset=160) for f in (1, 2, 3, 4)},
    7: ProfileLayout(rate_offset=1, rate_kind="index", dpi_offset=4, dpi_entry=5, buttons_offset=48),
}

_MS_RATES = {1: 1000, 2: 500, 4: 250, 8: 125}


@dataclass
class Profile:
    number: int            # 1-based position in the profile directory
    sector: int
    enabled: bool
    raw: bytearray
    button_count: int
    gshift_count: int
    layout: ProfileLayout | None = None

    def __post_init__(self):
        if self.layout is None:
            self.layout = PROFILE_LAYOUTS[1]

    # -- polling rate ----------------------------------------------------------------
    @property
    def report_rate_hz(self) -> int | None:
        v = self.raw[self.layout.rate_offset]
        if self.layout.rate_kind == "index":
            return _EXT_RATES[v] if v < len(_EXT_RATES) else None
        return _MS_RATES.get(v)

    @report_rate_hz.setter
    def report_rate_hz(self, hz: int) -> None:
        if self.layout.rate_kind == "index":
            self.raw[self.layout.rate_offset] = _EXT_RATES.index(hz)
        else:
            self.raw[self.layout.rate_offset] = {v: k for k, v in _MS_RATES.items()}[hz]

    def rate_choices(self, device_rates: list[int] | None = None) -> list[int]:
        if self.layout.rate_kind == "index":
            return list(device_rates or _EXT_RATES[:4])
        return sorted(_MS_RATES.values())

    # -- DPI ---------------------------------------------------------------------------
    @property
    def has_default_dpi(self) -> bool:
        return self.layout.default_dpi is not None

    @property
    def default_dpi_index(self) -> int:
        return self.raw[self.layout.default_dpi] if self.has_default_dpi else 0

    @default_dpi_index.setter
    def default_dpi_index(self, v: int) -> None:
        if self.has_default_dpi:
            self.raw[self.layout.default_dpi] = v & 0xFF

    @property
    def shift_dpi_index(self) -> int:
        return self.raw[self.layout.shift_dpi] if self.layout.shift_dpi is not None else 0

    @shift_dpi_index.setter
    def shift_dpi_index(self, v: int) -> None:
        if self.layout.shift_dpi is not None:
            self.raw[self.layout.shift_dpi] = v & 0xFF

    def _dpi_slot(self, i: int) -> int:
        return self.layout.dpi_offset + self.layout.dpi_entry * i

    @property
    def dpi_levels(self) -> list[int]:
        return [struct.unpack("<H", self.raw[self._dpi_slot(i):self._dpi_slot(i) + 2])[0] for i in range(5)]

    @dpi_levels.setter
    def dpi_levels(self, levels: list[int]) -> None:
        levels = (list(levels) + [0] * 5)[:5]
        for i, v in enumerate(levels):
            v = v if v and v < 0xFFFF else 0
            o = self._dpi_slot(i)
            if self.layout.dpi_entry == 5:   # same resolution on X and Y, keep lift-off byte
                self.raw[o:o + 4] = struct.pack("<HH", v, v)
            else:
                self.raw[o:o + 2] = struct.pack("<H", v)

    @property
    def active_dpi_levels(self) -> list[int]:
        return [v for v in self.dpi_levels if v not in (0, 0xFFFF)]

    # -- name ----------------------------------------------------------------------------
    @property
    def has_name(self) -> bool:
        return self.layout.name_offset is not None

    @property
    def name(self) -> str:
        if not self.has_name:
            return ""
        o = self.layout.name_offset
        data = bytes(self.raw[o:o + 48])
        return data.decode("utf-16-le", "replace").split("\x00")[0].replace("￿", "").strip()

    @name.setter
    def name(self, value: str) -> None:
        if self.has_name:
            o = self.layout.name_offset
            enc = value[:23].encode("utf-16-le")
            self.raw[o:o + 48] = enc + b"\x00" * (48 - len(enc))

    # -- buttons ---------------------------------------------------------------------------
    def button(self, i: int) -> ButtonAction:
        o = self.layout.buttons_offset + 4 * i
        return ButtonAction.decode(bytes(self.raw[o:o + 4]))

    def set_button(self, i: int, action: ButtonAction) -> None:
        o = self.layout.buttons_offset + 4 * i
        self.raw[o:o + 4] = action.encode()

    def gshift_button(self, i: int) -> ButtonAction:
        o = self.layout.gshift_offset + 4 * i
        return ButtonAction.decode(bytes(self.raw[o:o + 4]))

    def set_gshift_button(self, i: int, action: ButtonAction) -> None:
        o = self.layout.gshift_offset + 4 * i
        self.raw[o:o + 4] = action.encode()

    def to_bytes(self) -> bytes:
        body = bytes(self.raw[:-2])
        return body + struct.pack(">H", crc16(body))

    @property
    def crc_ok(self) -> bool:
        return struct.unpack(">H", self.raw[-2:])[0] == crc16(bytes(self.raw[:-2]))


class OnboardProfiles:
    """Profiles stored in the device's onboard memory (gaming mice & keyboards)."""


    def __init__(self, dev: HidppDevice):
        self.dev = dev
        r = dev.call(F.ONBOARD_PROFILES, 0)
        self.memory_model, self.profile_format, self.macro_format = r[0], r[1], r[2]
        self.profile_count, self.rom_profile_count = r[3], r[4]
        self.button_count, self.sector_count = r[5], r[6]
        self.sector_size = struct.unpack(">H", r[7:9])[0]
        self.layout = r[9]
        self.profile_layout = PROFILE_LAYOUTS.get(self.profile_format)
        has_gshift = (self.layout & 0x03) == 0x02 and self.profile_layout and self.profile_layout.gshift_offset
        self.gshift_count = self.button_count if has_gshift else 0
        self.profiles: list[Profile] = []
        self.from_rom = False

    @staticmethod
    def supported(dev: HidppDevice) -> bool:
        return dev.has(F.ONBOARD_PROFILES)

    @property
    def writable(self) -> bool:
        return self.memory_model == 1 and self.profile_layout is not None and self.sector_size >= 0xA0

    # -- mode and active profile -------------------------------------------------
    def get_mode(self) -> int:
        return self.dev.call(F.ONBOARD_PROFILES, 2)[0]

    def set_mode(self, mode: int) -> None:
        self.dev.call(F.ONBOARD_PROFILES, 1, mode)

    def get_active(self) -> int:
        """Sector number of the active profile."""
        r = self.dev.call(F.ONBOARD_PROFILES, 4)
        return struct.unpack(">H", r[0:2])[0]

    def set_active(self, sector: int) -> None:
        self.dev.call(F.ONBOARD_PROFILES, 3, struct.pack(">H", sector))

    def get_dpi_index(self) -> int:
        return self.dev.call(F.ONBOARD_PROFILES, 0xB)[0]

    def set_dpi_index(self, index: int) -> None:
        self.dev.call(F.ONBOARD_PROFILES, 0xC, index)

    # -- memory access -------------------------------------------------------------
    def read_sector(self, sector: int, size: int | None = None) -> bytes:
        size = size or self.sector_size
        data = b""
        offset = 0
        while offset < size - 15:
            data += self.dev.call(F.ONBOARD_PROFILES, 5, struct.pack(">HH", sector, offset))[:16]
            offset += 16
        if offset < size:
            last = self.dev.call(F.ONBOARD_PROFILES, 5, struct.pack(">HH", sector, size - 16))[:16]
            data += last[16 - (size - offset):]
        return data

    def write_sector(self, sector: int, data: bytes) -> bool:
        """Write a sector; returns False if the content was already identical."""
        if self.read_sector(sector, len(data)) == data:
            return False
        self.dev.call(F.ONBOARD_PROFILES, 6, struct.pack(">HHH", sector, 0, len(data)))
        for o in range(0, len(data), 16):
            self.dev.call(F.ONBOARD_PROFILES, 7, data[o:o + 16])
        self.dev.call(F.ONBOARD_PROFILES, 8)
        return True

    # -- profiles ------------------------------------------------------------------
    def _directory(self, sector: int) -> list[tuple[int, bool]]:
        data = self.read_sector(sector)
        entries = []
        for i in range(0, len(data) - 3, 4):
            s = struct.unpack(">H", data[i:i + 2])[0]
            if s in (0xFFFF, 0x0000):
                break
            entries.append((s, bool(data[i + 2])))
        return entries

    def load(self) -> list[Profile]:
        entries = self._directory(0x0000)
        self.from_rom = not entries
        if self.from_rom:
            entries = self._directory(0x0100)
        if not entries:  # very old firmware: assume ROM profiles 0x0101...
            entries = [(0x0101 + i, True) for i in range(self.rom_profile_count or self.profile_count)]
        self.profiles = []
        for n, (sector, enabled) in enumerate(entries, 1):
            raw = bytearray(self.read_sector(sector))
            self.profiles.append(Profile(n, sector, enabled, raw, self.button_count, self.gshift_count,
                                         self.profile_layout or PROFILE_LAYOUTS[1]))
        return self.profiles

    def save(self, profile: Profile) -> None:
        """Write a profile back. ROM profiles are first copied into writable sectors."""
        if not self.writable:
            raise FeatureError(9, F.ONBOARD_PROFILES, 7)
        if self.from_rom or profile.sector >= 0x0100:
            # move every profile into user memory (sectors 1..n) like the vendor tool does
            for p in self.profiles:
                p.sector = p.number
                self.write_sector(p.sector, p.to_bytes())
            self._write_directory()
            self.from_rom = False
        else:
            self.write_sector(profile.sector, profile.to_bytes())
        profile.raw[:] = profile.to_bytes()
        # reload the active profile so the changes take effect
        try:
            active = self.get_active()
            if active in (profile.sector, profile.number) or active >= 0x0100:
                self.set_active(profile.sector)
        except FeatureError:
            pass

    def _write_directory(self) -> None:
        body = b"".join(struct.pack(">HBB", p.sector, 1 if p.enabled else 0, 0) for p in self.profiles)
        body += b"\xff\xff\xff\xff"
        body += b"\xff" * (self.sector_size - 2 - len(body))
        self.write_sector(0x0000, body + struct.pack(">H", crc16(body)))


# ---------------------------------------------------------------------------
# Lighting (0x8070 color LED effects / 0x8071 RGB effects)
# ---------------------------------------------------------------------------
EFFECTS = {
    0x00: "Off", 0x01: "Static", 0x02: "Pulse", 0x03: "Color cycle", 0x08: "Boot",
    0x09: "Demo", 0x0A: "Breathing", 0x0B: "Ripple", 0x0E: "Decomposition",
    0x0F: "Signature 1", 0x10: "Signature 2", 0x15: "Color cycle (saturated)",
    0x16: "Color wave",
}
ZONE_LOCATIONS = {0x00: "Unknown", 0x01: "Primary", 0x02: "Logo", 0x03: "Left side",
                  0x04: "Right side", 0x05: "Combined", 0x06: "Primary 1", 0x07: "Primary 2",
                  0x08: "Primary 3", 0x09: "Primary 4", 0x0A: "Primary 5", 0x0B: "Primary 6"}


@dataclass
class LightZone:
    index: int
    location: str
    effects: list[tuple[int, int]]  # (effect index, effect id)

    def effect_index(self, effect_id: int) -> int | None:
        for idx, eid in self.effects:
            if eid == effect_id:
                return idx
        return None


class Lighting:
    def __init__(self, dev: HidppDevice):
        self.dev = dev
        self.rgb = dev.has(F.RGB_EFFECTS)
        self.feature = F.RGB_EFFECTS if self.rgb else F.COLOR_LED_EFFECTS
        self.zones: list[LightZone] = []
        if self.rgb:
            r = dev.call(self.feature, 0, 0xFF, 0xFF, 0)
            count = r[2]
            for z in range(count):
                zr = dev.call(self.feature, 0, z, 0xFF, 0)
                loc, n = struct.unpack(">HB", zr[2:5])
                effects = []
                for e in range(n):
                    er = dev.call(self.feature, 0, z, e, 0)
                    effects.append((e, struct.unpack(">H", er[2:4])[0]))
                self.zones.append(LightZone(z, ZONE_LOCATIONS.get(loc, f"Zone {z + 1}"), effects))
        else:
            count = dev.call(self.feature, 0)[0]
            for z in range(count):
                zr = dev.call(self.feature, 1, z)
                loc, n = struct.unpack(">HB", zr[1:4])
                effects = []
                for e in range(n):
                    er = dev.call(self.feature, 2, z, e)
                    effects.append((e, struct.unpack(">H", er[2:4])[0]))
                self.zones.append(LightZone(z, ZONE_LOCATIONS.get(loc, f"Zone {z + 1}"), effects))

    @staticmethod
    def supported(dev: HidppDevice) -> bool:
        return dev.has(F.RGB_EFFECTS) or dev.has(F.COLOR_LED_EFFECTS)

    def take_control(self) -> None:
        """RGB devices ignore effects unless software control is enabled."""
        if self.rgb:
            try:
                self.dev.call(self.feature, 5, 1, 3, 5)
            except FeatureError:
                pass

    @staticmethod
    def build_params(effect_id: int, color: tuple[int, int, int] = (0, 255, 255),
                     period_ms: int = 3000, brightness: int = 100) -> bytes:
        p = bytearray(10)
        r, g, b = color
        if effect_id == 0x01:            # static: color, ramp
            p[0:3] = bytes((r, g, b))
        elif effect_id == 0x02:          # pulse: color, speed
            p[0:3] = bytes((r, g, b))
            p[3] = max(1, min(255, period_ms // 40))
        elif effect_id == 0x03:          # color cycle: period @5, intensity @7
            p[5:7] = struct.pack(">H", period_ms)
            p[7] = brightness
        elif effect_id == 0x0A:          # breathing: color, period @3, form @5, intensity @6
            p[0:3] = bytes((r, g, b))
            p[3:5] = struct.pack(">H", period_ms)
            p[6] = brightness
        elif effect_id == 0x0B:          # ripple: color, period @4
            p[0:3] = bytes((r, g, b))
            p[4:6] = struct.pack(">H", period_ms)
        elif effect_id in (0x0E, 0x15):  # decomposition / saturated cycle
            p[6:8] = struct.pack(">H", period_ms)
            p[8] = brightness
        return bytes(p)

    def set_effect(self, zone: LightZone, effect_id: int, color=(0, 255, 255),
                   period_ms: int = 3000, brightness: int = 100, persist: bool = True) -> None:
        idx = zone.effect_index(effect_id)
        if idx is None:
            raise ValueError(f"effect {effect_id:#x} not available in zone {zone.index}")
        params = self.build_params(effect_id, color, period_ms, brightness)
        fn = 1 if self.rgb else 3
        self.dev.call(self.feature, fn, zone.index, idx, params, 1 if persist else 0)


# ---------------------------------------------------------------------------
# Headsets: sidetone (0x8300) and equalizer (0x8310)
# ---------------------------------------------------------------------------
class Sidetone:
    """How loud you hear your own microphone, 0-100."""

    def __init__(self, dev: HidppDevice):
        self.dev = dev

    @staticmethod
    def supported(dev: HidppDevice) -> bool:
        return dev.has(F.SIDETONE)

    def get(self) -> int:
        return self.dev.call(F.SIDETONE, 0)[0]

    def set(self, level: int) -> None:
        self.dev.call(F.SIDETONE, 1, max(0, min(100, int(level))))


EQ_PRESETS = {
    # name: gain per band as a fraction of the maximum (bands low -> high)
    "Flat": [0, 0, 0, 0, 0],
    "Bass boost": [0.6, 0.3, 0, 0, 0],
    "Footsteps (FPS)": [-0.3, -0.1, 0.1, 0.5, 0.3],
    "Voice": [-0.3, 0.2, 0.4, 0.2, -0.1],
    "Treble boost": [0, 0, 0, 0.3, 0.6],
}


class Equalizer:
    """Hardware equalizer of headsets (e.g. PRO X): a few bands, gain in dB."""

    def __init__(self, dev: HidppDevice):
        self.dev = dev
        r = dev.call(F.EQUALIZER, 0)
        self.count, db_range = r[0], r[1]
        self.db_min = struct.unpack("b", r[3:4])[0] or -db_range
        self.db_max = struct.unpack("b", r[4:5])[0] or db_range
        self.frequencies: list[int] = []
        for start in range(0, self.count, 7):
            f = dev.call(F.EQUALIZER, 1, start)
            for b in range(min(7, self.count - start)):
                self.frequencies.append(struct.unpack(">H", f[1 + 2 * b:3 + 2 * b])[0])

    @staticmethod
    def supported(dev: HidppDevice) -> bool:
        return dev.has(F.EQUALIZER)

    @staticmethod
    def label(hz: int) -> str:
        hz = round(hz, -1) if hz >= 100 else hz     # 114 -> 110, 4999 -> 5000
        return f"{hz / 1000:g} kHz" if hz >= 1000 else f"{hz} Hz"

    def get(self) -> list[int]:
        r = self.dev.call(F.EQUALIZER, 2, 0)
        return list(struct.unpack(f"{self.count}b", r[:self.count]))

    def set(self, gains: list[int]) -> None:
        gains = [max(self.db_min, min(self.db_max, int(g))) for g in gains[:self.count]]
        gains += [0] * (self.count - len(gains))
        self.dev.call(F.EQUALIZER, 3, 0x02, struct.pack(f"{self.count}b", *gains))

    def preset(self, name: str) -> list[int]:
        shape = EQ_PRESETS[name]
        return [round(shape[i] * self.db_max) if i < len(shape) else 0 for i in range(self.count)]
