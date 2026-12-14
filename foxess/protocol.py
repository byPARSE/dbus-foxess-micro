"""FoxESS M1/Q1 TCP/14431 frame format.

The protocol knowledge (frame layout, bootstrap handshake, telemetry offsets)
comes from the reverse engineering done in
https://github.com/040medien/foxess_local_gateway (GPL-3.0).

Frame layout::

    start(2) device(4) func(1) len(2, BE) payload(len) crc(2, LE) end(2)

    start/end: 7e7e ... e7e7  (registration, telemetry, info)
               7f7f ... f7f7  (commands, mesh role)
    crc:       CRC-16/MODBUS over device+func+len+payload
"""

from __future__ import annotations

import re
from dataclasses import dataclass

START_7E = b"\x7e\x7e"
END_7E = b"\xe7\xe7"
START_7F = b"\x7f\x7f"
END_7F = b"\xf7\xf7"

MIN_FRAME = 13
MAX_FRAME = 4096

DEVICE_TELEMETRY = b"\x02\x00\x00\x00"
DEVICE_PRODUCT_INFO = b"\x01\x00\x00\x00"
TELEMETRY_LEN = 238


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


@dataclass(frozen=True)
class Frame:
    start: bytes
    device: bytes
    func: int
    payload: bytes
    raw: bytes
    valid_crc: bool


def make_frame(start: bytes, device: bytes, func: int, payload: bytes, end: bytes) -> bytes:
    body = device + bytes([func & 0xFF]) + len(payload).to_bytes(2, "big") + payload
    return start + body + crc16_modbus(body).to_bytes(2, "little") + end


def extract_frames(buffer: bytearray) -> list[Frame]:
    """Remove all complete frames from ``buffer`` and return them.

    Garbage before a start marker is discarded; an incomplete frame stays in
    the buffer until more data arrives.
    """
    frames: list[Frame] = []
    while True:
        positions = [p for p in (buffer.find(START_7E), buffer.find(START_7F)) if p >= 0]
        if not positions:
            # keep a trailing 0x7e/0x7f: it may be the first half of a marker
            keep = buffer[-1:] if buffer[-1:] in (b"\x7e", b"\x7f") else b""
            buffer[:] = keep
            return frames
        pos = min(positions)
        if pos:
            del buffer[:pos]
        if len(buffer) < MIN_FRAME:
            return frames
        start = bytes(buffer[:2])
        end = END_7E if start == START_7E else END_7F
        payload_len = int.from_bytes(buffer[7:9], "big")
        total = payload_len + MIN_FRAME
        if total > MAX_FRAME:
            del buffer[:2]
            continue
        if len(buffer) < total:
            return frames
        raw = bytes(buffer[:total])
        if raw[-2:] != end:
            del buffer[:2]          # false start marker, resync
            continue
        del buffer[:total]
        body = raw[2 : 9 + payload_len]
        crc = int.from_bytes(raw[9 + payload_len : 11 + payload_len], "little")
        frames.append(
            Frame(
                start=start,
                device=raw[2:6],
                func=raw[6],
                payload=raw[9 : 9 + payload_len],
                raw=raw,
                valid_crc=crc == crc16_modbus(body),
            )
        )


# --------------------------------------------------------------------------- #
# Frame classification
# --------------------------------------------------------------------------- #

def is_registration(frame: Frame) -> bool:
    return (
        frame.start == START_7E
        and len(frame.payload) == 28
        and frame.payload[:4] in (b"\x01\x00\x01\x31", b"\x01\x00\x01\x30")
    )


def registration_serial(frame: Frame) -> str | None:
    """Serial number the inverter announces when it opens a session."""
    if not is_registration(frame):
        return None
    length = frame.payload[4]
    raw = frame.payload[5 : 5 + length]
    if not raw or len(raw) != length:
        return None
    try:
        serial = raw.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    return serial if serial.isprintable() and serial else None


def is_telemetry(frame: Frame) -> bool:
    return (
        frame.start == START_7E
        and frame.device == DEVICE_TELEMETRY
        and frame.func == 0
        and len(frame.payload) == TELEMETRY_LEN
    )


def is_product_info(frame: Frame) -> bool:
    return (
        frame.start == START_7E
        and frame.device == DEVICE_PRODUCT_INFO
        and frame.func == 0
        and len(frame.payload) >= 32
    )


def product_info(frame: Frame) -> dict[str, str]:
    """Extract model (e.g. ``Q1-2400-E``) and firmware (e.g. ``1.22``)."""
    if not is_product_info(frame):
        return {}
    parts = []
    for chunk in frame.payload.split(b"\x00"):
        text = "".join(chr(b) for b in chunk if 32 <= b <= 126).strip()
        if text and any(c.isalnum() for c in text):
            parts.append(text)
    # full model like "Q1-2400-E" preferred over the family tag "Q1-E"
    model = next((p for p in parts if re.match(r"^[MQ]\d-\d{3,5}", p)), "")
    if not model:
        model = max((p for p in parts if "-" in p), key=len, default="")
    firmware = next((p for p in parts if p[:1].isdigit() and "." in p), "")
    return {"model": model, "firmware": firmware}


# --------------------------------------------------------------------------- #
# Bootstrap: the three ACKs the "cloud" must send after the inverter connects.
# --------------------------------------------------------------------------- #

def _reply_device(request_device: bytes) -> bytes:
    tail = (int.from_bytes(request_device[1:4], "big") - 0x71) & 0xFFFFFF
    return bytes([request_device[0] | 0x80]) + tail.to_bytes(3, "big")


def _reply(request: Frame, func_offset: int, payload: bytes) -> bytes:
    return make_frame(START_7E, _reply_device(request.device), request.func + func_offset, payload, END_7E)


class Bootstrap:
    """State machine answering the inverter's session handshake."""

    def __init__(self) -> None:
        self.step = 0

    @property
    def done(self) -> bool:
        return self.step >= 3

    def response_for(self, frame: Frame) -> bytes | None:
        if self.step == 0 and is_registration(frame):
            self.step = 1
            return _reply(frame, 0x82, b"\x01\x01\x01\x00\x00")
        if self.step == 1 and frame.start == START_7E and len(frame.raw) == 17:
            self.step = 2
            return _reply(frame, 0x80, b"")
        if self.step == 2 and frame.start == START_7E and len(frame.raw) == 14:
            self.step = 3
            return _reply(frame, 0x81, b"\x01")
        return None


# --------------------------------------------------------------------------- #
# Modbus commands inside 7f7f frames (power limit).
#
# The cloud sends Modbus PDUs in 7f7f frames with function byte 0xE2. The
# "device" field of our own requests is 0x12 + 2 byte counter (LE) + 0xAA; the
# inverter answers with the same field and bit 7 of the first byte set (0x92).
# Same scheme as https://github.com/040medien/foxess_local (GPL-3.0), which
# verified the power limit register 0xCA5A on M1 firmware 1.80+.
# --------------------------------------------------------------------------- #

COMMAND_FUNC = 0xE2
REQUEST_TAG = 0x12
RESPONSE_TAG = REQUEST_TAG | 0x80
SESSION_MARKER = 0xAA
MODBUS_UNIT = 0x01
FN_READ_HOLDING = 0x03
FN_WRITE_SINGLE = 0x06

REG_POWER_LIMIT = 0xCA5A          # active power limit, % of rated power (0..100)


def request_key(counter: int) -> bytes:
    """Last three bytes of the device field of request number ``counter``."""
    return (counter & 0xFFFF).to_bytes(2, "little") + bytes([SESSION_MARKER])


def build_read_holding(key: bytes, address: int, count: int = 1) -> bytes:
    pdu = bytes([MODBUS_UNIT, FN_READ_HOLDING]) + address.to_bytes(2, "big") + count.to_bytes(2, "big")
    return make_frame(START_7F, bytes([REQUEST_TAG]) + key, COMMAND_FUNC, pdu, END_7F)


def build_write_single(key: bytes, address: int, value: int) -> bytes:
    pdu = bytes([MODBUS_UNIT, FN_WRITE_SINGLE]) + address.to_bytes(2, "big") + (value & 0xFFFF).to_bytes(2, "big")
    return make_frame(START_7F, bytes([REQUEST_TAG]) + key, COMMAND_FUNC, pdu, END_7F)


def response_key(frame: Frame) -> bytes | None:
    """Key of the request this frame answers, or None if it is no answer to us."""
    if frame.start != START_7F or len(frame.device) != 4 or frame.device[0] != RESPONSE_TAG:
        return None
    return frame.device[1:]


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    value: int | None = None     # register value (read) or the written value
    error: str = ""              # "exception 0x02", "timeout", "not connected", ...


def parse_response(frame: Frame, function: int) -> CommandResult:
    """Decode the Modbus answer to a request of ``function``."""
    p = frame.payload
    if len(p) >= 3 and p[1] == (function | 0x80):
        return CommandResult(False, error=f"exception 0x{p[2]:02x}")
    if function == FN_READ_HOLDING and len(p) >= 5 and p[1] == FN_READ_HOLDING and p[2] >= 2 and len(p) >= 3 + p[2]:
        return CommandResult(True, int.from_bytes(p[3:5], "big"))
    if function == FN_WRITE_SINGLE and len(p) >= 2 and p[1] == FN_WRITE_SINGLE:
        # most firmware echoes the request, some answer only "01 06"
        return CommandResult(True, int.from_bytes(p[4:6], "big") if len(p) >= 6 else None)
    return CommandResult(False, error="unexpected answer " + p.hex())


def supports_power_limit(model: str, firmware: str) -> bool:
    """Writing REG_POWER_LIMIT is verified on M1 with firmware 1.80 or newer only.

    Q1 has its own firmware line; there the register is only read (never written)
    until a Q1 owner has verified it.
    """
    m = re.search(r"(\d+)\.(\d+)", firmware or "")
    return (model or "").upper().startswith("M1") and m is not None and (int(m[1]), int(m[2])) >= (1, 80)
