"""config.ini loading and validation."""

from __future__ import annotations

import configparser
import re
from dataclasses import dataclass, field

PHASES = ("L1", "L2", "L3", "3P")
POSITIONS = {"acinput": 0, "acoutput": 1, "acinput2": 2}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class InverterConfig:
    section: str
    name: str
    sn: str
    deviceinstance: int
    phase: str
    acposition: str
    maxpower: int | None = None

    @property
    def position(self) -> int:
        return POSITIONS[self.acposition]


@dataclass(frozen=True)
class Config:
    listen_host: str = "0.0.0.0"
    listen_port: int = 14431
    stale_timeout: int = 300
    loglevel: str = "INFO"
    certfile: str = "cert/foxess-cert.pem"
    keyfile: str = "cert/foxess-key.pem"
    inverters: list[InverterConfig] = field(default_factory=list)

    def by_serial(self) -> dict[str, InverterConfig]:
        return {inv.sn: inv for inv in self.inverters}


def _int(section: configparser.SectionProxy, key: str, lo: int, hi: int, default: int | None = None) -> int:
    raw = section.get(key, fallback=None)
    if raw is None or raw.strip() == "":
        if default is None:
            raise ConfigError(f"[{section.name}] '{key}' fehlt")
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"[{section.name}] '{key}' muss eine Zahl sein, ist '{raw}'") from None
    if not lo <= value <= hi:
        raise ConfigError(f"[{section.name}] '{key}' muss zwischen {lo} und {hi} liegen, ist {value}")
    return value


def load(path: str) -> Config:
    parser = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=("#", ";"))
    if not parser.read(path, encoding="utf-8"):
        raise ConfigError(f"Konfigurationsdatei nicht gefunden: {path}")

    g = parser["GLOBAL"] if parser.has_section("GLOBAL") else parser[parser.default_section]
    loglevel = g.get("loglevel", "INFO").strip().upper()
    if loglevel not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ConfigError(f"[GLOBAL] loglevel ungueltig: {loglevel}")

    inverters: list[InverterConfig] = []
    for name in parser.sections():
        if not re.fullmatch(r"INVERTER\d+", name):
            continue
        s = parser[name]
        sn = s.get("sn", "").strip()
        if not sn:
            raise ConfigError(f"[{name}] 'sn' (Seriennummer) fehlt")
        phase = s.get("phase", "L1").strip().upper()
        if phase not in PHASES:
            raise ConfigError(f"[{name}] phase muss {'/'.join(PHASES)} sein, ist '{phase}'")
        pos = s.get("acposition", "acinput").strip().lower()
        if pos not in POSITIONS:
            raise ConfigError(f"[{name}] acposition muss {'/'.join(POSITIONS)} sein, ist '{pos}'")
        maxpower = s.get("maxpower", "").strip()
        inverters.append(
            InverterConfig(
                section=name,
                name=s.get("name", name).strip() or name,
                sn=sn,
                deviceinstance=_int(s, "deviceinstance", 0, 999),
                phase=phase,
                acposition=pos,
                maxpower=_int(s, "maxpower", 1, 100000) if maxpower else None,
            )
        )

    if not inverters:
        raise ConfigError("Keine [INVERTERx]-Abschnitte in der Konfiguration")
    for attr, label in (("sn", "Seriennummer"), ("deviceinstance", "deviceinstance")):
        seen: dict = {}
        for inv in inverters:
            key = getattr(inv, attr)
            if key in seen:
                raise ConfigError(f"{label} {key} doppelt in [{seen[key]}] und [{inv.section}]")
            seen[key] = inv.section

    return Config(
        listen_host=g.get("listen_host", "0.0.0.0").strip(),
        listen_port=_int(g, "listen_port", 1, 65535, 14431),
        stale_timeout=_int(g, "stale_timeout", 60, 86400, 300),
        loglevel=loglevel,
        certfile=g.get("certfile", "cert/foxess-cert.pem").strip(),
        keyfile=g.get("keyfile", "cert/foxess-key.pem").strip(),
        inverters=inverters,
    )
