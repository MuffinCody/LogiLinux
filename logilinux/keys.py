"""Keyboard tables: Linux evdev key codes -> HID usages, and display names."""
from __future__ import annotations

HID_NAMES: dict[int, str] = {}
EVDEV_TO_HID: dict[int, int] = {}

for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    HID_NAMES[0x04 + i] = ch.upper()
for i, ch in enumerate("1234567890"):
    HID_NAMES[0x1E + i] = ch
for i in range(12):
    HID_NAMES[0x3A + i] = f"F{i + 1}"
for i in range(12):
    HID_NAMES[0x68 + i] = f"F{i + 13}"
for i in range(9):
    HID_NAMES[0x59 + i] = f"Num {i + 1}"
HID_NAMES.update({
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space", 0x2D: "-",
    0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\", 0x32: "#", 0x33: ";", 0x34: "'", 0x35: "`",
    0x36: ",", 0x37: ".", 0x38: "/", 0x39: "Caps Lock", 0x46: "Print", 0x47: "Scroll Lock",
    0x48: "Pause", 0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up", 0x4C: "Delete", 0x4D: "End",
    0x4E: "Page Down", 0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up", 0x53: "Num Lock",
    0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +", 0x58: "Num Enter", 0x62: "Num 0",
    0x63: "Num .", 0x64: "<", 0x65: "Menu",
})

# evdev (linux/input-event-codes.h) -> HID usage
for code, ch in zip(range(16, 26), "qwertyuiop"):
    EVDEV_TO_HID[code] = 0x04 + ord(ch) - ord("a")
for code, ch in zip(range(30, 39), "asdfghjkl"):
    EVDEV_TO_HID[code] = 0x04 + ord(ch) - ord("a")
for code, ch in zip(range(44, 51), "zxcvbnm"):
    EVDEV_TO_HID[code] = 0x04 + ord(ch) - ord("a")
for code in range(2, 12):  # 1..9, 0
    EVDEV_TO_HID[code] = 0x1E + code - 2
for i in range(10):        # F1..F10
    EVDEV_TO_HID[59 + i] = 0x3A + i
for i in range(12):        # F13..F24
    EVDEV_TO_HID[183 + i] = 0x68 + i
EVDEV_TO_HID.update({
    1: 0x29, 12: 0x2D, 13: 0x2E, 14: 0x2A, 15: 0x2B, 26: 0x2F, 27: 0x30, 28: 0x28, 39: 0x33,
    40: 0x34, 41: 0x35, 43: 0x31, 51: 0x36, 52: 0x37, 53: 0x38, 55: 0x55, 57: 0x2C, 58: 0x39,
    69: 0x53, 70: 0x47, 71: 0x5F, 72: 0x60, 73: 0x61, 74: 0x56, 75: 0x5C, 76: 0x5D, 77: 0x5E,
    78: 0x57, 79: 0x59, 80: 0x5A, 81: 0x5B, 82: 0x62, 83: 0x63, 86: 0x64, 87: 0x44, 88: 0x45,
    96: 0x58, 98: 0x54, 99: 0x46, 102: 0x4A, 103: 0x52, 104: 0x4B, 105: 0x50, 106: 0x4F,
    107: 0x4D, 108: 0x51, 109: 0x4E, 110: 0x49, 111: 0x4C, 119: 0x48, 127: 0x65,
})

# evdev modifier key -> HID modifier bit
EVDEV_MODIFIERS = {29: 0x01, 42: 0x02, 56: 0x04, 125: 0x08, 97: 0x10, 54: 0x20, 100: 0x40, 126: 0x80}
MODIFIER_NAMES = [(0x01, "Ctrl"), (0x02, "Shift"), (0x04, "Alt"), (0x08, "Super"),
                  (0x10, "Right Ctrl"), (0x20, "Right Shift"), (0x40, "AltGr"), (0x80, "Right Super")]


def describe_key(usage: int, modifiers: int) -> str:
    parts = [name for bit, name in MODIFIER_NAMES if modifiers & bit]
    if usage:
        parts.append(HID_NAMES.get(usage, f"0x{usage:02X}"))
    return " + ".join(parts) or "—"
