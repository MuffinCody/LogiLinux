"""Minimal translations. Source strings are English; add languages below."""
from __future__ import annotations

import locale
import os

DE = {
    # general
    "Devices": "Geräte",
    "Refresh": "Aktualisieren",
    "About LogiLinux": "Über LogiLinux",
    "No devices found": "Keine Geräte gefunden",
    "Connect a Logitech mouse, keyboard, headset or webcam.": "Schließe eine Logitech-Maus, -Tastatur, ein Headset oder eine Webcam an.",
    "No permission to access your devices": "Keine Berechtigung für deine Geräte",
    "LogiLinux needs a udev rule so it can talk to Logitech devices without root. Run this once in a terminal, then click Refresh:":
        "LogiLinux braucht eine udev-Regel, um ohne root mit Logitech-Geräten zu sprechen. Führe das einmal im Terminal aus und klicke dann auf Aktualisieren:",
    "Copy command": "Befehl kopieren",
    "Copied": "Kopiert",
    "Loading…": "Wird geladen …",
    "Select a device": "Wähle ein Gerät",
    "Device disconnected": "Gerät getrennt",
    "Error": "Fehler",
    "Offline": "Offline",
    "Switch the device on or move it to wake it up. It appears here automatically.":
        "Schalte das Gerät ein oder bewege es, um es aufzuwecken. Es erscheint dann automatisch.",
    "offline": "offline",
    "Saved": "Gespeichert",
    "Applied": "Übernommen",
    # kinds / connection
    "mouse": "Maus", "keyboard": "Tastatur", "headset": "Headset", "webcam": "Webcam",
    "device": "Gerät", "trackball": "Trackball", "touchpad": "Touchpad", "numpad": "Ziffernblock",
    "receiver": "Empfänger", "usb": "USB-Kabel", "bluetooth": "Bluetooth",
    "Wireless receiver": "Funkempfänger",
    # battery
    "Battery": "Akku", "charging": "lädt", "discharging": "entlädt", "full": "voll",
    "almost full": "fast voll", "charging slowly": "lädt langsam", "error": "Fehler",
    # pages
    "Performance": "Leistung", "Buttons": "Tasten", "Lighting": "Beleuchtung", "Info": "Info",
    "Settings": "Einstellungen",
    # performance
    "Onboard memory": "Onboard-Speicher",
    "Settings are stored in the device and work everywhere, even without LogiLinux.":
        "Einstellungen werden im Gerät gespeichert und funktionieren überall, auch ohne LogiLinux.",
    "Software mode: LogiLinux sets DPI and polling rate while it runs.":
        "Software-Modus: LogiLinux setzt DPI und Abfragerate, solange es läuft.",
    "Mode": "Modus",
    "Profile": "Profil",
    "Active profile": "Aktives Profil",
    "Profile name": "Profilname",
    "DPI levels": "DPI-Stufen",
    "Up to five levels, switched with the DPI button. 0 disables a level.":
        "Bis zu fünf Stufen, umschaltbar mit der DPI-Taste. 0 deaktiviert eine Stufe.",
    "Level %d": "Stufe %d",
    "Default level": "Standardstufe",
    "Active DPI level": "Aktive DPI-Stufe", "Takes effect immediately.": "Wirkt sofort.",
    "DPI shift (sniper) level": "DPI-Shift-Stufe (Sniper)",
    "Polling rate": "Abfragerate",
    "Save to device": "Auf Gerät speichern",
    "Unsaved changes": "Ungespeicherte Änderungen",
    "Discard changes": "Änderungen verwerfen",
    "Saved to onboard memory": "Im Onboard-Speicher gespeichert",
    "Sensitivity": "Empfindlichkeit",
    "DPI": "DPI",
    "Presets": "Vorgaben",
    "This device's onboard memory format is not supported for writing yet. Values are shown read-only.":
        "Das Speicherformat dieses Geräts wird noch nicht zum Schreiben unterstützt. Werte werden nur angezeigt.",
    "Read-only": "Nur lesen",
    "The device rejected this setting in onboard mode. Switch to software mode to change it live.":
        "Das Gerät lehnt diese Einstellung im Onboard-Modus ab. Wechsle in den Software-Modus, um sie live zu ändern.",
    # buttons
    "Button assignments": "Tastenbelegung",
    "Assignments are stored in the active onboard profile.": "Die Belegung wird im aktiven Onboard-Profil gespeichert.",
    "G-Shift layer": "G-Shift-Ebene",
    "Actions while the G-Shift button is held.": "Aktionen, solange die G-Shift-Taste gedrückt ist.",
    "Button assignments are stored in onboard memory. Turn on onboard memory on the Performance page to edit them.":
        "Tastenbelegungen liegen im Onboard-Speicher. Schalte auf der Seite Leistung den Onboard-Speicher ein, um sie zu bearbeiten.",
    "Assign action": "Aktion zuweisen",
    "Mouse": "Maus", "DPI & profiles": "DPI & Profile", "Media": "Medien", "Keyboard": "Tastatur",
    "Other": "Sonstiges",
    "Default": "Standard", "Disabled": "Deaktiviert",
    "Record keystroke…": "Tastenkombination aufnehmen …",
    "Press a key or key combination": "Drücke eine Taste oder Tastenkombination",
    "Press Escape twice to assign Escape.": "Zweimal Escape drücken, um Escape zuzuweisen.",
    "Cancel": "Abbrechen",
    "Macro": "Makro",
    "Left button": "Linke Taste", "Right button": "Rechte Taste", "Middle button / wheel": "Mittlere Taste / Mausrad",
    "Back button": "Zurück-Taste", "Forward button": "Vorwärts-Taste", "Button %d": "Taste %d",
    "Left click": "Linksklick", "Right click": "Rechtsklick", "Middle click": "Mittelklick",
    "Back": "Zurück", "Forward": "Vorwärts",
    "No action": "Keine Aktion", "Tilt left": "Neigen links", "Tilt right": "Neigen rechts",
    "Next DPI": "DPI hoch", "Previous DPI": "DPI runter", "Cycle DPI": "DPI durchschalten",
    "Default DPI": "Standard-DPI", "DPI shift": "DPI-Shift (Sniper)", "Next profile": "Nächstes Profil",
    "Previous profile": "Vorheriges Profil", "Cycle profile": "Profile durchschalten",
    "G-Shift": "G-Shift", "Battery status": "Akkustand anzeigen", "Select profile": "Profil wählen",
    "Mode switch": "Modus wechseln", "Host button": "Host-Taste",
    "Scroll down": "Nach unten scrollen", "Scroll up": "Nach oben scrollen",
    "Play/Pause": "Wiedergabe/Pause", "Next track": "Nächster Titel", "Previous track": "Vorheriger Titel",
    "Stop": "Stopp", "Mute": "Stumm", "Volume up": "Lauter", "Volume down": "Leiser",
    "Calculator": "Rechner", "Browser home": "Browser-Startseite", "Browser back": "Browser zurück",
    "Browser forward": "Browser vorwärts", "Brightness up": "Heller", "Brightness down": "Dunkler",
    # audio
    "Audio": "Audio", "Equalizer": "Equalizer", "Microphone": "Mikrofon",
    "Sidetone": "Mithörton", "Hear your own voice in the headset.": "Höre deine eigene Stimme im Headset.",
    "Applied directly in the headset.": "Wird direkt im Headset angewendet.",
    "Flat": "Neutral", "Bass boost": "Bass-Boost", "Footsteps (FPS)": "Schritte (FPS)",
    "Voice": "Sprache", "Treble boost": "Höhen-Boost", "Custom": "Benutzerdefiniert",
    # lighting
    "Effect": "Effekt", "Color": "Farbe", "Speed": "Geschwindigkeit", "Brightness": "Helligkeit",
    "Off": "Aus", "Static": "Statisch", "Pulse": "Pulsieren", "Color cycle": "Farbwechsel",
    "Breathing": "Atmen", "Ripple": "Welle", "Decomposition": "Zerfall", "Boot": "Start",
    "Demo": "Demo", "Color cycle (saturated)": "Farbwechsel (satt)", "Color wave": "Farbwelle",
    "Signature 1": "Signatur 1", "Signature 2": "Signatur 2",
    "Primary": "Hauptzone", "Logo": "Logo", "Left side": "Linke Seite", "Right side": "Rechte Seite",
    "Combined": "Kombiniert", "Zone": "Zone",
    "slow": "langsam", "fast": "schnell",
    # info
    "Device": "Gerät", "Name": "Name", "Type": "Typ", "Connection": "Verbindung",
    "Product ID": "Produkt-ID", "Model ID": "Modell-ID", "Serial number": "Seriennummer",
    "Protocol": "Protokoll", "Firmware": "Firmware", "Supported features": "Unterstützte Funktionen",
    "Interface": "Schnittstelle",
    # webcam
    "Camera": "Kamera", "Reset to defaults": "Auf Standard zurücksetzen",
    "Image": "Bild", "Camera Controls": "Kamerasteuerung", "User Controls": "Bildeinstellungen",
    "Reset": "Zurücksetzen",
    "Settings are re-applied automatically when the camera reconnects (requires the background service).":
        "Einstellungen werden beim erneuten Anschließen automatisch gesetzt (Hintergrunddienst nötig).",
    # app settings
    "Background service": "Hintergrunddienst",
    "Re-apply settings when devices reconnect": "Einstellungen beim Wiederverbinden anwenden",
    "Runs as a systemd user service.": "Läuft als systemd-Benutzerdienst.",
    "Service not installed. Run install.sh to install it.": "Dienst nicht installiert. Führe install.sh aus.",
    # V4L2 control names (as reported by the uvcvideo driver)
    "Brightness": "Helligkeit", "Contrast": "Kontrast", "Saturation": "Sättigung", "Hue": "Farbton",
    "White Balance, Automatic": "Weißabgleich automatisch", "Gain": "Verstärkung",
    "Power Line Frequency": "Netzfrequenz (Anti-Flimmern)", "White Balance Temperature": "Farbtemperatur",
    "Sharpness": "Schärfe", "Backlight Compensation": "Gegenlichtausgleich", "Gamma": "Gamma",
    "Auto Exposure": "Belichtungsautomatik", "Exposure Time, Absolute": "Belichtungszeit",
    "Exposure, Dynamic Framerate": "Dynamische Bildrate", "Pan, Absolute": "Schwenken",
    "Tilt, Absolute": "Neigen", "Focus, Absolute": "Fokus", "Focus, Automatic Continuous": "Autofokus",
    "Zoom, Absolute": "Zoom", "Privacy": "Privatsphäre", "LED1 Mode": "LED-Modus", "LED1 Frequency": "LED-Frequenz",
    "Manual Mode": "Manuell", "Aperture Priority Mode": "Blendenpriorität", "Shutter Priority Mode": "Verschlusspriorität",
    "Auto Mode": "Automatisch", "50 Hz": "50 Hz", "60 Hz": "60 Hz",
    # permissions
    "Permission needed": "Berechtigung fehlt",
    "Some Logitech devices cannot be accessed": "Auf einige Logitech-Geräte kein Zugriff",
    "Configure Logitech mice, keyboards, headsets and webcams on Linux.": "Logitech-Mäuse, -Tastaturen, -Headsets und -Webcams unter Linux einrichten.",
}

_LANGS = {"de": DE}


def _detect() -> dict:
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var)
        if val:
            return _LANGS.get(val.split(":")[0][:2].lower(), {})
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    return _LANGS.get(loc[:2].lower(), {})


_table = _detect()


def _(text: str) -> str:
    return _table.get(text, text)
