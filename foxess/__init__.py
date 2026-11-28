"""FoxESS M1/Q1 micro inverter local protocol and Victron dbus integration."""

import os as _os


def _read_version() -> str:
    path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "version.txt")
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip() or "unbekannt"
    except OSError:
        return "unbekannt"


__version__ = _read_version()
