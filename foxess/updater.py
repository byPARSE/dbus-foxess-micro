"""Update check and one-click update from the GUI.

The service publishes com.victronenergy.foxessmicro with the installed and the
available version. The GUI plugin shows them and writes /Update/Check or
/Update/Install. The update itself is the normal update.sh, started in its own
session: update.sh restarts this service, so it must not be our child.

    /Update/Installed   installed version
    /Update/Channel     0 = stable, 1 = develop (from /Settings/FoxEssMicro/UpdateChannel)
    /Update/Available   version on GitHub for the channel, "" = unknown
    /Update/AvailableCommit  develop: short commit of the branch on GitHub
    /Update/InstalledCommit  develop: short commit installed from the GUI ("" = unknown)
    /Update/IsNewer     1 if there is something to install: stable: a newer version, or
                        the release while a development version (x.y.z-dev) is installed;
                        develop: another commit than the installed one
    /Update/IsSwitch    1 if that is the way back from a development version to the release
    /Update/LastCheck   unix time of the last successful check, 0 = never
    /Update/State       see STATE_*
    /Update/Message     last line of the update log, or the error of the check
    /Update/Check       write 1: check now
    /Update/Install     write 1: install the version of the channel
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time

from . import __version__
from .i18n import t

log = logging.getLogger("foxess.update")

SERVICE_NAME = "com.victronenergy.foxessmicro"
SETTING_CHANNEL = "/Settings/FoxEssMicro/UpdateChannel"
REPO = "byPARSE/dbus-foxess-micro"
CHANNELS = ("stable", "develop")
CHECK_INTERVAL = 24 * 3600        # automatic check once a day
RESULT_POLL = 5                   # s, while an update runs
UPDATE_TIMEOUT = 15 * 60          # s, then the update counts as failed
RESULT_SHOWN = 24 * 3600          # s, how long "Updated" / "Update failed" stays on the page
# first release with this update page: never offer a way back to an older one from the GUI
# (it would leave the user without the page; update.sh vX.Y.Z still can)
MIN_GUI_RELEASE = (0, 8, 0)

STATE_IDLE = 0
STATE_CHECKING = 1
STATE_UPDATING = 2
STATE_UPDATED = 3
STATE_UPDATE_FAILED = 4
STATE_CHECK_FAILED = 5

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# outside the program directory: update.sh replaces that one
STATE_DIR = os.environ.get("FOX_UPDATE_STATE", HERE.rstrip("/") + ".update")


def parse_version(text: str) -> tuple:
    """'0.7.1' -> (0, 7, 1, 1); '0.8.0-dev' -> (0, 8, 0, 0): a pre-release sorts first."""
    m = re.match(r"\s*v?(\d+)\.(\d+)(?:\.(\d+))?(\S*)", text or "")
    if not m:
        return ()
    major, minor, patch, suffix = m.groups()
    return (int(major), int(minor), int(patch or 0), 0 if suffix else 1)


def is_newer(available: str, installed: str) -> bool:
    a, i = parse_version(available), parse_version(installed)
    return bool(a) and bool(i) and a > i


def is_prerelease(version: str) -> bool:
    """'0.8.0-dev' (develop) -> True, '0.8.0' (release) -> False."""
    v = parse_version(version)
    return bool(v) and v[3] == 0


def fetch_version(channel: str, timeout: int = 20) -> str:
    """version.txt of a branch on GitHub (wget: always on Venus OS, uses its CA store)."""
    url = os.environ.get("FOX_UPDATE_URL", f"https://raw.githubusercontent.com/{REPO}/{{branch}}/version.txt")
    url = url.replace("{branch}", channel)
    out = subprocess.run(["wget", "-qO-", "-T", str(timeout), url], capture_output=True, text=True,
                         timeout=timeout + 10)
    version = out.stdout.strip().splitlines()[0].strip() if out.stdout.strip() else ""
    if out.returncode != 0 or not parse_version(version):
        raise RuntimeError(f"wget exit {out.returncode}: {out.stderr.strip()[:200] or version[:50] or 'no answer'}")
    return version


def fetch_commit(channel: str, timeout: int = 20) -> str:
    """Commit id of a branch head (GitHub API, plain answer with the 'sha' media type)."""
    url = os.environ.get("FOX_UPDATE_COMMIT_URL", f"https://api.github.com/repos/{REPO}/commits/{{branch}}")
    url = url.replace("{branch}", channel)
    out = subprocess.run(["wget", "-qO-", "-T", str(timeout), "--header", "Accept: application/vnd.github.sha", url],
                         capture_output=True, text=True, timeout=timeout + 10)
    sha = out.stdout.strip()
    if out.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError(f"wget exit {out.returncode}: {out.stderr.strip()[:200] or sha[:50] or 'no answer'}")
    return sha


def update_args(channel: str) -> list[str]:
    # develop has no version per commit: always reinstall (-f)
    return ["--develop", "-f"] if channel == "develop" else []


class UpdateCore:
    """State machine without dbus (tests use it directly)."""

    def __init__(self, publish, installed: str = __version__, state_dir: str = STATE_DIR,
                 update_sh: str = os.path.join(HERE, "update.sh"), fetch=fetch_version,
                 fetch_commit=fetch_commit, in_main=None, run_async: bool = True) -> None:
        self.publish = publish            # publish(path, value), main thread only
        self.in_main = in_main or (lambda fn: fn())   # run fn in the main thread (GLib.idle_add)
        self.run_async = run_async
        self.installed = installed
        self.state_dir = state_dir
        self.update_sh = update_sh
        self.fetch = fetch
        self.fetch_commit = fetch_commit
        self.channel = "stable"
        self.available = ""
        self.available_commit = ""
        self.installed_commit = self._read_installed_commit()
        self.state = STATE_IDLE
        self.result = None                # (state, message) of the last update, kept on the page
        self._lock = threading.Lock()
        self._checking = False
        publish("/Update/Installed", installed)
        publish("/Update/InstalledCommit", self.installed_commit[:7])

    # ---------------------------------------------------------------- paths
    def _file(self, name: str) -> str:
        return os.path.join(self.state_dir, name)

    def _set(self, state: int, message: str | None = None) -> None:
        self.state = state
        self.publish("/Update/State", state)
        if message is not None:
            self.publish("/Update/Message", message)

    def _read_installed_commit(self) -> str:
        """Commit installed from the GUI on develop; only valid for the installed version."""
        try:
            with open(self._file("installed_commit")) as fh:
                version, sha = fh.read().split()[:2]
        except (OSError, ValueError):
            return ""
        return sha if version == self.installed else ""

    def update_available(self) -> bool:
        if self.channel == "develop":
            return bool(self.available_commit) and self.available_commit != self.installed_commit
        return is_newer(self.available, self.installed) or self.is_switch()

    def is_switch(self) -> bool:
        """Stable while a development version is installed: offer the release, even if older."""
        target = parse_version(self.available)
        return (self.channel == "stable" and is_prerelease(self.installed) and bool(target)
                and target[:3] >= MIN_GUI_RELEASE
                and self.available != self.installed and not is_newer(self.available, self.installed))

    def _set_available(self, version: str, commit: str = "") -> None:
        self.available = version
        self.available_commit = commit
        self.publish("/Update/Available", version)
        self.publish("/Update/AvailableCommit", commit[:7])
        self.publish("/Update/IsNewer", 1 if self.update_available() else 0)
        self.publish("/Update/IsSwitch", 1 if self.is_switch() else 0)

    # ---------------------------------------------------------------- channel
    def set_channel(self, value) -> None:
        try:
            channel = CHANNELS[int(value)]
        except (TypeError, ValueError, IndexError):
            channel = "stable"
        changed = channel != self.channel
        self.channel = channel
        self.publish("/Update/Channel", CHANNELS.index(channel))
        if changed:
            self._set_available("")

    # ---------------------------------------------------------------- check
    def check(self) -> bool:
        """Start a check of the channel's version on GitHub."""
        if self.state == STATE_UPDATING:
            return False
        with self._lock:
            if self._checking:
                return False
            self._checking = True
        self._set(STATE_CHECKING)
        channel = self.channel

        def work() -> None:
            try:
                version = self.fetch(channel)
                # develop keeps its version number: compare commits instead
                commit = self.fetch_commit(channel) if channel == "develop" else ""
                error = None
            except Exception as exc:  # noqa: BLE001 - shown in the GUI and the log
                version, commit, error = "", "", str(exc)
            self.in_main(lambda: self._checked(channel, version, error, commit))

        if self.run_async:
            threading.Thread(target=work, name="update-check", daemon=True).start()
        else:
            work()
        return True

    def _checked(self, channel: str, version: str, error: str | None, commit: str = "") -> bool:
        with self._lock:
            self._checking = False
        if self.state == STATE_UPDATING:
            return False
        if channel != self.channel:          # channel changed meanwhile: check again
            self.check()
            return False
        if error:
            log.warning(t("upd.check_failed", channel=channel, error=error))
            self._set(STATE_CHECK_FAILED, error)
            return False
        self._set_available(version, commit)
        self.publish("/Update/LastCheck", int(time.time()))
        newer = self.update_available()
        if newer:
            log.info(t("upd.available", version=version, channel=channel, installed=self.installed))
        # keep "Update failed" visible (the install button stays), and "Updated" until
        # something newer is out
        if self.result and (self.result[0] == STATE_UPDATE_FAILED or not newer):
            self._set(*self.result)
        else:
            self._set(STATE_IDLE, "")
        return False

    # ---------------------------------------------------------------- install
    def install(self) -> bool:
        if self.state in (STATE_UPDATING, STATE_CHECKING):
            return False
        if not self.update_available():
            return False
        os.makedirs(self.state_dir, exist_ok=True)
        self.result = None
        for name in ("result", "log"):
            try:
                os.unlink(self._file(name))
            except FileNotFoundError:
                pass
        with open(self._file("running"), "w") as fh:
            # time, channel, target version, commit, version before the update
            fh.write(f"{int(time.time())} {self.channel} {self.available} {self.available_commit or '-'} "
                     f"{self.installed}\n")
        args = update_args(self.channel)
        log.info(t("upd.start", channel=self.channel, version=self.available or "?"))
        # own session: update.sh stops and restarts this process
        subprocess.Popen(
            ["sh", "-c", 'sh "$0" "$@" > "$FOX_UPD_LOG" 2>&1; echo $? > "$FOX_UPD_RESULT"', self.update_sh, *args],
            env=dict(os.environ, FOX_UPD_LOG=self._file("log"), FOX_UPD_RESULT=self._file("result")),
            cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True,
        )
        self._set(STATE_UPDATING, t("upd.running"))
        return True

    def last_log_line(self) -> str:
        try:
            with open(self._file("log"), encoding="utf-8", errors="replace") as fh:
                lines = [ln.strip() for ln in fh if ln.strip()]
        except OSError:
            return ""
        errors = [ln for ln in lines if ln.startswith(("ERROR", "FEHLER"))]
        # update.sh's summary: ">> v0.8.0 laeuft. Update erfolgreich (v0.7.1 -> v0.8.0)."
        summary = [ln for ln in lines if re.search(r"\(v\S+ -> v\S+\)", ln)]
        return (errors or summary or lines or [""])[-1].lstrip("> ").strip()

    def poll_result(self) -> bool:
        """Called on start and every RESULT_POLL s while an update runs. True = keep polling."""
        running = self._file("running")
        if not os.path.exists(running):
            # show the outcome of a recent update again after a restart
            try:
                recent = time.time() - os.path.getmtime(self._file("result")) < RESULT_SHOWN
            except OSError:
                recent = False
            if recent and self.state == STATE_IDLE:
                self._show_result(keep=True)
            return False
        try:
            with open(self._file("result")) as fh:
                code = fh.read().strip()
        except FileNotFoundError:
            try:
                with open(running) as fh:
                    started = int(fh.read().split()[0])
            except (OSError, ValueError, IndexError):
                started = 0
            if started and time.time() - started > UPDATE_TIMEOUT:
                os.unlink(running)
                self._set(STATE_UPDATE_FAILED, t("upd.timeout"))
                return False
            self._set(STATE_UPDATING, self.last_log_line() or t("upd.running"))
            return True
        try:
            with open(running) as fh:
                _, channel, target, commit, before = (fh.read().split() + [""] * 5)[:5]
        except OSError:
            channel, target, commit, before = "", "", "", ""
        os.unlink(running)
        # stale: e.g. the GUI switched to an old release without this page, and update.sh
        # on the command line came back later. Only show results that fit this version.
        if self.installed not in (target, before) or (not before and code == "0" and self.installed != target):
            for name in ("result", "log"):
                try:
                    os.unlink(self._file(name))
                except FileNotFoundError:
                    pass
            return False
        if code == "0":
            self._remember_commit(commit if channel == "develop" and commit != "-" else "")
        self._show_result(code=code)
        return False

    def _remember_commit(self, commit: str) -> None:
        path = self._file("installed_commit")
        if commit:
            with open(path, "w") as fh:
                fh.write(f"{self.installed} {commit}\n")
        else:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        self.installed_commit = commit
        self.publish("/Update/InstalledCommit", commit[:7])

    def _show_result(self, code: str | None = None, keep: bool = False) -> None:
        if code is None:
            try:
                with open(self._file("result")) as fh:
                    code = fh.read().strip()
            except OSError:
                return
        message = self.last_log_line()
        if code == "0":
            self.result = (STATE_UPDATED, message)
            if not keep:
                log.info(t("upd.done", message=message))
        else:
            self.result = (STATE_UPDATE_FAILED, message)
            if not keep:
                log.warning(t("upd.failed", code=code, message=message))
        self._set(*self.result)
        if not keep:
            self.check()                     # fill in "Available" for the new version


class UpdateService:
    """dbus side: com.victronenergy.foxessmicro + the channel setting."""

    def __init__(self, auto_check: bool = True) -> None:
        from gi.repository import GLib
        from vedbus import VeDbusService  # noqa: PLC0415

        from .victron import _claim, _new_bus

        self.GLib = GLib
        bus = _new_bus()
        try:
            svc = VeDbusService(SERVICE_NAME, bus=bus, register=False)
            late = True
        except TypeError:
            svc = _claim(lambda: VeDbusService(SERVICE_NAME, bus=bus), SERVICE_NAME, bus)
            late = False
        self.svc = svc
        svc.add_path("/Mgmt/ProcessName", "dbus-foxess-micro")
        svc.add_path("/Mgmt/ProcessVersion", __version__)
        svc.add_path("/Mgmt/Connection", "GitHub " + REPO)
        svc.add_path("/DeviceInstance", 0)   # MQTT topic N/<id>/foxessmicro/0/...
        for path, value in (("/Update/Installed", __version__), ("/Update/InstalledCommit", ""),
                            ("/Update/Channel", 0), ("/Update/Available", ""), ("/Update/AvailableCommit", ""),
                            ("/Update/IsNewer", 0), ("/Update/IsSwitch", 0), ("/Update/LastCheck", 0), ("/Update/State", STATE_IDLE),
                            ("/Update/Message", "")):
            svc.add_path(path, value)
        svc.add_path("/Update/Check", 0, writeable=True, onchangecallback=self._on_write)
        svc.add_path("/Update/Install", 0, writeable=True, onchangecallback=self._on_write)
        if late:
            _claim(svc.register, SERVICE_NAME, bus)

        self.core = UpdateCore(self._publish, in_main=self._in_main)
        self.settings = None
        try:
            from settingsdevice import SettingsDevice  # noqa: PLC0415

            self.settings = SettingsDevice(bus, {"channel": [SETTING_CHANNEL, 0, 0, 1]}, self._on_setting)
            self.core.set_channel(self.settings["channel"])
        except Exception as exc:  # noqa: BLE001 - without localsettings: stable only
            log.warning("%s (%s)", t("upd.no_settings"), exc)
            self.core.set_channel(0)

        if self.core.poll_result():
            GLib.timeout_add_seconds(RESULT_POLL, self.core.poll_result)
        if auto_check:   # check() does nothing while an update runs
            GLib.timeout_add_seconds(60, self._auto_check)                  # first check soon after start
            GLib.timeout_add_seconds(CHECK_INTERVAL, self._auto_check_repeat)

    def _publish(self, path: str, value) -> None:
        self.svc[path] = value

    def _in_main(self, fn) -> None:
        self.GLib.idle_add(lambda: (fn(), False)[1])

    def _auto_check(self) -> bool:
        self.core.check()
        return False

    def _auto_check_repeat(self) -> bool:
        self.core.check()
        return True

    def _on_setting(self, name, old, new) -> None:
        if name == "channel":
            self.core.set_channel(new)
            self.core.check()

    def _on_write(self, path: str, value) -> bool:
        if value != 1:
            return True
        if path == "/Update/Check":
            self.core.check()
        elif path == "/Update/Install" and self.core.install():
            self.GLib.timeout_add_seconds(RESULT_POLL, self.core.poll_result)
        self.GLib.idle_add(self._reset, path)
        return True

    def _reset(self, path: str) -> bool:
        self.svc[path] = 0
        return False
