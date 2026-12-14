"""Power limits of the FoxESS inverters: a permanent limit per inverter and the
feed-in curtailment of German §9 EEG on top of it.

Permanent limit: set per inverter in watts (GUI: the inverter's device page).
0 W = leave the inverter's own limit as it is.

Feed-in curtailment: the grid operator's control box (ripple control receiver /
FNN Steuerbox) closes a contact. Victron's own §9 function (AUX1 of the first
MultiPlus) only stops the feed-in of DC-coupled PV, not of AC-coupled inverters
like these. Wired to a GX digital input as well (type "Generic I/O"), the same
signal lets this service bring the FoxESS inverters down to a set total power,
split in proportion to their normal limits and never above them.

The limit is the inverter's own active power limit (% of its rated power, Modbus
register 0xCA5A). The value found in the inverter is read first and kept as its
"original" limit (e.g. 800 W for a balcony plant): without a permanent limit and
without curtailment the inverter gets it back. Writing is done where it is
verified (protocol.supports_power_limit) and, if switched on as experimental, on
other models whose register reads a plausible 0..100. Every write is read back.

CurtailCore holds the logic and is tested without dbus; CurtailService connects
it to localsettings, the digital input and the inverters.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from dataclasses import dataclass
from typing import Callable

from . import protocol
from .i18n import t

log = logging.getLogger("foxess.curtail")

SETTINGS_PREFIX = "/Settings/FoxEssMicro/Curtail"
SETTING_UNTESTED = "/Settings/FoxEssMicro/PowerLimitUntested"
INPUTS = 4                 # GX devices have 2 (Ekrano, Cerbo-S) to 4 (Cerbo) digital inputs
GENERIC_IO = 10            # dbus-digitalinputs input type "Generic I/O"
POLL = 1                   # seconds between two looks at the input
STARTUP_GRACE = 15         # seconds after the start before an unreadable input is reported
RETRY = 30                 # seconds before a failed command is repeated

STATE_OFF = 0              # curtailment switched off
STATE_STANDBY = 1          # no signal: inverters at their normal limit
STATE_ACTIVE = 2           # signal: inverters curtailed
STATE_NO_INPUT = 3         # curtailment on, but the digital input cannot be read

ACTIVE_WHEN_CLOSED = 0
ACTIVE_WHEN_OPEN = 1

WRITE_NO = 0               # /PowerLimit/Supported: only read
WRITE_VERIFIED = 1         # verified model (M1 >= 1.80)
WRITE_EXPERIMENTAL = 2     # other model, experimental switch on


def inverter_setting(serial: str) -> str:
    """localsettings path of an inverter's permanent limit (W)."""
    return "/Settings/FoxEssMicro/Inverter/" + re.sub(r"[^A-Za-z0-9_]", "_", serial) + "/PowerLimit"


@dataclass
class Inverter:
    serial: str
    name: str
    model: str = ""
    firmware: str = ""
    maxpower: int | None = None  # rated power (W)
    limit_w: int = 0             # permanent limit set by the user (W), 0 = none
    connected: bool = False      # a session is open and has sent data
    # per session
    read_done: bool = False
    current: int | None = None   # register value as last read or written (%)
    busy: bool = False
    retry_at: float = 0.0
    error: str = ""
    # persisted
    base: int | None = None      # the inverter's original limit (%)
    written: int | None = None   # our value while it is in the inverter (None = original)

    @property
    def verified(self) -> bool:
        return protocol.supports_power_limit(self.model, self.firmware)

    def percent(self, watts: float) -> int | None:
        if not self.maxpower:
            return None
        return max(0, min(100, math.floor(watts * 100 / self.maxpower)))


@dataclass
class Settings:
    enabled: bool = False
    input: int = 1
    active_when: int = ACTIVE_WHEN_CLOSED
    power: int = 0


class CurtailCore:
    """Decides and sends the power limit of every inverter.

    send(serial, function, address, value, done): sends a Modbus command, done(CommandResult)
    must be called in the same thread as this object (the service marshals it).
    publish(path, value): status on com.victronenergy.foxessmicro.
    publish_inverter(serial, current, writable, original): status on the inverter's service.
    """

    def __init__(self, send, publish, publish_inverter=lambda *a: None, store: str | None = None,
                 now: Callable[[], float] = time.monotonic) -> None:
        self.send = send
        self.publish = publish
        self.publish_inverter = publish_inverter
        self.store = store
        self.now = now
        self.settings = Settings()
        self.untested = False                 # write on models that are not verified
        self.contact: bool | None = None      # True = closed, None = input not readable
        self.inverters: dict[str, Inverter] = {}
        self._saved = self._load()
        self._last_state: int | None = None

    # --------------------------------------------------------------- inputs
    def add_inverter(self, serial: str, name: str, maxpower: int | None = None) -> None:
        inv = Inverter(serial, name, maxpower=maxpower)
        saved = self._saved.get(serial, {})
        inv.base, inv.written = saved.get("base"), saved.get("written")
        self.inverters[serial] = inv

    def set_info(self, serial: str, model: str = "", firmware: str = "", maxpower: int | None = None) -> None:
        inv = self.inverters.get(serial)
        if inv is None:
            return
        inv.model = model or inv.model
        inv.firmware = firmware or inv.firmware
        if maxpower:
            inv.maxpower = maxpower
        self.step()

    def set_limit(self, serial: str, watts: int) -> None:
        inv = self.inverters.get(serial)
        if inv is not None and inv.limit_w != max(0, int(watts or 0)):
            inv.limit_w = max(0, int(watts or 0))
            self.step()

    def set_untested(self, on: bool) -> None:
        if on != self.untested:
            self.untested = on
            self.step()

    def session_started(self, serial: str) -> None:
        """New connection (morning, Wi-Fi back): read the register again before touching it."""
        inv = self.inverters.get(serial)
        if inv is None:
            return
        inv.connected = False
        inv.read_done = False
        inv.current = None
        inv.busy = False
        inv.retry_at = 0.0

    def data_received(self, serial: str) -> None:
        inv = self.inverters.get(serial)
        if inv is not None and not inv.connected:
            inv.connected = True
            self.step()

    def disconnected(self, serial: str) -> None:
        inv = self.inverters.get(serial)
        if inv is not None:
            inv.connected = False
            self.step()

    def set_settings(self, settings: Settings) -> None:
        self.settings = settings
        self.step()

    def set_contact(self, contact: bool | None) -> None:
        if contact != self.contact:
            self.contact = contact
            self.step()

    # ---------------------------------------------------------------- logic
    @property
    def active(self) -> bool:
        s = self.settings
        if not s.enabled or self.contact is None:
            return False
        return self.contact == (s.active_when == ACTIVE_WHEN_CLOSED)

    @property
    def state(self) -> int:
        if not self.settings.enabled:
            return STATE_OFF
        if self.contact is None:
            return STATE_NO_INPUT
        return STATE_ACTIVE if self.active else STATE_STANDBY

    def writable(self, inv: Inverter) -> int:
        if inv.verified:
            return WRITE_VERIFIED
        # experimental: only if the register held a plausible percentage
        if self.untested and inv.base is not None and 0 <= inv.base <= 100:
            return WRITE_EXPERIMENTAL
        return WRITE_NO

    def normal(self, inv: Inverter) -> int | None:
        """Limit (%) without curtailment: the permanent limit, else the original one."""
        if inv.limit_w > 0:
            return inv.percent(inv.limit_w)
        return inv.base

    def factor(self) -> float | None:
        """Share of the normal limits that §9 leaves (1.0 = no curtailment)."""
        if not self.active:
            return 1.0
        normal_w = 0.0
        for inv in self.inverters.values():
            if self.writable(inv) and inv.maxpower:
                n = self.normal(inv)
                normal_w += inv.maxpower * (100 if n is None else n) / 100
        if normal_w <= 0:
            return None
        return min(1.0, self.settings.power / normal_w)

    def desired(self, inv: Inverter) -> int | None:
        """Register value this inverter should have now; None = leave it alone."""
        n = self.normal(inv)
        f = self.factor()
        if self.active and f is not None:
            return math.floor((100 if n is None else n) * f)
        if n is not None:
            return n
        return 100 if inv.written is not None else None    # original unknown, ours still in

    def step(self) -> None:
        for inv in self.inverters.values():
            if not inv.connected or inv.busy or self.now() < inv.retry_at:
                continue
            if not inv.read_done:
                self._read(inv)
                continue
            if not self.writable(inv):
                continue
            want = self.desired(inv)
            if want is not None and want != inv.current:
                self._write(inv, want)
        self._publish()

    def _read(self, inv: Inverter) -> None:
        inv.busy = True

        def done(res: protocol.CommandResult) -> None:
            inv.busy = False
            if not res.ok:
                inv.error = res.error
                inv.retry_at = self.now() + RETRY
                log.warning(t("cur.read_failed", name=inv.name, error=res.error))
                self._publish()
                return
            inv.read_done, inv.error, inv.current = True, "", res.value
            if inv.written is not None and res.value == inv.written and inv.base is not None:
                pass                     # our value is still in the inverter: keep the original
            else:
                inv.base, inv.written = res.value, None
                self._save()
            log.info(t("cur.read", name=inv.name, model=inv.model or "?", value=res.value))
            self.step()

        self.send(inv.serial, protocol.FN_READ_HOLDING, protocol.REG_POWER_LIMIT, 1, done)

    def _write(self, inv: Inverter, value: int) -> None:
        inv.busy = True

        def failed(error: str) -> None:
            inv.busy = False
            inv.error = error
            inv.retry_at = self.now() + RETRY
            log.warning(t("cur.write_failed", name=inv.name, value=value, error=error))
            self._publish()

        def read_back(res: protocol.CommandResult) -> None:
            if not res.ok:
                failed(res.error)
                return
            if res.value != value:
                inv.current = res.value
                failed(t("cur.not_taken", value=res.value))
                return
            inv.busy = False
            inv.error, inv.current = "", value
            inv.written = None if value == inv.base else value
            self._save()
            log.info(t("cur.set", name=inv.name, value=value, watts=round((inv.maxpower or 0) * value / 100),
                       why=self._why(inv)))
            self.step()

        def written(res: protocol.CommandResult) -> None:
            if not res.ok:
                failed(res.error)
                return
            self.send(inv.serial, protocol.FN_READ_HOLDING, protocol.REG_POWER_LIMIT, 1, read_back)

        self.send(inv.serial, protocol.FN_WRITE_SINGLE, protocol.REG_POWER_LIMIT, value, written)

    def _why(self, inv: Inverter) -> str:
        if self.active:
            return t("cur.why_curtail", power=self.settings.power)
        if inv.limit_w > 0:
            return t("cur.why_limit", watts=inv.limit_w)
        return t("cur.why_original")

    # --------------------------------------------------------------- output
    def summary(self) -> str:
        parts = []
        for inv in self.inverters.values():
            if inv.error:
                parts.append(t("cur.inv_error", name=inv.name, error=inv.error))
            elif not inv.connected:
                parts.append(t("cur.inv_offline", name=inv.name))
            elif not inv.read_done:
                parts.append(t("cur.inv_reading", name=inv.name))
            elif not self.writable(inv):
                parts.append(t("cur.inv_unsupported", name=inv.name, model=inv.model or "?",
                               firmware=inv.firmware or "?", value=inv.current))
            else:
                parts.append(t("cur.inv_limit", name=inv.name, value=inv.current,
                               watts=round((inv.maxpower or 0) * (inv.current or 0) / 100)))
        return "; ".join(parts)

    def diagnose(self) -> str:
        """Detailed state for the diagnose page / export (English, for the developer)."""
        st = self.settings
        lines = [f"Feed-in limit: state {self.state} (0 off, 1 ready, 2 active, 3 no input), enabled {int(st.enabled)}, "
                 f"input {st.input}, active when {'open' if st.active_when else 'closed'}, power {st.power} W, "
                 f"contact {self.contact}, untested models {int(self.untested)}"]
        for inv in self.inverters.values():
            lines.append(f"{inv.name} ({inv.serial}): {inv.model or '?'} fw {inv.firmware or '?'}, "
                         f"rated {inv.maxpower} W, connected {int(inv.connected)}, read {int(inv.read_done)}, "
                         f"register {inv.current} %, original {inv.base} %, ours {inv.written} %, "
                         f"permanent {inv.limit_w} W, writable {self.writable(inv)}, "
                         f"wanted {self.desired(inv) if inv.read_done else '-'} %, error {inv.error or '-'}")
        return "\n".join(lines)

    def _publish(self) -> None:
        state = self.state
        if state != self._last_state:
            if self._last_state is not None or state == STATE_ACTIVE:
                log.info(t(f"cur.state{state}", input=self.settings.input, power=self.settings.power))
            self._last_state = state
        active = state == STATE_ACTIVE
        f = self.factor()
        self.publish("/Curtail/State", state)
        self.publish("/Curtail/Contact", None if self.contact is None else int(self.contact))
        self.publish("/Curtail/Power", self.settings.power if active else None)
        self.publish("/Curtail/Percent", round(f * 100) if active and f is not None else None)
        self.publish("/Curtail/Message", self.summary())
        for inv in self.inverters.values():
            self.publish_inverter(inv.serial, inv.current, self.writable(inv), inv.base)

    # ---------------------------------------------------------- persistence
    def _load(self) -> dict:
        if not self.store:
            return {}
        try:
            with open(self.store, encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        if not self.store:
            return
        data = {s: {"base": i.base, "written": i.written} for s, i in self.inverters.items()
                if i.base is not None or i.written is not None}
        try:
            tmp = self.store + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self.store)
        except OSError as exc:
            log.warning(t("cur.store_failed", error=exc))


class CurtailService:
    """dbus side: settings, the digital input, status paths on com.victronenergy.foxessmicro."""

    SETTINGS = {
        "enabled": [SETTINGS_PREFIX + "/Enabled", 0, 0, 1],
        "input": [SETTINGS_PREFIX + "/Input", 1, 1, INPUTS],
        "active_when": [SETTINGS_PREFIX + "/ActiveWhen", ACTIVE_WHEN_CLOSED, 0, 1],
        "power": [SETTINGS_PREFIX + "/Power", 0, 0, 100000],
        "untested": [SETTING_UNTESTED, 0, 0, 1],
    }

    def __init__(self, store: str, server=None) -> None:
        self.server = server            # set once the TLS server exists
        self.svc = None
        self.core = CurtailCore(self._send, self._publish, self._publish_inverter, store=store)
        self.inverter_services: dict = {}
        self.limit_keys: dict[str, str] = {}     # settings key -> serial

    def add_paths(self, svc) -> None:
        for path, value in (("/Curtail/State", STATE_OFF), ("/Curtail/Contact", None), ("/Curtail/Power", None),
                            ("/Curtail/Percent", None), ("/Curtail/Message", ""), ("/Curtail/InputType", None)):
            svc.add_path(path, value)
        svc.add_path("/Curtail/SetGenericIO", 0, writeable=True, onchangecallback=self._on_write)

    def start(self, svc, bus) -> None:
        from gi.repository import GLib
        from settingsdevice import SettingsDevice  # noqa: PLC0415

        self.GLib, self.svc, self.bus = GLib, svc, bus
        self.started = time.monotonic()
        wanted = dict(self.SETTINGS)
        for i, serial in enumerate(self.core.inverters):
            key = f"limit{i}"
            self.limit_keys[key] = serial
            wanted[key] = [inverter_setting(serial), 0, 0, 100000]
        self.settings = SettingsDevice(bus, wanted, lambda *a: self._apply_settings())
        self._apply_settings()
        GLib.timeout_add_seconds(POLL, self._poll)
        GLib.timeout_add_seconds(RETRY, lambda: (self.core.step(), True)[1])

    # inverters (called by the Manager in the main thread, before start())
    def add_inverter(self, serial: str, name: str, maxpower: int | None, service) -> None:
        self.inverter_services[serial] = service
        if serial not in self.core.inverters:
            self.core.add_inverter(serial, name, maxpower)

    def _apply_settings(self) -> None:
        s = self.settings
        for key, serial in self.limit_keys.items():
            self.core.set_limit(serial, int(s[key]))
        self.core.set_untested(bool(s["untested"]))
        self.core.set_settings(Settings(bool(s["enabled"]), int(s["input"]), int(s["active_when"]), int(s["power"])))

    def _value(self, service: str, path: str):
        try:
            obj = self.bus.get_object(service, path, introspect=False)
            return _plain(obj.GetValue(dbus_interface="com.victronenergy.BusItem", timeout=2))
        except Exception:  # noqa: BLE001 - service missing or busy
            return None

    def _poll(self) -> bool:
        if not self.core.settings.enabled:          # nothing to watch
            self.core.set_contact(None)
            return True
        n = self.core.settings.input
        input_type = self._value("com.victronenergy.settings", f"/Settings/DigitalInput/{n}/Type")
        self._publish("/Curtail/InputType", input_type)
        level = None
        if input_type == GENERIC_IO:
            level = self._value(f"com.victronenergy.digitalinput.input_{n}", "/InputState")
        if level is None and time.monotonic() - self.started < STARTUP_GRACE:
            return True                 # digital inputs may still be starting (after a reboot)
        # GX inputs are pulled up: a closed contact reads 0
        self.core.set_contact(None if level is None else level == 0)
        return True

    def _on_write(self, path: str, value) -> bool:
        if path == "/Curtail/SetGenericIO" and value == 1:
            n = self.core.settings.input
            try:
                obj = self.bus.get_object("com.victronenergy.settings", f"/Settings/DigitalInput/{n}/Type",
                                          introspect=False)
                obj.SetValue(GENERIC_IO, dbus_interface="com.victronenergy.BusItem")
                log.info(t("cur.set_generic_io", input=n))
            except Exception as exc:  # noqa: BLE001
                log.warning(t("cur.set_generic_io_failed", input=n, error=exc))
            self.GLib.idle_add(self._reset_button)
        return True

    def _reset_button(self) -> bool:
        self.svc["/Curtail/SetGenericIO"] = 0
        return False

    # core callbacks
    def _send(self, serial, function, address, value, done) -> None:
        if self.server is None:
            done(protocol.CommandResult(False, error="server not running"))
            return
        self.server.command(serial, function, address, value,
                            lambda res: self.GLib.idle_add(lambda: (done(res), False)[1]))

    def _publish(self, path: str, value) -> None:
        if self.svc is not None and self.svc[path] != value:
            self.svc[path] = value

    def _publish_inverter(self, serial: str, current, writable: int, original) -> None:
        service = self.inverter_services.get(serial)
        if service is not None and hasattr(service, "set_power_limit"):
            service.set_power_limit(current, writable, original)


def _plain(value):
    """dbus types -> int / float / str; an empty array (invalid) -> None."""
    if isinstance(value, (list, tuple)) and len(value) == 0:
        return None
    for kind in (int, float, str):
        if isinstance(value, kind):
            return kind(value)
    return value
