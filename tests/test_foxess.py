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
    """The built gui-v2 plugins (gui-v2/*.json) and gui-plugin.sh."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_gui_plugins", os.path.join(ROOT, "tools", "build-gui-plugins.py"))
        self.build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.build)

    def test_json_up_to_date_and_valid(self):
        import base64
        import json
        from foxess.victron import PRODUCT_ID
        for name, spec in self.build.PLUGINS.items():
            with open(os.path.join(ROOT, "gui-v2", name + ".json"), encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(data["name"], name)
            self.assertEqual(data["sourceSha256"], self.build.source_hash(name),
                             f"{name}.json is stale: run tools/build-gui-plugins.py")
            self.assertTrue(base64.b64decode(data["resource"]).startswith(b"qres"))
            (integ,) = data["integrations"]
            self.assertEqual(integ["type"], 2)
            self.assertEqual(int(integ["productId"], 16), PRODUCT_ID)
            self.assertEqual(integ["url"], f"qrc:/{name}/{spec['page']}")
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "gui-v2", "src", name, spec["page"])))

    def test_api_per_variant(self):
        def page(name):
            spec = self.build.PLUGINS[name]
            with open(os.path.join(ROOT, "gui-v2", "src", name, spec["page"]), encoding="utf-8") as fh:
                return fh.read()
        stable, legacy = page("FoxEssMicro"), page("FoxEssMicroV1")
        # gui-v2 1.4+ refuses pages based on the internal Page type
        self.assertIn("import Victron.GuiPlugins\n", stable)
        self.assertNotIn("Victron.VenusOS", stable)
        self.assertIn("PluginDevicePage {", stable)
        self.assertIn("DeviceListPluginPage {", legacy)
        for text in (stable, legacy):
            for i in range(4):                  # Victron numbering: PV1 = /Pv/0
                for q in ("V", "I", "P"):
                    self.assertIn(f'"/Pv/{i}/{q}"', text)
            self.assertNotIn('"/Pv/4/', text)

    def test_translations(self):
        import re
        import struct
        used = set()
        for name, spec in self.build.PLUGINS.items():
            with open(os.path.join(ROOT, "gui-v2", "src", name, spec["page"]), encoding="utf-8") as fh:
                used |= set(re.findall(r'qsTrId\("([^"]+)"\)', fh.read()))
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
        self.assertEqual(lookup(de, "foxessmicro_pv_strings"), "PV-Strings")
        self.assertEqual(lookup(de, "foxessmicro_no_device"), "(kein Gerät)")
        self.assertIsNone(lookup(de, "unknown"))

        import json
        for name in self.build.PLUGINS:
            with open(os.path.join(ROOT, "gui-v2", name + ".json"), encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(data["translations"], [f"qrc:/{name}/{name}_en.qm", f"qrc:/{name}/{name}_de.qm"])
            self.assertEqual(data["integrations"][0]["title"], "foxessmicro_pv_strings")

    def test_gui_plugin_sh_picks_one_plugin(self):
        import shutil
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            fox = os.path.join(tmp, "fox")
            shutil.copytree(os.path.join(ROOT, "gui-v2"), os.path.join(fox, "gui-v2"))
            ver = os.path.join(tmp, "version")
            apps = os.path.join(tmp, "apps")
            env = dict(os.environ, FOX_DIR=fox, FOX_APPS=apps, FOX_VENUS_VERSION=ver, FOXESS_LANG="en")

            def run(*args):
                subprocess.run(["sh", os.path.join(ROOT, "gui-plugin.sh"), *args], env=env, check=True, capture_output=True)
                d = os.path.join(apps, "enabled")
                return sorted(os.listdir(d)) if os.path.isdir(d) else []

            for version, want in (("v3.60", []), ("v3.70", ["FoxEssMicroV1"]), ("v3.86", ["FoxEssMicroV1"]),
                                  ("v3.90~15", ["FoxEssMicro"]), ("v4.02", ["FoxEssMicro"])):
                with open(ver, "w") as fh:
                    fh.write(version + "\n20261203\n")
                self.assertEqual(run(), want, version)
            self.assertEqual(run("off"), [])
            self.assertEqual(run(), [])                     # stays off at boot
            self.assertEqual(run("on"), ["FoxEssMicro"])
            self.assertEqual(run("remove"), [])
            self.assertFalse(os.listdir(os.path.join(apps, "available")))


if __name__ == "__main__":
    unittest.main()
