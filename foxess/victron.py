"""Victron Venus OS dbus service: one com.victronenergy.pvinverter per inverter."""

from __future__ import annotations

import logging
import os
import re
import sys

from . import __version__
from .config import InverterConfig
from .i18n import t
from .telemetry import STATE_RUNNING, Telemetry

log = logging.getLogger("foxess.victron")

# velib_python ships with Venus OS; prefer a bundled copy if present.
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (
    os.path.join(_HERE, "..", "ext", "velib_python"),
    "/opt/victronenergy/dbus-systemcalc-py/ext/velib_python",
    "/opt/victronenergy/vrmlogger/ext/velib_python",
):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(1, _p)

# Victron pvinverter /StatusCode values (Fronius convention)
STATUS_RUNNING = 7
STATUS_STANDBY = 8
STATUS_ERROR = 10

PRODUCT_ID = 0xFFFF       # no official Victron product id for third-party inverters


def _unit(suffix: str):
    return lambda path, value: f"{value}{suffix}" if value is not None else ""


_W = _unit(" W")
_V = _unit(" V")
_A = _unit(" A")
_KWH = _unit(" kWh")
_HZ = _unit(" Hz")
_C = _unit(" °C")


def _new_bus():
    """Each service needs its own bus connection (all use the same object paths)."""
    import dbus

    kind = dbus.bus.BUS_SESSION if os.environ.get("FOXESS_DBUS_SESSION") else dbus.bus.BUS_SYSTEM
    return dbus.bus.BusConnection(kind)


OWN_PREFIX = "com.victronenergy.pvinverter.foxess_"
MGMT_SERVICE = "com.victronenergy.foxessmicro"   # update + feed-in curtailment (instance 0)


def rated_power(model: str) -> int | None:
    """Rated AC power from the model name: Q1-2400-E -> 2400."""
    m = re.search(r"-(\d{3,5})", model or "")
    return int(m.group(1)) if m else None


def open_management_service(parts) -> tuple:
    """com.victronenergy.foxessmicro: every part adds its paths, then it is registered.

    Returns (service, bus); afterwards call part.start(service, bus).
    """
    from vedbus import VeDbusService  # noqa: PLC0415

    bus = _new_bus()
    try:
        svc = VeDbusService(MGMT_SERVICE, bus=bus, register=False)
        late = True
    except TypeError:
        svc = _claim(lambda: VeDbusService(MGMT_SERVICE, bus=bus), MGMT_SERVICE, bus)
        late = False
    svc.add_path("/Mgmt/ProcessName", "dbus-foxess-micro")
    svc.add_path("/Mgmt/ProcessVersion", __version__)
    svc.add_path("/Mgmt/Connection", "dbus-foxess-micro")
    svc.add_path("/DeviceInstance", 0)   # MQTT topic N/<id>/foxessmicro/0/...
    for part in parts:
        part.add_paths(svc)
    if late:
        _claim(svc.register, MGMT_SERVICE, bus)
    return svc, bus


def used_device_instances(exclude_prefix: str = OWN_PREFIX) -> dict[int, list[str]]:
    """DeviceInstance -> dbus services that already use it (all Victron services)."""
    import dbus

    bus = _new_bus()
    used: dict[int, list[str]] = {}
    try:
        names = [str(n) for n in bus.list_names()]
        for name in names:
            if not name.startswith("com.victronenergy.") or name.startswith(exclude_prefix):
                continue
            if name == MGMT_SERVICE:   # our own update/curtailment service (instance 0)
                continue
            try:
                obj = bus.get_object(name, "/DeviceInstance", introspect=False)
                value = obj.GetValue(dbus_interface="com.victronenergy.BusItem", timeout=2)
            except dbus.exceptions.DBusException:
                continue  # service without /DeviceInstance (settings, system, ...)
            try:
                used.setdefault(int(value), []).append(name)
            except (TypeError, ValueError):
                continue
    finally:
        _close(bus)
    return used


def instance_conflicts(wanted: list[int], exclude_prefix: str = OWN_PREFIX) -> dict[int, list[str]]:
    used = used_device_instances(exclude_prefix)
    return {i: used[i] for i in wanted if i in used}


class NameTaken(Exception):
    """The dbus name of an inverter is already owned by another process."""

    def __init__(self, name: str, pid: int | None) -> None:
        super().__init__(name)
        self.name = name
        self.pid = pid

    @property
    def owner(self) -> str:
        if self.pid is None:
            return "?"
        try:
            with open(f"/proc/{self.pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            cmd = ""
        return f"pid {self.pid}" + (f" ({cmd})" if cmd else "")


def owner_pid(name: str) -> int | None:
    """PID of the process owning a dbus name, or None."""
    try:
        bus = _new_bus()
        try:
            obj = bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus", introspect=False)
            return int(obj.GetConnectionUnixProcessID(name, dbus_interface="org.freedesktop.DBus"))
        finally:
            _close(bus)
    except Exception:  # noqa: BLE001 - diagnostics only
        return None


def _close(bus) -> None:
    """Close a private bus connection without libdbus calling _exit(1) on disconnect."""
    try:
        bus.set_exit_on_disconnect(False)
        bus.close()
    except Exception:  # noqa: BLE001
        pass


def _claim(fn, name: str, bus):
    """Run a dbus name registration; NameExistsException -> NameTaken (bus closed)."""
    try:
        return fn()
    except Exception as exc:
        if type(exc).__name__ != "NameExistsException":
            raise
        _close(bus)
        raise NameTaken(name, owner_pid(name)) from None


class PvInverterService:
    def __init__(self, cfg: InverterConfig, strings: int = 4) -> None:
        from vedbus import VeDbusService  # noqa: PLC0415 - only available on Venus OS

        self.cfg = cfg
        self.strings = strings
        name = "com.victronenergy.pvinverter.foxess_" + re.sub(r"[^A-Za-z0-9_]", "_", cfg.sn)
        bus = _new_bus()
        try:
            svc = VeDbusService(name, bus=bus, register=False)
            late_register = True
        except TypeError:  # older velib without the register argument
            svc = _claim(lambda: VeDbusService(name, bus=bus), name, bus)
            late_register = False
        self.svc = svc

        svc.add_path("/Mgmt/ProcessName", "dbus-foxess-micro")
        svc.add_path("/Mgmt/ProcessVersion", __version__)
        svc.add_path("/Mgmt/Connection", "FoxESS TCP/14431")
        svc.add_path("/DeviceInstance", cfg.deviceinstance)
        svc.add_path("/ProductId", PRODUCT_ID)
        svc.add_path("/ProductName", "FoxESS Micro Inverter")
        svc.add_path("/CustomName", cfg.name)
        svc.add_path("/FirmwareVersion", None)
        svc.add_path("/HardwareVersion", None)
        svc.add_path("/Serial", cfg.sn)
        svc.add_path("/Connected", 0)
        svc.add_path("/Position", cfg.position)
        svc.add_path("/StatusCode", STATUS_STANDBY)
        svc.add_path("/ErrorCode", 0)
        svc.add_path("/UpdateIndex", 0)

        svc.add_path("/Ac/Power", None, gettextcallback=_W)
        svc.add_path("/Ac/Energy/Forward", None, gettextcallback=_KWH)
        svc.add_path("/Ac/MaxPower", cfg.maxpower, gettextcallback=_W)
        svc.add_path("/Ac/Frequency", None, gettextcallback=_HZ)
        for ph in ("L1", "L2", "L3"):
            svc.add_path(f"/Ac/{ph}/Voltage", None, gettextcallback=_V)
            svc.add_path(f"/Ac/{ph}/Current", None, gettextcallback=_A)
            svc.add_path(f"/Ac/{ph}/Power", None, gettextcallback=_W)
            svc.add_path(f"/Ac/{ph}/Energy/Forward", None, gettextcallback=_KWH)

        # Not part of the Victron pvinverter standard, but readable via
        # dbus / MQTT / Node-RED: per MPPT input values and temperature.
        # Inputs PV1..PV4 are /Pv/0../Pv/3, as Victron numbers trackers: vrmlogger
        # sends /Pv/0..3/V and /P of a pvinverter to VRM (custom widgets).
        # Active power limit of the inverter (% of its rated power), as read or
        # set by the feed-in curtailment (foxess/curtail.py); Supported = can be set.
        svc.add_path("/PowerLimit/Percent", None, gettextcallback=_unit(" %"))
        svc.add_path("/PowerLimit/Supported", 0)    # 0 only read, 1 verified, 2 experimental
        svc.add_path("/PowerLimit/Original", None, gettextcallback=_unit(" %"))
        svc.add_path("/Temperature", None, gettextcallback=_C)
        svc.add_path("/Pv/Power", None, gettextcallback=_W)
        for i in range(strings):
            svc.add_path(f"/Pv/{i}/V", None, gettextcallback=_V)
            svc.add_path(f"/Pv/{i}/I", None, gettextcallback=_A)
            svc.add_path(f"/Pv/{i}/P", None, gettextcallback=_W)

        if late_register:
            _claim(svc.register, name, bus)
        log.info(t("vic.ready", name=name, instance=cfg.deviceinstance, phase=cfg.phase, position=cfg.acposition))

    # ------------------------------------------------------------------ #
    def set_info(self, info: dict) -> None:
        with self.svc as s:
            if info.get("firmware"):
                s["/FirmwareVersion"] = info["firmware"]
            if info.get("model"):
                s["/HardwareVersion"] = info["model"]
                s["/ProductName"] = f"FoxESS {info['model']}"
                if self.cfg.maxpower is None and rated_power(info["model"]):
                    s["/Ac/MaxPower"] = rated_power(info["model"])

    def set_power_limit(self, percent, writable: int, original) -> None:
        with self.svc as s:
            s["/PowerLimit/Percent"] = percent
            s["/PowerLimit/Supported"] = writable
            s["/PowerLimit/Original"] = original

    def update(self, tel: Telemetry) -> None:
        phases = ("L1", "L2", "L3") if self.cfg.phase == "3P" else (self.cfg.phase,)
        n = len(phases)
        power = max(tel.ac_power, 0)
        with self.svc as s:
            s["/Connected"] = 1
            s["/StatusCode"] = STATUS_RUNNING if tel.state == STATE_RUNNING else STATUS_STANDBY
            s["/Ac/Power"] = power
            s["/Ac/Energy/Forward"] = tel.energy_total
            s["/Ac/Frequency"] = tel.ac_frequency
            for ph in ("L1", "L2", "L3"):
                if ph in phases:
                    s[f"/Ac/{ph}/Voltage"] = tel.ac_voltage
                    s[f"/Ac/{ph}/Current"] = round(tel.ac_current / n, 3)
                    s[f"/Ac/{ph}/Power"] = round(power / n)
                    s[f"/Ac/{ph}/Energy/Forward"] = round(tel.energy_total / n, 3)
                else:
                    s[f"/Ac/{ph}/Voltage"] = None
                    s[f"/Ac/{ph}/Current"] = None
                    s[f"/Ac/{ph}/Power"] = None
                    s[f"/Ac/{ph}/Energy/Forward"] = None
            s["/Temperature"] = tel.temperature
            s["/Pv/Power"] = tel.pv_power
            for i in range(self.strings):
                st = tel.strings[i] if i < len(tel.strings) else None
                s[f"/Pv/{i}/V"] = st.voltage if st else None
                s[f"/Pv/{i}/I"] = st.current if st else None
                s[f"/Pv/{i}/P"] = st.power if st else None
            s["/UpdateIndex"] = (s["/UpdateIndex"] + 1) % 256

    def set_offline(self) -> None:
        """No telemetry for a while (night, Wi-Fi gone): report 0 W, keep energy."""
        phases = ("L1", "L2", "L3") if self.cfg.phase == "3P" else (self.cfg.phase,)
        with self.svc as s:
            s["/Connected"] = 0
            s["/StatusCode"] = STATUS_STANDBY
            s["/Ac/Power"] = 0
            for ph in phases:
                s[f"/Ac/{ph}/Power"] = 0
                s[f"/Ac/{ph}/Current"] = 0
            s["/Pv/Power"] = 0
            for i in range(self.strings):
                if s[f"/Pv/{i}/V"] is not None:   # only inputs the inverter has
                    s[f"/Pv/{i}/P"] = 0
                    s[f"/Pv/{i}/I"] = 0


class PrintService:
    """Stand-in for PvInverterService when running with --dry-run (no dbus)."""

    def __init__(self, cfg: InverterConfig, strings: int = 4) -> None:
        self.cfg = cfg

    def set_info(self, info: dict) -> None:
        log.info("[%s] Info: %s", self.cfg.name, info)

    def update(self, tel: Telemetry) -> None:
        pv = "  ".join(f"PV{i + 1} {s.voltage:.1f}V {s.current:.2f}A {s.power}W" for i, s in enumerate(tel.strings))
        log.info(
            "[%s] AC %d W %.1f V %.2f A %.2f Hz | %.1f °C | %.3f kWh | Status %d | %s",
            self.cfg.name, tel.ac_power, tel.ac_voltage, tel.ac_current, tel.ac_frequency,
            tel.temperature, tel.energy_total, tel.state, pv,
        )

    def set_offline(self) -> None:
        log.info("[%s] offline", self.cfg.name)

    def set_power_limit(self, percent, writable: int, original) -> None:
        pass
