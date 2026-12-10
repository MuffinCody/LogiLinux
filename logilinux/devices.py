"""Discovery of Logitech HID++ devices (wired, Bluetooth and behind receivers)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import features as feat
from .features import F
from .hidpp import DeviceGone, HidppDevice, HidppError, NoResponse, Transport
from .hidraw import HidrawNode, enumerate_nodes

KIND_ICONS = {
    "mouse": "input-mouse-symbolic", "trackball": "input-mouse-symbolic",
    "touchpad": "input-touchpad-symbolic", "keyboard": "input-keyboard-symbolic",
    "numpad": "input-keyboard-symbolic", "headset": "audio-headset-symbolic",
    "webcam": "camera-web-symbolic", "steering wheel": "input-gaming-symbolic",
    "gamepad": "input-gaming-symbolic", "joystick": "input-gaming-symbolic",
    "speaker": "audio-speakers-symbolic", "microphone": "audio-input-microphone-symbolic",
    "presenter": "x-office-presentation-symbolic", "receiver": "network-wireless-symbolic",
}


@dataclass
class LogiDevice:
    """A Logitech device we can talk to over HID++ 2.0."""
    hidpp: HidppDevice
    node: HidrawNode
    wpid: int                     # product id (wireless id for receiver devices)
    name: str = ""
    kind: str = "device"
    connection: str = "usb"       # usb | receiver | bluetooth
    serial: str = ""
    info: feat.DeviceInfo = field(default_factory=feat.DeviceInfo)

    # cached capability objects
    _dpi: feat.Dpi | None = None
    _rate: feat.ReportRate | None = None
    _onboard: feat.OnboardProfiles | None = None
    _lighting: feat.Lighting | None = None

    @property
    def key(self) -> str:
        """Stable id used for saved settings."""
        return f"{self.wpid:04x}:{self.serial or self.info.unit_id or 'x'}"

    @property
    def icon(self) -> str:
        return KIND_ICONS.get(self.kind, "input-mouse-symbolic" if self.has_dpi else "preferences-desktop-peripherals-symbolic")

    def has(self, fid: int) -> bool:
        return self.hidpp.has(fid)

    @property
    def has_battery(self) -> bool:
        return feat.has_battery(self.hidpp)

    @property
    def has_dpi(self) -> bool:
        return feat.Dpi.supported(self.hidpp)

    @property
    def has_report_rate(self) -> bool:
        return feat.ReportRate.supported(self.hidpp)

    @property
    def has_onboard(self) -> bool:
        return feat.OnboardProfiles.supported(self.hidpp)

    @property
    def has_lighting(self) -> bool:
        return feat.Lighting.supported(self.hidpp)

    @property
    def has_audio(self) -> bool:
        return feat.Sidetone.supported(self.hidpp) or feat.Equalizer.supported(self.hidpp)

    def battery(self) -> feat.BatteryState | None:
        return feat.read_battery(self.hidpp)

    def dpi(self) -> feat.Dpi:
        if self._dpi is None:
            self._dpi = feat.Dpi(self.hidpp)
        return self._dpi

    def report_rate(self) -> feat.ReportRate:
        if self._rate is None:
            self._rate = feat.ReportRate(self.hidpp)
        return self._rate

    def onboard(self) -> feat.OnboardProfiles:
        if self._onboard is None:
            self._onboard = feat.OnboardProfiles(self.hidpp)
        return self._onboard

    def lighting(self) -> feat.Lighting:
        if self._lighting is None:
            self._lighting = feat.Lighting(self.hidpp)
        return self._lighting

    def alive(self) -> bool:
        return self.hidpp.ping(timeout=2.5) is not None


@dataclass
class ScanResult:
    devices: list[LogiDevice]
    receivers: list[HidrawNode]
    inaccessible: list[HidrawNode]   # Logitech HID++ nodes we may not open (udev rule missing)
    offline: list[str]               # descriptions of paired devices that did not answer


def _connection(node: HidrawNode) -> str:
    if node.bus == 0x05:
        return "bluetooth"
    if node.is_dj_child:
        return "receiver"
    return "usb"


def _probe(transport: Transport, index: int, node: HidrawNode, wpid: int) -> LogiDevice | None:
    dev = HidppDevice(transport, index)
    proto = dev.ping()
    if not proto or proto[0] < 2:
        return None
    dev.discover_features()
    name, kind = feat.read_name(dev)
    info = feat.read_device_info(dev)
    return LogiDevice(
        hidpp=dev, node=node, wpid=wpid,
        name=name or node.name.replace("Logitech ", "") or f"Device {wpid:04X}",
        kind=kind or "device",
        connection=_connection(node) if index == 0xFF or node.is_dj_child else "receiver",
        serial=node.uniq if node.is_dj_child or node.bus == 0x05 else (info.unit_id or node.uniq),
        info=info,
    )


class DeviceManager:
    """Keeps transports open and maps hidraw nodes to devices."""

    def __init__(self):
        self.transports: dict[str, Transport] = {}
        self.devices: dict[str, LogiDevice] = {}   # by hidraw path (+index)

    def close(self) -> None:
        for t in self.transports.values():
            t.close()
        self.transports.clear()
        self.devices.clear()

    def _transport(self, node: HidrawNode) -> Transport:
        t = self.transports.get(node.path)
        if t is None or t.node != node:
            if t is not None:
                t.close()
            t = Transport(node)
            self.transports[node.path] = t
        return t

    def scan(self) -> ScanResult:
        nodes = enumerate_nodes()
        present = {n.path for n in nodes}
        for path in list(self.transports):
            if path not in present:
                self.transports.pop(path).close()
        for slot in list(self.devices):
            if slot.split("#")[0] not in present:
                del self.devices[slot]

        result = ScanResult([], [], [], [])
        for node in nodes:
            if not node.is_hidpp:
                continue
            if node.is_dj_receiver:
                # the kernel exposes the paired devices as separate nodes
                result.receivers.append(node)
                continue
            if not node.accessible:
                result.inaccessible.append(node)
                continue
            known = self.devices.get(node.path)
            try:
                if known and known.alive():
                    result.devices.append(known)
                    continue
                transport = self._transport(node)
                dev = _probe(transport, 0xFF, node, node.pid)
                if dev:
                    self.devices[node.path] = dev
                    result.devices.append(dev)
                    continue
                # a receiver that is not handled by the DJ driver: probe its slots
                if node.driver != "logitech-hidpp-device":
                    result.receivers.append(node)
                    for idx in range(1, 7):
                        slot = f"{node.path}#{idx}"
                        known = self.devices.get(slot)
                        if known and known.alive():
                            result.devices.append(known)
                            continue
                        try:
                            proto = transport.request(idx, 0x00, 0x1B, b"\x00\x00\xAA", timeout=0.5, match_index=True)
                        except HidppError:
                            continue
                        if proto[0] >= 2:
                            dev = _probe(transport, idx, node, node.pid)
                            if dev:
                                self.devices[slot] = dev
                                result.devices.append(dev)
                elif node.is_dj_child:
                    result.offline.append(node.name)
            except DeviceGone:
                self.transports.pop(node.path, None)
            except (NoResponse, HidppError, OSError):
                if node.is_dj_child:
                    result.offline.append(node.name)
        return result

    def node_signature(self) -> tuple:
        """Cheap fingerprint of connected Logitech nodes, to detect hotplug."""
        return tuple(sorted((n.path, n.pid, n.driver, os.access(n.path, os.W_OK)) for n in enumerate_nodes()))
