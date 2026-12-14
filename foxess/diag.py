"""Diagnose log: switched on in the GUI (Settings -> Integrations -> UI plugins
-> FoxESS -> Diagnose), it writes a detailed log (DEBUG: Modbus bytes, every
telemetry frame, every power limit decision) to a size-limited file and shows
the newest lines and a summary per inverter on a GUI page. A button copies the
log to a USB stick / SD card. Nothing leaves the device: no web server, no
upload; only who can already open the GX GUI (or VRM Remote Console) sees it.

The switch turns itself off after 24 hours. The normal log (multilog) keeps its
configured level.
"""

from __future__ import annotations

import collections
import logging
import logging.handlers
import os
import time

from . import __version__
from .i18n import t

log = logging.getLogger("foxess.diag")

SETTING_ON = "/Settings/FoxEssMicro/Diagnose"
SETTING_SINCE = "/Settings/FoxEssMicro/DiagnoseSince"
AUTO_OFF = 24 * 3600          # seconds
MAX_BYTES = 128 * 1024        # per file, two files (log + .1)
LINES = 40                    # shown in the GUI
REFRESH = 5                   # seconds between GUI updates
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def removable_media(mounts: str = "/proc/mounts") -> list[str]:
    """Mount points of USB sticks / SD cards (Venus OS mounts them under /media)."""
    found = []
    try:
        with open(mounts, encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) >= 4 and parts[1].startswith("/media/") and "rw" in parts[3].split(","):
                    found.append(parts[1].replace("\\040", " "))
    except OSError:
        pass
    return found


class _Ring(logging.Handler):
    def __init__(self, size: int) -> None:
        super().__init__(logging.DEBUG)
        self.lines: collections.deque[str] = collections.deque(maxlen=size)
        self.changed = False
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname).1s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(self.format(record))
            self.changed = True
        except Exception:  # noqa: BLE001
            self.handleError(record)


class DiagCore:
    """Turns the diagnose log on and off and exports it. No dbus here."""

    def __init__(self, directory: str, summary=lambda: "", now=time.time) -> None:
        self.dir = directory
        self.path = os.path.join(directory, "diagnose.log")
        self.summary = summary
        self.now = now
        self.on = False
        self.since = 0.0
        self._file: logging.Handler | None = None
        self.ring = _Ring(LINES)
        self.logger = logging.getLogger("foxess")

    def set(self, on: bool, since: float = 0.0) -> None:
        if on == self.on:
            self.since = since or self.since
            return
        self.on, self.since = on, (since or self.now()) if on else 0.0
        if on:
            os.makedirs(self.dir, exist_ok=True)
            self._file = logging.handlers.RotatingFileHandler(self.path, maxBytes=MAX_BYTES, backupCount=1,
                                                              encoding="utf-8")
            self._file.setLevel(logging.DEBUG)
            self._file.setFormatter(logging.Formatter(FORMAT))
            self.logger.addHandler(self._file)
            self.logger.addHandler(self.ring)
            self.logger.setLevel(logging.DEBUG)
            log.info(t("diag.on", version=__version__, hours=AUTO_OFF // 3600))
        else:
            log.info(t("diag.off"))
            self.logger.setLevel(logging.NOTSET)       # back to the configured level of the root logger
            for h in (self._file, self.ring):
                if h is not None:
                    self.logger.removeHandler(h)
            if self._file is not None:
                self._file.close()
            self._file = None

    def expired(self) -> bool:
        return self.on and self.now() - self.since > AUTO_OFF

    def remaining(self) -> int | None:
        """Minutes until the automatic switch-off."""
        if not self.on:
            return None
        return max(0, int((self.since + AUTO_OFF - self.now()) // 60))

    def lines(self) -> str:
        return "\n".join(reversed(self.ring.lines))   # newest first

    def export(self, target_dir: str) -> str:
        """Copy summary + log into target_dir; returns the file name."""
        name = time.strftime("foxess-diagnose-%Y%m%d-%H%M%S.txt", time.localtime(self.now()))
        dest = os.path.join(target_dir, name)
        with open(dest, "w", encoding="utf-8") as out:
            out.write(f"dbus-foxess-micro v{__version__} - diagnose export "
                      f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.now()))}\n\n")
            out.write(self.summary() + "\n\n")
            for part in (self.path + ".1", self.path):
                try:
                    with open(part, encoding="utf-8", errors="replace") as fh:
                        out.write(fh.read())
                except OSError:
                    pass
            out.flush()
            os.fsync(out.fileno())
        try:
            os.sync()
        except AttributeError:
            pass
        return name


class DiagService:
    """dbus side: /Diag paths on com.victronenergy.foxessmicro + the settings."""

    def __init__(self, directory: str, summary) -> None:
        self.core = DiagCore(directory, summary)
        self.svc = None

    def add_paths(self, svc) -> None:
        for path, value in (("/Diag/Remaining", None), ("/Diag/Summary", ""), ("/Diag/Lines", ""),
                            ("/Diag/Media", ""), ("/Diag/ExportMessage", "")):
            svc.add_path(path, value)
        svc.add_path("/Diag/Export", 0, writeable=True, onchangecallback=self._on_write)

    def start(self, svc, bus) -> None:
        from gi.repository import GLib
        from settingsdevice import SettingsDevice  # noqa: PLC0415

        self.GLib, self.svc = GLib, svc
        self.settings = SettingsDevice(bus, {"on": [SETTING_ON, 0, 0, 1],
                                             "since": [SETTING_SINCE, 0, 0, 2 ** 31 - 1]}, self._on_setting)
        self._apply()
        GLib.timeout_add_seconds(REFRESH, self._refresh)

    def _on_setting(self, name, old, new) -> None:
        if name == "on":
            if new and not self.core.on:
                self.settings["since"] = int(time.time())
            self._apply()

    def _apply(self) -> None:
        self.core.set(bool(self.settings["on"]), float(self.settings["since"] or 0))
        if self.core.expired():                 # e.g. after a restart
            self.settings["on"] = 0
            self.core.set(False)
        self._refresh()

    def _refresh(self) -> bool:
        if self.core.expired():
            self.settings["on"] = 0             # _on_setting switches the log off
        media = removable_media()
        self._set("/Diag/Remaining", self.core.remaining())
        self._set("/Diag/Media", media[0] if media else "")
        self._set("/Diag/Summary", self.core.summary())
        if self.core.ring.changed:
            self.core.ring.changed = False
            self._set("/Diag/Lines", self.core.lines())
        return True

    def _set(self, path: str, value) -> None:
        if self.svc is not None and self.svc[path] != value:
            self.svc[path] = value

    def _on_write(self, path: str, value) -> bool:
        if path == "/Diag/Export" and value == 1:
            media = removable_media()
            if not media:
                msg = t("diag.no_media")
            else:
                try:
                    msg = t("diag.exported", name=self.core.export(media[0]), media=media[0])
                except OSError as exc:
                    msg = t("diag.export_failed", error=exc)
            log.info(msg)
            self._set("/Diag/ExportMessage", msg)
            self.GLib.idle_add(self._reset)
        return True

    def _reset(self) -> bool:
        self.svc["/Diag/Export"] = 0
        return False
