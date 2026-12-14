"""TLS server emulating the FoxESS cloud endpoint on TCP/14431.

Runs its own asyncio event loop in a background thread. Every inverter opens
its own connection, announces its serial number and then pushes telemetry
about every 90 seconds. Results are handed to the caller through callbacks,
which are invoked from the server thread (the caller must marshal them to its
own main loop, e.g. with ``GLib.idle_add``).
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import ssl
import subprocess
import threading
from dataclasses import dataclass, field
from typing import Callable

from . import protocol, telemetry
from .i18n import t

log = logging.getLogger("foxess.server")

READ_TIMEOUT = 600          # close sessions silent for 10 minutes
HANDSHAKE_TIMEOUT = 30
COMMAND_TIMEOUT = 15        # seconds to wait for the answer to a Modbus command
MAX_SESSIONS = 64
TLS_CIPHERS = "ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384"


@dataclass
class Callbacks:
    on_register: Callable[[str, str], None] = lambda serial, peer: None
    on_info: Callable[[str, dict], None] = lambda serial, info: None
    on_telemetry: Callable[[str, telemetry.Telemetry], None] = lambda serial, tel: None
    on_disconnect: Callable[[str], None] = lambda serial: None


@dataclass
class _Session:
    peer: str
    serial: str | None = None
    model: str = ""
    bootstrap: protocol.Bootstrap = field(default_factory=protocol.Bootstrap)
    buffer: bytearray = field(default_factory=bytearray)
    writer: asyncio.StreamWriter | None = None
    pending: dict = field(default_factory=dict)   # request key -> (function, future)


def ensure_certificate(certfile: str, keyfile: str) -> None:
    """Create a self-signed certificate (the inverter does not verify it)."""
    if os.path.exists(certfile) and os.path.exists(keyfile):
        return
    for path in (certfile, keyfile):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    log.info(t("srv.cert", path=certfile))
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-days", "36500", "-keyout", keyfile, "-out", certfile,
            "-subj", "/CN=monitor",
            "-addext", "subjectAltName=DNS:*.foxesscloud.com,DNS:foxesscloud.com,DNS:*.maitian-yun.com",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.chmod(keyfile, 0o600)


def make_ssl_context(certfile: str, keyfile: str) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ctx.set_ciphers(TLS_CIPHERS)
    ctx.options |= ssl.OP_CIPHER_SERVER_PREFERENCE
    ctx.load_cert_chain(certfile, keyfile)
    return ctx


def _enable_keepalive(writer: asyncio.StreamWriter) -> None:
    sock = writer.get_extra_info("socket")
    if sock is None:
        return
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for name, value in (("TCP_KEEPIDLE", 30), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
            opt = getattr(socket, name, None)
            if opt is not None:
                sock.setsockopt(socket.IPPROTO_TCP, opt, value)
    except OSError:
        pass


class FoxServer(threading.Thread):
    def __init__(self, host: str, port: int, ssl_context: ssl.SSLContext, callbacks: Callbacks) -> None:
        super().__init__(name="foxess-server", daemon=True)
        self.host = host
        self.port = port
        self.ssl_context = ssl_context
        self.cb = callbacks
        self._sessions = 0
        self._by_serial: dict[str, _Session] = {}
        self._counter = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self.ready = threading.Event()
        self.error: BaseException | None = None

    # ------------------------------------------------------------------ #
    def run(self) -> None:
        try:
            asyncio.run(self._main())
        except BaseException as exc:  # noqa: BLE001 - report to main thread
            self.error = exc
            log.exception(t("srv.thread_died"))
            self.ready.set()

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        server = await asyncio.start_server(
            self._handle,
            self.host,
            self.port,
            ssl=self.ssl_context,
            ssl_handshake_timeout=HANDSHAKE_TIMEOUT,
            reuse_address=True,
        )
        log.info(t("srv.listening", host=self.host, port=self.port))
        log.info(t("main.ready", host=self.host, port=self.port))
        self.ready.set()
        async with server:
            await server.serve_forever()

    # ------------------------------------------------------------------ #
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peername = writer.get_extra_info("peername")
        peer = f"{peername[0]}:{peername[1]}" if peername else "?"
        if self._sessions >= MAX_SESSIONS:
            log.warning(t("srv.too_many", peer=peer))
            writer.close()
            return
        self._sessions += 1
        session = _Session(peer=peer, writer=writer)
        _enable_keepalive(writer)
        log.debug(t("srv.connect", peer=peer))
        try:
            while True:
                try:
                    data = await asyncio.wait_for(reader.read(4096), READ_TIMEOUT)
                except asyncio.TimeoutError:
                    log.info(t("srv.idle", serial=session.serial or "?", peer=peer, seconds=READ_TIMEOUT))
                    break
                if not data:
                    break
                session.buffer.extend(data)
                if len(session.buffer) > 2 * protocol.MAX_FRAME:
                    del session.buffer[: -protocol.MAX_FRAME]
                for frame in protocol.extract_frames(session.buffer):
                    await self._handle_frame(session, frame, writer)
        except (ConnectionError, ssl.SSLError, OSError) as exc:
            log.debug(t("srv.closed", peer=peer, error=exc))
        except Exception:  # noqa: BLE001 - never let one inverter kill the server
            log.exception(t("srv.unexpected", peer=peer))
        finally:
            self._sessions -= 1
            for _, fut in session.pending.values():
                if not fut.done():
                    fut.set_result(protocol.CommandResult(False, error="connection closed"))
            if session.serial and self._by_serial.get(session.serial) is session:
                del self._by_serial[session.serial]
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), 5)
            except Exception:  # noqa: BLE001
                pass
            if session.serial:
                log.info(t("srv.disconnected", serial=session.serial, peer=peer))
                self.cb.on_disconnect(session.serial)

    async def _handle_frame(self, session: _Session, frame: protocol.Frame, writer: asyncio.StreamWriter) -> None:
        if not frame.valid_crc:
            log.debug(t("srv.bad_crc", peer=session.peer))
            return

        key = protocol.response_key(frame)
        if key is not None and key in session.pending:
            function, fut = session.pending[key]
            log.debug("%s <- modbus %s (%s)", session.serial, frame.raw.hex(" "), frame.payload.hex(" "))
            if not fut.done():
                fut.set_result(protocol.parse_response(frame, function))
            return
        if frame.start == protocol.START_7F:
            log.debug("%s <- 7f frame %s", session.serial or session.peer, frame.raw.hex(" ")[:300])

        if protocol.is_registration(frame):
            serial = protocol.registration_serial(frame)
            if serial:
                session.serial = serial
                self._by_serial[serial] = session      # a reconnect replaces the old session
                log.info(t("srv.registered", serial=serial, peer=session.peer))
                self.cb.on_register(serial, session.peer)

        reply = session.bootstrap.response_for(frame)
        if reply:
            writer.write(reply)
            await writer.drain()

        if session.serial is None:
            return

        if protocol.is_product_info(frame):
            info = protocol.product_info(frame)
            log.debug("%s product info %s (payload %s)", session.serial, info, frame.payload.hex(" ")[:240])
            if info.get("model"):
                session.model = info["model"]
            self.cb.on_info(session.serial, info)
        elif protocol.is_telemetry(frame):
            try:
                tel = telemetry.decode(frame.payload, session.model)
            except ValueError as exc:
                log.warning(t("srv.bad_telemetry", serial=session.serial, error=exc))
                return
            self.cb.on_telemetry(session.serial, tel)

    # ------------------------------------------------------------------ #
    # Modbus commands (thread safe: may be called from any thread)
    # ------------------------------------------------------------------ #
    def command(self, serial: str, function: int, address: int, value: int,
                done: Callable[[protocol.CommandResult], None]) -> None:
        """Send a Modbus read (value = count) or write-single to an inverter.

        ``done`` is called with a CommandResult from the server thread.
        """
        loop = self._loop
        if loop is None or loop.is_closed():
            done(protocol.CommandResult(False, error="server not running"))
            return
        asyncio.run_coroutine_threadsafe(self._command(serial, function, address, value, done), loop)

    async def _command(self, serial, function, address, value, done) -> None:
        session = self._by_serial.get(serial)
        if session is None or session.writer is None or session.writer.is_closing():
            done(protocol.CommandResult(False, error="not connected"))
            return
        if not session.bootstrap.done:
            done(protocol.CommandResult(False, error="session not ready"))
            return
        key = protocol.request_key(self._counter)
        self._counter = (self._counter + 1) & 0xFFFF
        build = protocol.build_read_holding if function == protocol.FN_READ_HOLDING else protocol.build_write_single
        fut = asyncio.get_running_loop().create_future()
        session.pending[key] = (function, fut)
        try:
            data = build(key, address, value)
            log.debug("%s -> modbus %s", serial, data.hex(" "))
            session.writer.write(data)
            await session.writer.drain()
            result = await asyncio.wait_for(fut, COMMAND_TIMEOUT)
        except asyncio.TimeoutError:
            result = protocol.CommandResult(False, error="timeout")
        except (ConnectionError, ssl.SSLError, OSError) as exc:
            result = protocol.CommandResult(False, error=str(exc) or type(exc).__name__)
        finally:
            session.pending.pop(key, None)
        try:
            done(result)
        except Exception:  # noqa: BLE001
            log.exception(t("srv.unexpected", peer=session.peer))
