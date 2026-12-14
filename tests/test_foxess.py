import os
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from foxess import config, i18n, protocol, telemetry  # noqa: E402
import fake_inverter  # noqa: E402


class ProtocolTest(unittest.TestCase):
    def test_crc_known_vector(self):
        # CRC-16/MODBUS check value for "123456789"
        self.assertEqual(protocol.crc16_modbus(b"123456789"), 0x4B37)

    def test_roundtrip_and_split_stream(self):
        frame = fake_inverter.registration("66QABC123")
        buf = bytearray(b"\x00garbage" + frame[:10])
        self.assertEqual(protocol.extract_frames(buf), [])
        buf.extend(frame[10:] + frame)
        frames = protocol.extract_frames(buf)
        self.assertEqual(len(frames), 2)
        self.assertTrue(all(f.valid_crc for f in frames))
        self.assertEqual(protocol.registration_serial(frames[0]), "66QABC123")
        self.assertEqual(buf, bytearray())

    def test_bad_crc_flagged(self):
        frame = bytearray(fake_inverter.registration("X1"))
        frame[12] ^= 0xFF
        (f,) = protocol.extract_frames(bytearray(frame))
        self.assertFalse(f.valid_crc)

    def test_bootstrap_sequence(self):
        b = protocol.Bootstrap()
        reg = protocol.extract_frames(bytearray(fake_inverter.registration("S1")))[0]
        r1 = protocol.extract_frames(bytearray(b.response_for(reg)))[0]
        self.assertEqual(r1.device[0], reg.device[0] | 0x80)
        self.assertEqual(r1.func, reg.func + 0x82)
        self.assertEqual(r1.payload, b"\x01\x01\x01\x00\x00")
        f17 = protocol.extract_frames(bytearray(fake_inverter.short_frame(17)))[0]
        f14 = protocol.extract_frames(bytearray(fake_inverter.short_frame(14)))[0]
        self.assertIsNotNone(b.response_for(f17))
        self.assertIsNotNone(b.response_for(f14))
        self.assertTrue(b.done)

    def test_product_info(self):
        f = protocol.extract_frames(bytearray(fake_inverter.product_info("Q1-2400-E", "1.22")))[0]
        self.assertEqual(protocol.product_info(f), {"model": "Q1-2400-E", "firmware": "1.22"})


class TelemetryTest(unittest.TestCase):
    def test_decode(self):
        f = protocol.extract_frames(bytearray(fake_inverter.telemetry(7, 1234.5)))[0]
        self.assertTrue(protocol.is_telemetry(f))
        t = telemetry.decode(f.payload, "Q1-2400-E")
        self.assertEqual(len(t.strings), 4)
        self.assertAlmostEqual(t.ac_voltage, 231.0, places=1)
        self.assertAlmostEqual(t.ac_frequency, 49.98, places=1)
        self.assertAlmostEqual(t.energy_total, 1234.5, places=2)
        self.assertAlmostEqual(t.temperature, 38.5, places=1)
        self.assertEqual(t.state, telemetry.STATE_RUNNING)
        self.assertEqual(t.sequence, 7)

    def test_forum_reference_scaling(self):
        # forum capture of a Q1: raw offset 12 = 7393 -> 231.03 V
        p = bytearray(238)
        p[12:14] = (7393).to_bytes(2, "big")
        self.assertAlmostEqual(telemetry.decode(bytes(p), "Q1-2000-E").ac_voltage, 231.0, places=1)

    def test_m1_has_two_strings(self):
        self.assertEqual(len(telemetry.decode(bytes(238), "M1-800-E").strings), 2)


class ConfigTest(unittest.TestCase):
    def _load(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False) as fh:
            fh.write(textwrap.dedent(text))
        try:
            return config.load(fh.name)
        finally:
            os.unlink(fh.name)

    def test_valid(self):
        c = self._load("""
            [INVERTER0]
            name=Garagendach
            sn=66Q1
            deviceinstance=38
            phase=l1
            acposition=acoutput

            [INVERTER1]
            name=Carport
            sn=66Q2
            deviceinstance=39
            phase=3P
            acposition=acinput
        """)
        self.assertEqual(len(c.inverters), 2)
        self.assertEqual(c.inverters[0].phase, "L1")
        self.assertEqual(c.inverters[0].position, 1)
        self.assertEqual(c.listen_port, 14431)
        self.assertIn("66Q2", c.by_serial())

    def test_duplicate_instance(self):
        with self.assertRaises(config.ConfigError):
            self._load("""
                [INVERTER0]
                sn=A
                deviceinstance=38
                [INVERTER1]
                sn=B
                deviceinstance=38
            """)

    def test_bad_phase(self):
        with self.assertRaises(config.ConfigError):
            self._load("""
                [INVERTER0]
                sn=A
                deviceinstance=38
                phase=L4
            """)

    def test_sample_config_parses(self):
        c = config.load(os.path.join(ROOT, "config.sample.ini"))
        self.assertEqual(c.inverters[0].name, "Garage roof")


class I18nTest(unittest.TestCase):
    def test_placeholders_match(self):
        import string
        fields = lambda txt: {f for _, f, _, _ in string.Formatter().parse(txt) if f}
        for key, (en, de) in i18n.MESSAGES.items():
            self.assertEqual(fields(en), fields(de), key)

    def test_language_switch(self):
        try:
            i18n.set_language("de")
            self.assertEqual(i18n.t("main.stopped"), "beendet")
            i18n.set_language("en")
            self.assertEqual(i18n.t("main.stopped"), "stopped")
        finally:
            i18n.set_language("en")

    def test_banner_identical(self):
        # update.sh looks for this line - it must not depend on the language
        for key in ("main.start", "main.ready"):
            en, de = i18n.MESSAGES[key]
            self.assertEqual(en, de, key)
        # older update.sh (v0.3/v0.4) look for "Lausche auf"
        self.assertIn("Lausche auf", i18n.MESSAGES["main.ready"][0])

    def test_config_language(self):
        with tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False) as fh:
            fh.write("[GLOBAL]\nlanguage=de\n[INVERTER0]\nsn=A\n")
        try:
            with self.assertRaises(config.ConfigError) as cm:
                config.load(fh.name)
            self.assertIn("fehlt", str(cm.exception))
        finally:
            os.unlink(fh.name)
            i18n.set_language("en")


class ManagerNameTakenTest(unittest.TestCase):
    """A taken dbus name must not crash the service; it is retried later."""

    def test_retry_until_free(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("main", os.path.join(ROOT, "dbus-foxess-micro.py"))
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)
        from foxess.victron import NameTaken

        with tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False) as fh:
            fh.write("[INVERTER0]\nname=A\nsn=111\ndeviceinstance=40\n"
                     "[INVERTER1]\nname=B\nsn=222\ndeviceinstance=41\n")
        try:
            cfg = config.load(fh.name)
        finally:
            os.unlink(fh.name)

        taken = {"111"}

        def factory(inv):
            if inv.sn in taken:
                raise NameTaken("com.victronenergy.pvinverter.foxess_" + inv.sn, None)
            return object()

        with self.assertLogs("foxess", "INFO") as logs:
            m = main.Manager(cfg, factory)
            self.assertEqual(set(m.services), {"222"})
            self.assertEqual(set(m.pending), {"111"})
            m.retry_pending()                      # still taken: no second error line
            taken.clear()
            m.retry_pending()
        self.assertEqual(set(m.services), {"111", "222"})
        self.assertFalse(m.pending)
        self.assertEqual(sum("ERROR" in line for line in logs.output), 1)
        self.assertIn("111", m.offline)


class GuiPluginTest(unittest.TestCase):
    """The built gui-v2 plugin (gui-v2/v1|v2/FoxESS.json) and gui-plugin.sh."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_gui_plugins", os.path.join(ROOT, "tools", "build-gui-plugins.py"))
        self.build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.build)

    def page(self, variant, name):
        with open(os.path.join(ROOT, "gui-v2", "src", variant, name), encoding="utf-8") as fh:
            return fh.read()

    def test_json_up_to_date_and_valid(self):
        import base64
        import json
        from foxess.victron import PRODUCT_ID
        for variant, spec in self.build.PLUGINS.items():
            with open(self.build.json_path(variant), encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(data["name"], "FoxESS")
            self.assertEqual(data["sourceSha256"], self.build.source_hash(variant),
                             f"{variant}/FoxESS.json is stale: run tools/build-gui-plugins.py")
            self.assertTrue(base64.b64decode(data["resource"]).startswith(b"qres"))
            settings, devicelist = data["integrations"]
            self.assertEqual(settings, {"type": 1, "url": "qrc:/FoxESS/FoxESS_Settings.qml"})
            self.assertEqual(devicelist["type"], 2)
            self.assertEqual(int(devicelist["productId"], 16), PRODUCT_ID)
            self.assertEqual(devicelist["url"], f"qrc:/FoxESS/{spec['page']}")
            for f in (spec["page"], self.build.SETTINGS_PAGE, *self.build.SUB_PAGES):
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "gui-v2", "src", variant, f)))

    def test_api_per_variant(self):
        for name in (self.build.PAGE, self.build.SETTINGS_PAGE, *self.build.SUB_PAGES):
            stable, legacy = self.page("v2", name), self.page("v1", name)
            # gui-v2 1.4+ refuses pages based on the internal Page type
            self.assertIn("import Victron.GuiPlugins\n", stable)
            self.assertNotIn("Victron.VenusOS", stable)
            self.assertIn("import Victron.VenusOS\n", legacy)
        self.assertIn("PluginDevicePage {", self.page("v2", self.build.PAGE))
        self.assertIn("PluginPage {", self.page("v2", self.build.SETTINGS_PAGE))
        self.assertIn("DeviceListPluginPage {", self.page("v1", self.build.PAGE))
        for variant in ("v1", "v2"):
            text = self.page(variant, self.build.PAGE)
            for i in range(4):                  # Victron numbering: PV1 = /Pv/0
                for q in ("V", "I", "P"):
                    self.assertIn(f'"/Pv/{i}/{q}"', text)
            self.assertNotIn('"/Pv/4/', text)
            upd = self.page(variant, "FoxESS_Update.qml")
            for path in ("/Update/Installed", "/Update/Available", "/Update/Check", "/Update/Install",
                         "/Settings/FoxEssMicro/UpdateChannel"):
                self.assertIn(path, upd)
            cur = self.page(variant, "FoxESS_Curtail.qml")
            from foxess.curtail import CurtailService
            menu = self.page(variant, self.build.SETTINGS_PAGE)
            for key, (path, *_rest) in CurtailService.SETTINGS.items():
                self.assertIn(path.rsplit("/", 1)[1], menu if key == "untested" else cur, key)
            page = self.page(variant, self.build.PAGE)
            self.assertIn('"/Settings/FoxEssMicro/Inverter/"', page)
            self.assertIn('"/PowerLimit"', page)
            from foxess.curtail import inverter_setting
            self.assertEqual(inverter_setting("66Q-1/2"), "/Settings/FoxEssMicro/Inverter/66Q_1_2/PowerLimit")
            for path in ("/Curtail/State", "/Curtail/Contact", "/Curtail/InputType", "/Curtail/SetGenericIO"):
                self.assertIn(path, cur)
            menu = self.page(variant, self.build.SETTINGS_PAGE)
            for sub in self.build.SUB_PAGES:
                self.assertIn(sub, menu)
            for sub in ("FoxESS_Update.qml", "FoxESS_Curtail.qml"):
                self.assertIn(sub, self.page(variant, self.build.PAGE))
            diag = self.page(variant, "FoxESS_Diag.qml")
            for path in ("/Settings/FoxEssMicro/Diagnose", "/Diag/Export", "/Diag/Lines", "/Diag/Summary"):
                self.assertIn(path, diag)

    def test_only_installers_change_settings(self):
        """Every control that changes something needs the access level Installer,
        except "Check for updates" (only reads from GitHub)."""
        import re
        for variant, installer, user in (("v1", "VenusOS.User_AccessType_Installer", "VenusOS.User_AccessType_User"),
                                         ("v2", "PluginAccessLevel.Installer", "PluginAccessLevel.User")):
            for name in (self.build.PAGE, self.build.SETTINGS_PAGE, *self.build.SUB_PAGES):
                text = self.page(variant, name)
                # each writing control: Switch, SpinBox, RadioButtonGroup, Button
                blocks = re.findall(r"(?:Plugin)?List(?:Switch|SpinBox|RadioButtonGroup|Button) \{.*?\n\t{1,3}\}",
                                    text, re.S)
                for block in blocks:
                    if 'qsTrId("foxessmicro_check_now")' in block:
                        self.assertIn(user, block)
                        continue
                    self.assertIn(installer, block, f"{variant}/{name}: {block[:120]}")
                self.assertLessEqual(text.count(user), 1, f"{variant}/{name}")

    def test_translations(self):
        import re
        import struct
        used = set()
        for variant in self.build.PLUGINS:
            for name in (self.build.PAGE, self.build.SETTINGS_PAGE, *self.build.SUB_PAGES):
                used |= set(re.findall(r'qsTrId\("([^"]+)"\)', self.page(variant, name)))
        used.add(self.build.TITLE)
        for msg_id in used:
            self.assertIn(msg_id, self.build.TRANSLATIONS)
            self.assertEqual(set(self.build.TRANSLATIONS[msg_id]), {"en", "de"}, msg_id)

        # look an id up the way QTranslator does: hash table -> message
        def lookup(qm, msg_id):
            pos, sections = 16, {}
            while pos < len(qm):
                tag, n = qm[pos], struct.unpack(">I", qm[pos + 1:pos + 5])[0]
                sections[tag] = qm[pos + 5:pos + 5 + n]
                pos += 5 + n
            h = self.build._elf_hash(msg_id.encode())
            table, msgs = sections[0x42], sections[0x69]
            for i in range(0, len(table), 8):
                hh, off = struct.unpack(">II", table[i:i + 8])
                if hh != h:
                    continue
                tr, src = None, None
                while msgs[off] != 1:
                    tag, n = msgs[off], struct.unpack(">I", msgs[off + 1:off + 5])[0]
                    data = msgs[off + 5:off + 5 + n]
                    if tag == 3:
                        tr = data.decode("utf-16-be")
                    elif tag == 6:
                        src = data.decode()
                    off += 5 + n
                if src == msg_id:
                    return tr
            return None

        de = self.build.write_qm({k: v["de"] for k, v in self.build.TRANSLATIONS.items()}, "de")
        self.assertEqual(lookup(de, "foxessmicro_pv_strings"), "FoxESS")
        self.assertEqual(lookup(de, "foxessmicro_update_title"), "Software-Update")
        self.assertIsNone(lookup(de, "unknown"))

        import json
        for variant in self.build.PLUGINS:
            with open(self.build.json_path(variant), encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(data["translations"], ["qrc:/FoxESS/FoxESS_en.qm", "qrc:/FoxESS/FoxESS_de.qm"])
            self.assertEqual(data["integrations"][1]["title"], "foxessmicro_pv_strings")

    def test_gui_plugin_sh_picks_one_variant(self):
        import shutil
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            fox = os.path.join(tmp, "fox")
            shutil.copytree(os.path.join(ROOT, "gui-v2"), os.path.join(fox, "gui-v2"))
            ver = os.path.join(tmp, "version")
            apps = os.path.join(tmp, "apps")
            env = dict(os.environ, FOX_DIR=fox, FOX_APPS=apps, FOX_VENUS_VERSION=ver, FOXESS_LANG="en")
            installed = os.path.join(apps, "available", "FoxESS", "gui-v2", "FoxESS.json")

            def run(*args):
                subprocess.run(["sh", os.path.join(ROOT, "gui-plugin.sh"), *args], env=env, check=True, capture_output=True)
                d = os.path.join(apps, "enabled")
                return sorted(os.listdir(d)) if os.path.isdir(d) else []

            def variant():
                with open(installed, "rb") as fh:
                    data = fh.read()
                for v in ("v1", "v2"):
                    with open(os.path.join(ROOT, "gui-v2", v, "FoxESS.json"), "rb") as fh:
                        if fh.read() == data:
                            return v
                return None

            # leftovers of v0.7.1 are removed
            for old in ("FoxEssMicroV1", "FoxEssMicro"):
                os.makedirs(os.path.join(apps, "available", old, "gui-v2"))
                os.makedirs(os.path.join(apps, "enabled"), exist_ok=True)
                os.symlink(os.path.join(apps, "available", old), os.path.join(apps, "enabled", old))

            for version, want, var in (("v3.60", [], None), ("v3.70", ["FoxESS"], "v1"), ("v3.86", ["FoxESS"], "v1"),
                                       ("v3.90~15", ["FoxESS"], "v2"), ("v4.02", ["FoxESS"], "v2")):
                with open(ver, "w") as fh:
                    fh.write(version + "\n20261203\n")
                self.assertEqual(run(), want, version)
                if var:
                    self.assertEqual(variant(), var, version)
            self.assertFalse(os.path.exists(os.path.join(apps, "available", "FoxEssMicroV1")))
            self.assertEqual(run("off"), [])
            self.assertEqual(run(), [])                     # stays off at boot
            self.assertEqual(run("on"), ["FoxESS"])
            self.assertEqual(run("remove"), [])
            self.assertFalse(os.listdir(os.path.join(apps, "available")))


class UpdateCoreTest(unittest.TestCase):
    """foxess/updater.py without dbus."""

    def setUp(self):
        from foxess import updater
        self.updater = updater
        self.tmp = tempfile.mkdtemp()
        self.values = {}
        self.fetched = []

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    SHA1 = "1" * 40
    SHA2 = "2" * 40

    def core(self, installed="0.7.1", remote="0.8.0", update_sh=None, commit=None):
        self.commit = commit or self.SHA1

        def fetch(channel):
            self.fetched.append(channel)
            if isinstance(remote, Exception):
                raise remote
            return remote
        return self.updater.UpdateCore(lambda p, v: self.values.__setitem__(p, v), installed=installed,
                                       state_dir=self.tmp, update_sh=update_sh or "/nonexistent",
                                       fetch=fetch, fetch_commit=lambda ch: self.commit, run_async=False)

    def wait_result(self, c):
        import time
        for _ in range(50):
            if not c.poll_result():
                return
            time.sleep(0.1)

    def test_develop_offers_only_new_commits(self):
        script = os.path.join(self.tmp, "fake-update.sh")
        with open(script, "w") as fh:
            fh.write('echo ">> v0.8.0-dev laeuft. Update erfolgreich (v0.8.0-dev -> v0.8.0-dev)."\n')
        c = self.core(installed="0.8.0-dev", remote="0.8.0-dev", update_sh=script)
        c.set_channel(1)
        c.check()                                   # installed commit unknown: offer it
        self.assertEqual(self.values["/Update/IsNewer"], 1)
        self.assertEqual(self.values["/Update/AvailableCommit"], self.SHA1[:7])
        self.assertTrue(c.install())
        c2 = self.core(installed="0.8.0-dev", remote="0.8.0-dev", update_sh=script)
        c2.set_channel(1)
        self.wait_result(c2)
        self.assertEqual(self.values["/Update/InstalledCommit"], self.SHA1[:7])
        self.assertEqual(self.values["/Update/IsNewer"], 0)   # same commit: no button
        self.assertFalse(c2.install())
        self.commit = self.SHA2                     # new commit on develop
        c2.check()
        self.assertEqual(self.values["/Update/IsNewer"], 1)
        # the record belongs to the installed version only
        c3 = self.core(installed="0.9.0", remote="0.8.0-dev")
        self.assertEqual(c3.installed_commit, "")

    def test_versions(self):
        u = self.updater
        self.assertTrue(u.is_newer("0.8.0", "0.7.1"))
        self.assertTrue(u.is_newer("0.7.10", "0.7.9"))
        self.assertFalse(u.is_newer("0.7.1", "0.7.1"))
        self.assertFalse(u.is_newer("0.7.0", "0.7.1"))
        self.assertTrue(u.is_newer("0.8.0", "0.8.0-dev"))     # release after its pre-release
        self.assertFalse(u.is_newer("0.8.0-dev", "0.8.0"))
        self.assertFalse(u.is_newer("", "0.7.1"))
        self.assertFalse(u.is_newer("garbage", "0.7.1"))
        self.assertEqual(u.update_args("stable"), [])
        self.assertEqual(u.update_args("develop"), ["--develop", "-f"])

    def test_check_stable(self):
        c = self.core()
        c.set_channel(0)
        c.check()
        self.assertEqual(self.fetched, ["stable"])
        self.assertEqual(self.values["/Update/Available"], "0.8.0")
        self.assertEqual(self.values["/Update/IsNewer"], 1)
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_IDLE)
        self.assertGreater(self.values["/Update/LastCheck"], 0)

    def test_check_develop_and_failure(self):
        c = self.core(remote=RuntimeError("wget exit 4"))
        c.set_channel(1)
        self.assertEqual(self.values["/Update/Channel"], 1)
        with self.assertLogs("foxess.update", "WARNING"):
            c.check()
        self.assertEqual(self.fetched, ["develop"])
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_CHECK_FAILED)
        self.assertIn("wget exit 4", self.values["/Update/Message"])

    def test_back_to_stable_from_develop(self):
        u = self.updater
        self.assertTrue(u.is_prerelease("0.8.0-dev"))
        self.assertFalse(u.is_prerelease("0.8.0"))
        # develop installed: the matching release is an update, an older one (>= 0.8.0) the way back
        for installed, remote, newer, switch in (("0.8.0-dev", "0.8.0", 1, 0), ("0.9.0-dev", "0.8.0", 1, 1),
                                                 ("0.8.0-dev", "0.7.1", 0, 0)):   # 0.7.1: no update page
            self.values.clear()
            c = self.core(installed=installed, remote=remote)
            c.set_channel(0)
            c.check()
            self.assertEqual(self.values["/Update/IsNewer"], newer, (installed, remote))
            self.assertEqual(self.values["/Update/IsSwitch"], switch, (installed, remote))
        # a release installed: an older stable is never offered
        c = self.core(installed="0.8.0", remote="0.7.1")
        c.set_channel(0)
        c.check()
        self.assertEqual(self.values["/Update/IsNewer"], 0)
        self.assertEqual(self.values["/Update/IsSwitch"], 0)
        self.assertFalse(c.install())

    def test_stale_marker_is_dropped(self):
        # left by a GUI switch to 0.7.1 (no update page); later 0.8.0 came via the command line
        with open(os.path.join(self.tmp, "running"), "w") as fh:
            fh.write("1796340000 stable 0.7.1 - 0.8.0-dev\n")
        with open(os.path.join(self.tmp, "result"), "w") as fh:
            fh.write("0\n")
        with open(os.path.join(self.tmp, "log"), "w") as fh:
            fh.write(">> v0.7.1 laeuft. Update erfolgreich (v0.8.0-dev -> v0.7.1).\n")
        c = self.core(installed="0.8.0")
        self.assertFalse(c.poll_result())
        self.assertNotIn("/Update/State", self.values)        # nothing shown
        self.assertEqual(os.listdir(self.tmp), [])
        # the old marker format (4 fields) is treated the same way
        with open(os.path.join(self.tmp, "running"), "w") as fh:
            fh.write("1796340000 stable 0.7.1 -\n")
        with open(os.path.join(self.tmp, "result"), "w") as fh:
            fh.write("0\n")
        self.assertFalse(self.core(installed="0.8.0").poll_result())
        self.assertNotIn("/Update/State", self.values)

    def test_install_only_when_newer_on_stable(self):
        c = self.core(remote="0.7.1")
        c.set_channel(0)
        c.check()
        self.assertFalse(c.install())          # nothing newer on stable

    def test_install_runs_update_sh_and_reports_after_restart(self):
        import time
        script = os.path.join(self.tmp, "fake-update.sh")
        with open(script, "w") as fh:
            fh.write('echo ">> args: $*"\necho ">> v0.8.0 laeuft. Update erfolgreich (v0.7.1 -> v0.8.0)."\n'
                     'echo ">> Sicherung der alten Version: /data/x.bak"\nexit 0\n')
        c = self.core(update_sh=script)
        c.set_channel(1)
        c.check()
        self.assertTrue(c.install())
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_UPDATING)
        c.set_channel(0)   # as after switching back to stable
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "running")))
        # a new process (after the restart) picks the result up
        self.values.clear()
        c2 = self.core(installed="0.8.0", update_sh=script)   # the new version after the restart
        self.wait_result(c2)
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_UPDATED)
        self.assertEqual(self.values["/Update/Message"], "v0.8.0 laeuft. Update erfolgreich (v0.7.1 -> v0.8.0).")
        with open(os.path.join(self.tmp, "log")) as fh:
            self.assertIn("args: --develop -f", fh.read())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "running")))
        # the check right after the update keeps the result visible
        self.assertEqual(self.fetched[-1], "stable")
        self.assertEqual(self.values["/Update/Available"], "0.8.0")
        # a later check: still "Updated" while nothing newer is out ...
        c2.check()
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_UPDATED)
        # ... and "Update available" once there is
        c2.fetch = lambda ch: "0.9.0"
        c2.check()
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_IDLE)
        self.assertEqual(self.values["/Update/IsNewer"], 1)

    def test_failed_update_shows_error_line(self):
        import time
        script = os.path.join(self.tmp, "fake-update.sh")
        with open(script, "w") as fh:
            fh.write('echo ">> lade"\necho "FEHLER: Archiv defekt." >&2\nexit 1\n')
        c = self.core(update_sh=script)
        c.set_channel(0)
        c.check()
        self.assertTrue(c.install())
        for _ in range(50):
            if not c.poll_result():
                break
            time.sleep(0.1)
        # still failed after the check that follows, although 0.8.0 is newer: retry stays possible
        self.assertEqual(self.values["/Update/State"], self.updater.STATE_UPDATE_FAILED)
        self.assertEqual(self.values["/Update/Message"], "FEHLER: Archiv defekt.")
        self.assertEqual(self.values["/Update/IsNewer"], 1)


if __name__ == "__main__":
    unittest.main()


class CommandProtocolTest(unittest.TestCase):
    def test_read_write_round_trip_with_fake_inverter(self):
        regs = {protocol.REG_POWER_LIMIT: 80}
        key = protocol.request_key(0xF001)
        (req,) = protocol.extract_frames(bytearray(protocol.build_read_holding(key, protocol.REG_POWER_LIMIT)))
        (ans,) = protocol.extract_frames(bytearray(fake_inverter.modbus_answer(req, regs)))
        self.assertTrue(ans.valid_crc)
        self.assertEqual(protocol.response_key(ans), key)
        self.assertEqual(protocol.parse_response(ans, protocol.FN_READ_HOLDING), protocol.CommandResult(True, 80))

        (req,) = protocol.extract_frames(bytearray(protocol.build_write_single(key, protocol.REG_POWER_LIMIT, 25)))
        (ans,) = protocol.extract_frames(bytearray(fake_inverter.modbus_answer(req, regs)))
        self.assertEqual(protocol.parse_response(ans, protocol.FN_WRITE_SINGLE), protocol.CommandResult(True, 25))
        self.assertEqual(regs[protocol.REG_POWER_LIMIT], 25)

        (req,) = protocol.extract_frames(bytearray(protocol.build_read_holding(key, 0x1234)))
        (ans,) = protocol.extract_frames(bytearray(fake_inverter.modbus_answer(req, regs)))
        res = protocol.parse_response(ans, protocol.FN_READ_HOLDING)
        self.assertFalse(res.ok)
        self.assertIn("exception", res.error)
        # telemetry frames are no answers
        (tel,) = protocol.extract_frames(bytearray(fake_inverter.telemetry(1, 0.0, 20)))
        self.assertIsNone(protocol.response_key(tel))

    def test_supported_models(self):
        self.assertTrue(protocol.supports_power_limit("M1-800-E", "1.80"))
        self.assertTrue(protocol.supports_power_limit("M1-1200-E", "2.03"))
        self.assertFalse(protocol.supports_power_limit("M1-800-E", "1.77"))
        self.assertFalse(protocol.supports_power_limit("Q1-2400-E", "1.90"))   # not verified on Q1
        self.assertFalse(protocol.supports_power_limit("", ""))


class CurtailHelpers:
    """Simulated inverters that answer at once (mixin for the curtailment tests)."""

    def setUp(self):
        from foxess import curtail
        self.curtail = curtail
        self.tmp = tempfile.TemporaryDirectory()
        self.store = os.path.join(self.tmp.name, "curtail.json")
        self.regs = {}          # serial -> register value
        self.sent = []          # (serial, function, value)
        self.published = {}

    def tearDown(self):
        self.tmp.cleanup()

    def send(self, serial, function, address, value, done):
        self.assertEqual(address, protocol.REG_POWER_LIMIT)
        self.sent.append((serial, function, value))
        if serial not in self.regs:
            done(protocol.CommandResult(False, error="timeout"))
        elif function == protocol.FN_READ_HOLDING:
            done(protocol.CommandResult(True, self.regs[serial]))
        else:
            self.regs[serial] = value
            done(protocol.CommandResult(True, value))

    def core(self):
        c = self.curtail.CurtailCore(self.send, lambda p, v: self.published.__setitem__(p, v), store=self.store)
        return c

    def online(self, c, serial, name, model, firmware, maxpower):
        if not any(i == serial for i in c.inverters):
            c.add_inverter(serial, name, maxpower)
        c.session_started(serial)
        c.set_info(serial, model, firmware, maxpower)
        c.data_received(serial)

    def writes(self):
        return [(s, v) for s, f, v in self.sent if f == protocol.FN_WRITE_SINGLE]

class CurtailCoreTest(CurtailHelpers, unittest.TestCase):
    """foxess/curtail.py: feed-in curtailment."""

    def test_curtail_and_restore_the_inverters_own_limit(self):
        S = self.curtail
        self.regs = {"A": 100, "B": 50}          # B: 1200 W model limited to 600 W by its owner
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        self.online(c, "B", "Carport", "M1-1200-E", "1.80", 1200)
        self.assertEqual(self.writes(), [])       # only read, nothing written while switched off
        self.assertEqual(c.state, S.STATE_OFF)

        c.set_settings(S.Settings(enabled=True, input=1, active_when=S.ACTIVE_WHEN_CLOSED, power=600))
        c.set_contact(False)                      # open: no signal
        self.assertEqual(c.state, S.STATE_STANDBY)
        self.assertEqual(self.writes(), [])

        c.set_contact(True)                       # control box closes the contact
        self.assertEqual(c.state, S.STATE_ACTIVE)
        # 600 W of the normal 800 + 600 W, in proportion: 42 % of 800 W, 21 % of 1200 W
        self.assertEqual(self.regs, {"A": 42, "B": 21})
        self.assertEqual(self.published["/Curtail/Power"], 600)

        c.set_contact(False)                      # signal gone: back to each own limit
        self.assertEqual(self.regs, {"A": 100, "B": 50})
        self.assertEqual(c.state, S.STATE_STANDBY)
        n = len(self.sent)
        c.step()
        self.assertEqual(len(self.sent), n)       # nothing more to do

    def test_limit_never_above_the_own_limit(self):
        S = self.curtail
        self.regs = {"A": 20}
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        c.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 600))   # 75 % > own 20 %
        c.set_contact(True)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.regs["A"], 20)

    def test_q1_is_read_but_never_written(self):
        S = self.curtail
        self.regs = {"Q": 100}
        c = self.core()
        self.online(c, "Q", "Dach", "Q1-2400-E", "1.90", 2400)
        c.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 0))
        c.set_contact(True)
        self.assertEqual(self.writes(), [])
        self.assertIn((("Q", protocol.FN_READ_HOLDING, 1)), self.sent)
        self.assertIn("Q1-2400-E", self.published["/Curtail/Message"])
        self.assertIsNone(c.factor())

    def test_restart_while_curtailed_keeps_the_base(self):
        S = self.curtail
        self.regs = {"A": 100}
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        c.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 200))
        c.set_contact(True)
        self.assertEqual(self.regs["A"], 25)

        c2 = self.core()                          # service restarted, inverter still at 25 %
        self.online(c2, "A", "Garage", "M1-800-E", "1.80", 800)
        c2.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 200))
        c2.set_contact(False)
        self.assertEqual(self.regs["A"], 100)     # the stored base, not the 25 % found

    def test_switched_off_while_curtailed_restores(self):
        S = self.curtail
        self.regs = {"A": 100}
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        c.set_settings(S.Settings(True, 2, S.ACTIVE_WHEN_OPEN, 400))
        c.set_contact(False)                      # open contact = signal with ActiveWhen open
        self.assertEqual(self.regs["A"], 50)
        c.set_settings(S.Settings(False, 2, S.ACTIVE_WHEN_OPEN, 400))
        self.assertEqual(self.regs["A"], 100)

    def test_unreadable_input_and_offline_inverter(self):
        S = self.curtail
        self.regs = {"A": 100}
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        c.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 0))
        c.set_contact(None)
        self.assertEqual(c.state, S.STATE_NO_INPUT)
        self.assertEqual(self.writes(), [])

        c.disconnected("A")
        c.set_contact(True)                       # signal while the inverter is away
        self.assertEqual(self.writes(), [])
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)   # back: read, then limit
        self.assertEqual(self.regs["A"], 0)

    def test_failed_write_is_retried_later(self):
        S = self.curtail
        now = [0.0]
        c = self.curtail.CurtailCore(self.send, lambda p, v: None, store=self.store, now=lambda: now[0])
        self.regs = {"A": 100}
        c.add_inverter("A", "Garage", 800)
        c.session_started("A")
        c.set_info("A", "M1-800-E", "1.80", 800)
        c.data_received("A")
        del self.regs["A"]                        # inverter stops answering
        c.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 400))
        c.set_contact(True)
        self.assertEqual(c.inverters["A"].error, "timeout")
        n = len(self.sent)
        c.step()
        self.assertEqual(len(self.sent), n)       # waits RETRY seconds
        self.regs["A"] = 100
        now[0] += S.RETRY + 1
        c.step()
        self.assertEqual(self.regs["A"], 50)


class PowerLimitTest(CurtailHelpers, unittest.TestCase):
    """Permanent limit per inverter, combined with §9, and the experimental switch."""

    def test_permanent_limit_and_back(self):
        self.regs = {"A": 100}
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        c.set_limit("A", 600)
        self.assertEqual(self.regs["A"], 75)
        self.assertEqual(c.inverters["A"].written, 75)
        c.set_limit("A", 0)                       # no own limit any more: the original again
        self.assertEqual(self.regs["A"], 100)
        self.assertIsNone(c.inverters["A"].written)

    def test_permanent_limit_survives_reconnect_and_curtailment_on_top(self):
        S = self.curtail
        self.regs = {"A": 100, "B": 100}
        c = self.core()
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)
        self.online(c, "B", "Carport", "M1-1200-E", "1.80", 1200)
        c.set_limit("A", 600)
        self.assertEqual(self.regs, {"A": 75, "B": 100})
        c.set_settings(S.Settings(True, 1, S.ACTIVE_WHEN_CLOSED, 900))
        c.set_contact(True)                       # 900 W of normal 600 + 1200 W: half each
        self.assertEqual(self.regs, {"A": 37, "B": 50})
        c.set_contact(False)
        self.assertEqual(self.regs, {"A": 75, "B": 100})
        n = len(self.sent)
        self.online(c, "A", "Garage", "M1-800-E", "1.80", 800)   # next morning: 75 % still in
        self.assertEqual(len(self.writes()), len([x for x in self.sent[:n] if x[1] == protocol.FN_WRITE_SINGLE]))
        self.assertEqual(c.inverters["A"].base, 100)

    def test_untested_model_needs_the_switch_and_a_plausible_register(self):
        self.regs = {"Q": 100, "X": 5000}
        c = self.core()
        self.online(c, "Q", "Dach", "Q1-2400-E", "1.90", 2400)
        self.online(c, "X", "Fremd", "Q1-2000-E", "1.90", 2000)
        c.set_limit("Q", 1200)
        c.set_limit("X", 1000)
        self.assertEqual(self.writes(), [])
        c.set_untested(True)
        self.assertEqual(self.regs, {"Q": 50, "X": 5000})     # X: 5000 is no percentage
        self.assertEqual(self.published.get("/Curtail/Message", "").count("50 %"), 1)

    def test_write_not_taken_is_reported(self):
        self.regs = {"Q": 100}
        c = self.core()
        self.online(c, "Q", "Dach", "Q1-2400-E", "1.90", 2400)
        c.set_untested(True)
        real = self.send

        def ignoring(serial, function, address, value, done):
            if function == protocol.FN_WRITE_SINGLE:     # answers OK but keeps the old value
                self.sent.append((serial, function, value))
                done(protocol.CommandResult(True, value))
            else:
                real(serial, function, address, value, done)
        c.send = ignoring
        c.set_limit("Q", 1200)
        self.assertIn("100", c.inverters["Q"].error)
        self.assertEqual(c.inverters["Q"].current, 100)
        self.assertIsNone(c.inverters["Q"].written)


class DiagTest(unittest.TestCase):
    def test_log_ring_export_and_auto_off(self):
        import logging
        from foxess import diag
        with tempfile.TemporaryDirectory() as tmp:
            now = [1_800_000_000.0]
            d = diag.DiagCore(os.path.join(tmp, "diag"), summary=lambda: "SUMMARY", now=lambda: now[0])
            lg = logging.getLogger("foxess.test")
            lg.debug("before")                      # not recorded: off
            d.set(True)
            try:
                lg.debug("frame 7f 7f")
                lg.info("limit set")
                self.assertTrue(d.lines().startswith(d.ring.lines[-1]))   # newest first
                self.assertIn("frame 7f 7f", d.lines())
                self.assertNotIn("before", d.lines())
                self.assertEqual(d.remaining(), 24 * 60)
                media = os.path.join(tmp, "media")
                os.makedirs(media)
                name = d.export(media)
                with open(os.path.join(media, name), encoding="utf-8") as fh:
                    text = fh.read()
                self.assertIn("SUMMARY", text)
                self.assertIn("frame 7f 7f", text)
                self.assertFalse(d.expired())
                now[0] += diag.AUTO_OFF + 1
                self.assertTrue(d.expired())
            finally:
                d.set(False)
            self.assertEqual(logging.getLogger("foxess").level, logging.NOTSET)
            lg.debug("line written later")
            self.assertNotIn("written later", d.lines())

    def test_removable_media(self):
        from foxess import diag
        with tempfile.NamedTemporaryFile("w", delete=False) as fh:
            fh.write("/dev/mmcblk1p5 /data ext4 rw,noatime 0 0\n"
                     "/dev/sda1 /media/sda1 vfat rw,relatime 0 0\n"
                     "/dev/sdb1 /media/sdb1 vfat ro,relatime 0 0\n")
        try:
            self.assertEqual(diag.removable_media(fh.name), ["/media/sda1"])
        finally:
            os.unlink(fh.name)


class ServerCommandTest(unittest.TestCase):
    """FoxServer.command() against the simulated inverter over TLS."""

    def test_read_and_write_over_tls(self):
        import shutil
        import socket
        import ssl
        import threading
        from foxess import server
        if not shutil.which("openssl"):
            self.skipTest("openssl missing")
        with tempfile.TemporaryDirectory() as tmp:
            cert, key = os.path.join(tmp, "c.pem"), os.path.join(tmp, "k.pem")
            server.ensure_certificate(cert, key)
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            registered = threading.Event()
            srv = server.FoxServer("127.0.0.1", port, server.make_ssl_context(cert, key),
                                   server.Callbacks(on_telemetry=lambda s, t: registered.set()))
            srv.start()
            self.assertTrue(srv.ready.wait(5))

            regs = {protocol.REG_POWER_LIMIT: 100}
            stop = threading.Event()

            def inverter():
                ctx = ssl.create_default_context()
                ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
                with socket.create_connection(("127.0.0.1", port)) as raw, ctx.wrap_socket(raw) as s:
                    s.settimeout(0.2)
                    buf = bytearray()
                    for frame in (fake_inverter.registration("S1"), fake_inverter.short_frame(17),
                                  fake_inverter.short_frame(14)):
                        s.sendall(frame)
                        while not protocol.extract_frames(buf):
                            try:
                                buf.extend(s.recv(4096))
                            except socket.timeout:
                                pass
                    s.sendall(fake_inverter.telemetry(1, 0.0, 20))
                    while not stop.is_set():
                        try:
                            buf.extend(s.recv(4096))
                        except socket.timeout:
                            continue
                        for f in protocol.extract_frames(buf):
                            ans = fake_inverter.modbus_answer(f, regs)
                            if ans:
                                s.sendall(ans)

            th = threading.Thread(target=inverter, daemon=True)
            th.start()
            self.assertTrue(registered.wait(5))

            def call(function, value):
                box, ev = [], threading.Event()
                srv.command("S1", function, protocol.REG_POWER_LIMIT, value, lambda r: (box.append(r), ev.set()))
                self.assertTrue(ev.wait(5))
                return box[0]

            self.assertEqual(call(protocol.FN_READ_HOLDING, 1), protocol.CommandResult(True, 100))
            self.assertEqual(call(protocol.FN_WRITE_SINGLE, 40), protocol.CommandResult(True, 40))
            self.assertEqual(regs[protocol.REG_POWER_LIMIT], 40)
            box, ev = [], threading.Event()
            srv.command("unknown", protocol.FN_READ_HOLDING, protocol.REG_POWER_LIMIT, 1,
                        lambda r: (box.append(r), ev.set()))
            self.assertTrue(ev.wait(5))
            self.assertEqual(box[0].error, "not connected")
            stop.set()
            th.join(2)
