#!/usr/bin/env python3
"""dbus-foxess-micro - FoxESS M1/Q1 micro inverters as Victron pvinverters, without cloud.

Usage:
    dbus-foxess-micro.py [--config config.ini] [--dry-run]
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from foxess import __version__, config as cfgmod, server  # noqa: E402

log = logging.getLogger("foxess")

STALE_CHECK_INTERVAL = 15


class Manager:
    """Maps inverter serials to their Victron services. Runs in the main thread."""

    def __init__(self, cfg: cfgmod.Config, service_factory) -> None:
        self.cfg = cfg
        self.services = {inv.sn: service_factory(inv) for inv in cfg.inverters}
        self.last_seen: dict[str, float] = {}
        self.offline: set[str] = set(self.services)
        self.unknown_reported: set[str] = set()

    def _known(self, serial: str) -> bool:
        if serial in self.services:
            return True
        if serial not in self.unknown_reported:
            self.unknown_reported.add(serial)
            log.warning(
                "Unbekannter Wechselrichter verbunden: sn=%s - zum Einbinden in config.ini eintragen:\n"
                "  [INVERTERx]\n  name=...\n  sn=%s\n  deviceinstance=...\n  phase=L1\n  acposition=acinput",
                serial, serial,
            )
        return False

    # callbacks (already marshalled to the main thread)
    def on_register(self, serial: str, peer: str) -> bool:
        self._known(serial)
        return False

    def on_info(self, serial: str, info: dict) -> bool:
        if self._known(serial):
            self.services[serial].set_info(info)
        return False

    def on_telemetry(self, serial: str, tel) -> bool:
        if self._known(serial):
            self.services[serial].update(tel)
            self.last_seen[serial] = time.monotonic()
            if serial in self.offline:
                self.offline.discard(serial)
                log.info("%s liefert Daten", self.services[serial].cfg.name)
        return False

    def on_disconnect(self, serial: str) -> bool:
        return False  # wait for stale_timeout; the inverter usually reconnects quickly

    def check_stale(self) -> bool:
        now = time.monotonic()
        for serial, svc in self.services.items():
            if serial in self.offline:
                continue
            if now - self.last_seen.get(serial, 0) > self.cfg.stale_timeout:
                self.offline.add(serial)
                log.info("%s: seit %d s keine Daten -> offline", svc.cfg.name, self.cfg.stale_timeout)
                svc.set_offline()
        return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--config", default=os.path.join(HERE, "config.ini"))
    ap.add_argument("--dry-run", action="store_true", help="ohne dbus, Werte nur ins Log schreiben")
    args = ap.parse_args()

    try:
        cfg = cfgmod.load(args.config)
    except cfgmod.ConfigError as exc:
        logging.basicConfig(level=logging.INFO)
        log.error("Konfiguration: %s", exc)
        time.sleep(60)  # avoid a tight restart loop under daemontools
        return 1

    logging.basicConfig(level=cfg.loglevel, format="%(levelname)s %(name)s: %(message)s")
    log.info("dbus-foxess-micro %s, %d Wechselrichter konfiguriert", __version__, len(cfg.inverters))

    def path(p: str) -> str:
        return p if os.path.isabs(p) else os.path.join(HERE, p)

    certfile, keyfile = path(cfg.certfile), path(cfg.keyfile)
    server.ensure_certificate(certfile, keyfile)
    ssl_ctx = server.make_ssl_context(certfile, keyfile)

    from gi.repository import GLib

    if args.dry_run:
        from foxess.victron import PrintService as Service
    else:
        from dbus.mainloop.glib import DBusGMainLoop

        DBusGMainLoop(set_as_default=True)
        from foxess.victron import PvInverterService as Service

    manager = Manager(cfg, Service)

    def later(fn):
        return lambda *a: GLib.idle_add(fn, *a)

    callbacks = server.Callbacks(
        on_register=later(manager.on_register),
        on_info=later(manager.on_info),
        on_telemetry=later(manager.on_telemetry),
        on_disconnect=later(manager.on_disconnect),
    )
    srv = server.FoxServer(cfg.listen_host, cfg.listen_port, ssl_ctx, callbacks)
    srv.start()
    srv.ready.wait(10)
    if srv.error or not srv.is_alive():
        log.error("TLS-Server konnte nicht starten: %s", srv.error)
        time.sleep(30)
        return 1

    loop = GLib.MainLoop()

    def watchdog() -> bool:
        if not srv.is_alive():
            log.error("TLS-Server-Thread ist abgestuerzt - beende, daemontools startet neu")
            loop.quit()
            return False
        return manager.check_stale()

    GLib.timeout_add_seconds(STALE_CHECK_INTERVAL, watchdog)
    try:  # PyGObject >= 3.52
        from gi.repository import GLibUnix
        signal_add = GLibUnix.signal_add
    except ImportError:  # Venus OS ships an older PyGObject
        signal_add = GLib.unix_signal_add
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (loop.quit(), False)[1])

    loop.run()
    log.info("beendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
