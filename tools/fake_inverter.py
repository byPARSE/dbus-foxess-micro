#!/usr/bin/env python3
"""Simulate a FoxESS micro inverter talking to dbus-foxess-micro (for testing).

    python3 tools/fake_inverter.py --host <cerbo-ip> --serial 66QTEST0001 --power 20 --interval 10

Defaults: 20 W, energy counter starting at 0 kWh (keeps VRM statistics clean).

It answers Modbus reads and writes of the power limit register 0xCA5A like an
M1 with firmware 1.80 (e.g. --model M1-800-E --firmware 1.80 --limit 100) and
lowers its power when the limit is below it.
"""

from __future__ import annotations

import argparse
import os
import random
import re
import select
import socket
import ssl
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from foxess import protocol  # noqa: E402

DEV = b"\x01\x23\x45\x67"


def registration(serial: str) -> bytes:
    sn = serial.encode()
    payload = (b"\x01\x00\x01\x31" + bytes([len(sn)]) + sn).ljust(28, b"\x00")
    return protocol.make_frame(protocol.START_7E, DEV, 0x10, payload, protocol.END_7E)


def product_info(model: str, fw: str) -> bytes:
    payload = (b"M1V122\x00Q1-E\x00" + model.encode() + b"\x00" + fw.encode() + b"\x00").ljust(108, b"\x00")
    return protocol.make_frame(protocol.START_7E, protocol.DEVICE_PRODUCT_INFO, 0, payload, protocol.END_7E)


def telemetry(seq: int, energy_kwh: float, ac_power: float | None = None) -> bytes:
    """ac_power: target AC power in W (None = realistic random ~600 W)."""
    p = bytearray(238)

    def put(off: int, val: int, signed: bool = False) -> None:
        p[off : off + 2] = int(val).to_bytes(2, "big", signed=signed)

    strings = []
    for _ in range(4):
        v = 31 + random.random() * 4
        if ac_power is None:
            i = 3 + random.random() * 2
        else:  # split the DC power (AC / 96 % efficiency) over 4 inputs, +-10 %
            i = ac_power / 0.96 / 4 * (0.9 + random.random() * 0.2) / v
        strings.append((v, i, round(v * i)))
    pv = sum(s[2] for s in strings)
    ac = round(pv * 0.96)
    put(6, ac, signed=True)
    put(12, round(231.0 * 32))
    put(14, round(ac / 231.0 * 512))
    put(16, round(49.98 * 128))
    for (off_v, off_i, off_p), (v, i, w) in zip(((36, 38, 40), (42, 44, 46), (48, 50, 52), (54, 56, 58)), strings):
        put(off_v, round(v * 256))
        put(off_i, round(i * 512))
        put(off_p, w)
    put(62, round(38.5 * 32), signed=True)
    put(66, seq)
    raw = round(energy_kwh * 128)
    put(70, raw & 0xFFFF)
    put(72, raw >> 16)
    put(154, 4)
    put(156, 4)
    return protocol.make_frame(protocol.START_7E, protocol.DEVICE_TELEMETRY, 0, bytes(p), protocol.END_7E)


def modbus_answer(frame: protocol.Frame, registers: dict[int, int]) -> bytes | None:
    """Answer a Modbus request of the service (7f7f, device 0x12...) like the inverter."""
    if frame.start != protocol.START_7F or frame.device[0] != protocol.REQUEST_TAG or len(frame.payload) < 6:
        return None
    unit, fn = frame.payload[0], frame.payload[1]
    addr = int.from_bytes(frame.payload[2:4], "big")
    word = int.from_bytes(frame.payload[4:6], "big")
    if fn == protocol.FN_READ_HOLDING and addr in registers:
        pdu = bytes([unit, fn, 2]) + registers[addr].to_bytes(2, "big")
    elif fn == protocol.FN_WRITE_SINGLE and addr in registers and 0 <= word <= 100:
        registers[addr] = word
        pdu = frame.payload[:6]                     # echo, as the firmware does
    else:
        pdu = bytes([unit, fn | 0x80, 0x02])        # illegal data address
    device = bytes([protocol.RESPONSE_TAG]) + frame.device[1:]
    return protocol.make_frame(protocol.START_7F, device, protocol.COMMAND_FUNC, pdu, protocol.END_7F)


def short_frame(total_len: int) -> bytes:
    """Bootstrap step frames are identified by their total length (17 / 14)."""
    return protocol.make_frame(protocol.START_7E, DEV, 0x20, b"\x00" * (total_len - 13), protocol.END_7E)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=14431)
    ap.add_argument("--serial", default="66QTEST0001")
    ap.add_argument("--model", default="Q1-2400-E")
    ap.add_argument("--firmware", default="1.22")
    ap.add_argument("--limit", type=int, default=100, help="power limit register 0xCA5A in %% (default 100)")
    ap.add_argument("--interval", type=float, default=5)
    ap.add_argument("--count", type=int, default=0, help="0 = endless")
    ap.add_argument("--power", type=float, default=20, help="AC power in W (default 20 W)")
    ap.add_argument("--energy", type=float, default=0.0, help="start value of the energy counter in kWh (default 0)")
    a = ap.parse_args()

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((a.host, a.port), timeout=10) as raw, ctx.wrap_socket(raw) as s:
        s.settimeout(5)
        buf = bytearray()

        def expect_reply(what: str) -> None:
            while True:
                frames = protocol.extract_frames(buf)
                if frames:
                    print(f"  <- {what}: {frames[0].raw.hex(' ')}")
                    return
                buf.extend(s.recv(4096))

        s.sendall(registration(a.serial))
        expect_reply("registration ACK")
        s.sendall(short_frame(17))
        expect_reply("ACK 2")
        s.sendall(short_frame(14))
        expect_reply("ACK 3")
        s.sendall(product_info(a.model, a.firmware))
        registers = {protocol.REG_POWER_LIMIT: a.limit}
        m = re.search(r"-(\d{3,5})", a.model)
        rated = int(m.group(1)) if m else 100000

        def serve(seconds: float) -> None:
            """Wait, answering the service's Modbus commands meanwhile."""
            end = time.monotonic() + seconds
            while (left := end - time.monotonic()) > 0:
                if not s.pending() and not select.select([s], [], [], left)[0]:
                    continue
                data = s.recv(4096)
                if not data:
                    raise ConnectionError("closed by the service")
                buf.extend(data)
                for f in protocol.extract_frames(buf):
                    answer = modbus_answer(f, registers)
                    if answer:
                        s.sendall(answer)
                        print(f"  <> modbus {f.payload.hex(' ')} -> limit {registers[protocol.REG_POWER_LIMIT]} %")

        energy, seq, n = a.energy, 0, 0
        while a.count == 0 or n < a.count:
            seq, n = seq + 1, n + 1
            power = min(a.power, rated * registers[protocol.REG_POWER_LIMIT] / 100)
            s.sendall(telemetry(seq, energy, power))
            print(f"  -> telemetry #{seq}: ~{power:.0f} W, counter {energy:.4f} kWh")
            energy += power * a.interval / 3_600_000  # W * s -> kWh
            serve(a.interval)


if __name__ == "__main__":
    main()
