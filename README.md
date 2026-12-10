# LogiLinux

Open-source settings app for Logitech devices on Linux: an alternative to the vendor's Windows/macOS software.

LogiLinux speaks Logitech's **HID++ 2.0** protocol directly. Devices report which features they have (battery, DPI, polling rate, onboard memory, lighting …), so LogiLinux has no fixed list of supported models. A mouse, keyboard or headset it has never seen still gets every feature it supports.

> Not affiliated with or endorsed by Logitech. "Logitech" is used only to say which devices this works with.

## Features

| Area | What works |
|---|---|
| **Devices** | USB cable, LIGHTSPEED/Unifying/Bolt receivers, Bluetooth; hotplug detection |
| **Battery** | Level and charging state (unified battery, battery status, battery voltage) |
| **Performance** | DPI (incl. 0x2202 extended DPI), polling rate (incl. 2/4/8 kHz via 0x8061) |
| **Onboard memory** | Switch between onboard and software mode, select the active profile, edit DPI levels, default/shift (sniper) level, polling rate, profile name; changes are stored in the device |
| **Buttons** | Remap every button of the onboard profile: mouse buttons, DPI/profile functions, G-Shift, media keys, any keyboard shortcut (record it), disable |
| **Lighting** | Effects per zone (static, breathing, color cycle, wave …) with color, speed and brightness |
| **Headsets** | Hardware equalizer with presets, sidetone (hear your own voice), battery |
| **Webcams** | All image controls of the camera (brightness, white balance, exposure, focus, zoom, anti-flicker …) |
| **Background service** | Re-applies software-mode settings and webcam settings whenever a device reconnects |
| **CLI** | `logilinux list / info / dpi / rate / profiles / webcam` |

Planned: macros, per-key RGB, microphone filters (noise reduction), per-application profiles.

## Which devices work?

Any Logitech device that speaks **HID++ 2.0** is detected automatically: practically all mice, keyboards and many headsets from the last ten years, over USB cable, receiver (LIGHTSPEED, Unifying, Bolt) or Bluetooth. Which pages appear depends on what the device reports.

| Status | Devices / functions |
|---|---|
| **Tested on hardware** | PRO X 2 (LIGHTSPEED): battery, DPI, 8 kHz polling rate, onboard profiles (format 7), button remapping · PRO X headset (USB): equalizer, sidetone · C920 webcam |
| **Should work, not yet tested on hardware** | Older G mice/keyboards (onboard profile formats 1–4, e.g. G502, G703, G915), MX/Lift/Signature mice and keyboards (battery, DPI), lighting effects, headset battery (G733, G535 …) |
| **Read-only** | Onboard profiles in formats 5 and 6 (layout not mapped yet) |
| **Not supported** | Very old HID++ 1.0 devices (before ~2013), steering wheels and pedals, speakers, headsets that only expose USB audio |

Webcams: every Logitech UVC webcam works (C920, C922, Brio, StreamCam …): the controls come from the camera itself.

**Help support more devices:** run `logilinux info 1` and include the output in an [issue](https://github.com/MuffinCody/LogiLinux/issues). For onboard memory, `logilinux profiles 1 --raw` helps map new formats.

## Installation

Dependencies: Python ≥ 3.10, PyGObject, GTK 4, libadwaita (preinstalled on most GNOME/KDE desktops).

```sh
# Arch / CachyOS / Manjaro
sudo pacman -S python-gobject gtk4 libadwaita
# Debian / Ubuntu (24.04+)
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
# Fedora
sudo dnf install python3-gobject gtk4 libadwaita
```

Then:

```sh
git clone https://github.com/MuffinCody/LogiLinux.git
cd LogiLinux
./install.sh
```

The installer copies LogiLinux to `~/.local`, adds a menu entry, enables the background service, and installs a **udev rule** (asks for sudo once). The rule lets the logged-in user access Logitech devices without root.

On Arch you can also build a package with `makepkg -si` (uses the included `PKGBUILD`).

Uninstall with `./install.sh uninstall`.

### Running without installing

```sh
python3 -m logilinux          # GUI
python3 -m logilinux list     # CLI
```

The udev rule is still needed:

```sh
sudo install -m 644 data/42-logilinux.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
```

## Onboard vs. software mode

Gaming mice and keyboards have **onboard memory** with several profiles.

* **Onboard mode** (recommended): LogiLinux writes DPI levels, polling rate and button assignments into the device. They keep working on every computer, even without LogiLinux running.
* **Software mode**: the device follows the host. LogiLinux sets DPI and polling rate live, and the background service re-applies them after reconnecting.

The first time you save changes to a device that still uses its factory (ROM) profiles, LogiLinux copies them into user memory and edits that copy. The factory profiles stay untouched.

## Troubleshooting

* **"No permission to access your devices"**: install the udev rule (see above), then unplug the receiver or click *Refresh*.
* **Device shows as offline**: wireless devices only answer while switched on and awake. Move the mouse to wake it.
* **Debug info**: `python3 -m logilinux info 1` prints every HID++ feature the device reports. Please attach it to bug reports for new devices.

## How it works

```
logilinux/
  hidraw.py      sysfs enumeration and raw I/O on /dev/hidraw*
  hidpp.py       HID++ 1.0/2.0 framing, errors, feature discovery
  features.py    battery, DPI, polling rate, onboard profiles, lighting
  devices.py     finds devices (direct, receiver, Bluetooth)
  webcam.py      V4L2 controls via ioctl
  daemon.py      background service
  gui/           GTK 4 / libadwaita interface
```

No third-party Python packages are needed.

## License

MIT
