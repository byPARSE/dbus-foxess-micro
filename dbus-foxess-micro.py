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
from foxess.i18n import t  # noqa: E402
from foxess.victron import NameTaken  # noqa: E402 - no dbus needed at import time

log = logging.getLogger("foxess")

STALE_CHECK_INTERVAL = 15
STARTUP_DELAY = int(os.environ.get("FOXESS_STARTUP_DELAY", "20"))
CONFLICT_RECHECK = 300
NAME_RETRY = 30


class Manager:
    """Maps inverter serials to their Victron services. Runs in the main thread."""

    def __init__(self, cfg: cfgmod.Config, service_factory, conflicts: dict[int, list[str]] | None = None,
                 curtail=None) -> None:
        self.cfg = cfg
        self.curtail = curtail           # CurtailService or None
        conflicts = conflicts or {}
        self.blocked = {inv.sn: inv for inv in cfg.inverters if inv.deviceinstance in conflicts}
        for inv in self.blocked.values():
            log.error(t("main.instance_taken", section=inv.section, instance=inv.deviceinstance,
                        owner=", ".join(conflicts[inv.deviceinstance])))
        self.factory = service_factory
        self.services: dict = {}
        self.pending: dict = {}  # sn -> InverterConfig whose dbus name is still taken
        self.last_seen: dict[str, float] = {}
        self.offline: set[str] = set()
        self.unknown_reported: set[str] = set()
        for inv in cfg.inverters:
            if inv.sn not in self.blocked:
                self._create(inv)

    def _create(self, inv) -> bool:
        try:
            self.services[inv.sn] = self.factory(inv)
        except NameTaken as exc:
            if inv.sn not in self.pending:
                log.error(t("main.name_taken", section=inv.section, name=exc.name, owner=exc.owner,
                            seconds=NAME_RETRY))
            self.pending[inv.sn] = inv
            return False
        self.offline.add(inv.sn)
        if self.curtail is not None:
            self.curtail.add_inverter(inv.sn, inv.name, inv.maxpower, self.services[inv.sn])
        if self.pending.pop(inv.sn, None) is not None:
            log.info(t("main.name_free", section=inv.section))
        return True

    def retry_pending(self) -> bool:
        for inv in list(self.pending.values()):
            self._create(inv)
        return True

    def _known(self, serial: str) -> bool:
        if serial in self.services:
            return True
        if serial in self.blocked or serial in self.pending:
            return False  # already reported
        if serial not in self.unknown_reported:
            self.unknown_reported.add(serial)
            log.warning(t("main.unknown", serial=serial))
        return False

    # callbacks (already marshalled to the main thread)
    def on_register(self, serial: str, peer: str) -> bool:
        if self._known(serial) and self.curtail is not None:
            self.curtail.core.session_started(serial)
        return False

    def on_info(self, serial: str, info: dict) -> bool:
        if self._known(serial):
            self.services[serial].set_info(info)
            if self.curtail is not None:
                from foxess.victron import rated_power
                inv = self.services[serial].cfg
                self.curtail.core.set_info(serial, info.get("model", ""), info.get("firmware", ""),
                                           inv.maxpower or rated_power(info.get("model", "")))
        return False

    def on_telemetry(self, serial: str, tel) -> bool:
        if log.isEnabledFor(logging.DEBUG):
            log.debug("%s telemetry: AC %d W %.1f V %.2f A %.2f Hz, PV %d W [%s], %.1f C, %.3f kWh, state %d",
                      serial, tel.ac_power, tel.ac_voltage, tel.ac_current, tel.ac_frequency, tel.pv_power,
                      " ".join(f"{s.voltage:.1f}V/{s.power}W" for s in tel.strings), tel.temperature,
                      tel.energy_total, tel.state)
        if self._known(serial):
            self.services[serial].update(tel)
            self.last_seen[serial] = time.monotonic()
            if serial in self.offline:
                self.offline.discard(serial)
                log.info(t("main.data", name=self.services[serial].cfg.name))
            if self.curtail is not None:
                self.curtail.core.data_received(serial)
        return False

    def on_disconnect(self, serial: str) -> bool:
        # values: wait for stale_timeout, the inverter usually reconnects quickly
        if serial in self.services and self.curtail is not None:
            self.curtail.core.disconnected(serial)
        return False

    def check_stale(self) -> bool:
        now = time.monotonic()
        for serial, svc in self.services.items():
            if serial in self.offline:
                continue
            if now - self.last_seen.get(serial, 0) > self.cfg.stale_timeout:
                self.offline.add(serial)
                log.info(t("main.stale", name=svc.cfg.name, seconds=self.cfg.stale_timeout))
                svc.set_offline()
        return True


def self_check(cfg: cfgmod.Config, cfg_path: str) -> int:
    """Validate an installation without starting the service (used by update.sh)."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        from foxess import protocol, telemetry, victron  # noqa: F401 - import check
        import ssl  # noqa: F401

        def path(p: str) -> str:
            return p if os.path.isabs(p) else os.path.join(HERE, p)

        certfile, keyfile = path(cfg.certfile), path(cfg.keyfile)
        server.ensure_certificate(certfile, keyfile)
        server.make_ssl_context(certfile, keyfile)
    except Exception as exc:  # noqa: BLE001
        log.error(t("main.check_failed", error=exc))
        return 1
    print(t("main.check_ok", version=__version__, count=len(cfg.inverters), path=cfg_path))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--config", default=os.path.join(HERE, "config.ini"))
    ap.add_argument("--dry-run", action="store_true", help=t("main.help_dry_run"))
    ap.add_argument("--check", action="store_true",
                    help=t("main.help_check"))
    args = ap.parse_args()

    try:
        cfg = cfgmod.load(args.config)
    except cfgmod.ConfigError as exc:
        logging.basicConfig(level=logging.INFO)
        log.error(t("cfg.error", error=exc))
        if not args.check:
            time.sleep(60)  # avoid a tight restart loop under daemontools
        return 1

    if args.check:
        return self_check(cfg, args.config)

    logging.basicConfig(level=cfg.loglevel, format="%(levelname)s %(name)s: %(message)s")
    for handler in logging.getLogger().handlers:   # the diagnose log may raise "foxess" to DEBUG,
        handler.setLevel(cfg.loglevel)             # the normal log keeps its level
    log.info(t("main.start", version=__version__))
    log.info(t("main.configured", count=len(cfg.inverters)))

    def path(p: str) -> str:
        return p if os.path.isabs(p) else os.path.join(HERE, p)

    certfile, keyfile = path(cfg.certfile), path(cfg.keyfile)
    server.ensure_certificate(certfile, keyfile)
    ssl_ctx = server.make_ssl_context(certfile, keyfile)

    from gi.repository import GLib

    conflicts: dict[int, list[str]] = {}
    if args.dry_run:
        from foxess.victron import PrintService as Service
    else:
        from dbus.mainloop.glib import DBusGMainLoop

        DBusGMainLoop(set_as_default=True)
        from foxess.victron import PvInverterService as Service, instance_conflicts

        # Other drivers may still be starting after a reboot: give them a moment.
        time.sleep(STARTUP_DELAY)
        conflicts = instance_conflicts([inv.deviceinstance for inv in cfg.inverters])

    curtail = None
    if not args.dry_run:
        # Feed-in curtailment (§9 EEG) by a GX digital input; never fatal for the inverters
        try:
            from foxess.curtail import CurtailService

            curtail = CurtailService(store=HERE.rstrip("/") + ".curtail.json")
            for inv in cfg.inverters:      # all of them, so each gets its limit setting
                curtail.core.add_inverter(inv.sn, inv.name, inv.maxpower)
        except Exception as exc:  # noqa: BLE001
            log.warning(t("cur.service_failed", error=exc), exc_info=True)

    manager = Manager(cfg, Service, conflicts, curtail=curtail)
    if not manager.services and not manager.pending:
        log.error(t("main.none_registered"))

    def later(fn):
        return lambda *a: GLib.idle_add(fn, *a)

    callbacks = server.Callbacks(
        on_register=later(manager.on_register),
        on_info=later(manager.on_info),
        on_telemetry=later(manager.on_telemetry),
        on_disconnect=later(manager.on_disconnect),
    )
    srv = server.FoxServer(cfg.listen_host, cfg.listen_port, ssl_ctx, callbacks)
    if curtail is not None:
        curtail.server = srv
    srv.start()
    srv.ready.wait(10)
    if srv.error or not srv.is_alive():
        log.error(t("main.tls_failed", error=srv.error))
        time.sleep(30)
        return 1

    loop = GLib.MainLoop()

    def watchdog() -> bool:
        if not srv.is_alive():
            log.error(t("main.tls_died"))
            loop.quit()
            return False
        return manager.check_stale()

    GLib.timeout_add_seconds(STALE_CHECK_INTERVAL, watchdog)
    GLib.timeout_add_seconds(NAME_RETRY, manager.retry_pending)

    if not args.dry_run:
        ours = {svc.cfg.deviceinstance: svc.cfg for svc in manager.services.values()}

        def recheck_conflicts() -> bool:
            try:
                for inst, names in instance_conflicts(list(ours)).items():
                    log.warning(t("main.instance_conflict_later", section=ours[inst].section, instance=inst,
                                    owner=", ".join(names)))
            except Exception:  # noqa: BLE001 - diagnostics must never stop the service
                log.debug(t("main.recheck_failed"), exc_info=True)
            return True

        GLib.timeout_add_seconds(CONFLICT_RECHECK, recheck_conflicts)

        # com.victronenergy.foxessmicro: update check / one-click update from the GUI and
        # the feed-in curtailment; never fatal for the inverters
        try:
            from foxess.updater import UpdateService
            from foxess.victron import open_management_service

            from foxess.diag import DiagService

            updater = UpdateService(auto_check=cfg.update_check)

            def diag_summary() -> str:
                now = time.monotonic()
                lines = [f"{svc.cfg.name} ({sn}): last data "
                         + (f"{now - manager.last_seen[sn]:.0f} s ago" if sn in manager.last_seen else "never")
                         + (", offline" if sn in manager.offline else "")
                         for sn, svc in manager.services.items()]
                if curtail is not None:
                    lines.append(curtail.core.diagnose())
                return "\n".join(lines)

            diag = DiagService(HERE.rstrip("/") + ".diag", diag_summary)
            parts = [updater, diag] + ([curtail] if curtail is not None else [])
            mgmt_svc, mgmt_bus = open_management_service(parts)
            for part in parts:
                try:
                    part.start(mgmt_svc, mgmt_bus)
                except Exception as exc:  # noqa: BLE001
                    log.warning(t("main.part_failed", part=type(part).__name__, error=exc), exc_info=True)
        except Exception as exc:  # noqa: BLE001
            log.warning(t("upd.service_failed", error=exc), exc_info=True)
    try:  # PyGObject >= 3.52
        from gi.repository import GLibUnix
        signal_add = GLibUnix.signal_add
    except ImportError:  # Venus OS ships an older PyGObject
        signal_add = GLib.unix_signal_add
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (loop.quit(), False)[1])

    loop.run()
    log.info(t("main.stopped"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
