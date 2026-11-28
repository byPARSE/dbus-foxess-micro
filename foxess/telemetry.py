"""Decoder for the 238-byte FoxESS M1/Q1 telemetry payload.

Offsets and scaling from https://github.com/040medien/foxess_local_gateway
(GPL-3.0), verified there on M1-800-E and Q1-2000-E.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .protocol import TELEMETRY_LEN

STATE_STANDBY = 2
STATE_RUNNING = 4


def _u16(p: bytes, o: int) -> int:
    return int.from_bytes(p[o : o + 2], "big")


def _s16(p: bytes, o: int) -> int:
    return int.from_bytes(p[o : o + 2], "big", signed=True)


def _u32_ws(p: bytes, o: int) -> int:
    """32 bit value stored low word first."""
    return (_u16(p, o + 2) << 16) | _u16(p, o)


@dataclass(frozen=True)
class PvString:
    voltage: float
    current: float
    power: int


@dataclass(frozen=True)
class Telemetry:
    ac_power: int               # W, AC active power fed by the inverter
    ac_voltage: float           # V
    ac_current: float           # A
    ac_frequency: float         # Hz
    temperature: float          # degC
    energy_total: float         # kWh, lifetime generation
    state: int                  # 2 = standby, 4 = running
    sequence: int
    strings: list[PvString] = field(default_factory=list)

    @property
    def pv_power(self) -> int:
        return sum(s.power for s in self.strings)


# (voltage, current, power) offsets of PV1..PV4
_STRING_OFFSETS = ((36, 38, 40), (42, 44, 46), (48, 50, 52), (54, 56, 58))


def decode(payload: bytes, model: str = "") -> Telemetry:
    if len(payload) != TELEMETRY_LEN:
        raise ValueError(f"telemetry payload must be {TELEMETRY_LEN} bytes, got {len(payload)}")

    string_count = _u16(payload, 156)
    four = model.upper().startswith("Q1") or string_count >= 4
    if not four:
        # some firmware reports 0 strings - fall back to "PV3/4 carry data"
        four = any(_u16(payload, o) for offs in _STRING_OFFSETS[2:] for o in offs)
    n = 4 if four else 2

    strings = [
        PvString(
            voltage=round(_u16(payload, v) / 256.0, 2),
            current=round(_u16(payload, c) / 512.0, 3),
            power=_u16(payload, p),
        )
        for v, c, p in _STRING_OFFSETS[:n]
    ]

    return Telemetry(
        ac_power=_s16(payload, 6),
        ac_voltage=round(_u16(payload, 12) / 32.0, 1),
        ac_current=round(_u16(payload, 14) / 512.0, 3),
        ac_frequency=round(_u16(payload, 16) / 128.0, 2),
        temperature=round(_s16(payload, 62) / 32.0, 1),
        energy_total=round(_u32_ws(payload, 70) / 128.0, 3),
        state=_u16(payload, 154),
        sequence=_u16(payload, 66),
        strings=strings,
    )
