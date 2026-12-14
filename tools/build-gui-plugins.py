#!/usr/bin/env python3
"""Builds the gui-v2 UI plugins in gui-v2/ from the QML sources in gui-v2/src/.

A gui-v2 plugin is a JSON file with the QML pages packed as a base64 Qt resource
(rcc). GX devices have no Qt tools, so the built JSON files are part of the
repository and install.sh only copies them.

One plugin "FoxESS" in two variants, because gui-v2 changed its plugin API
(gui-plugin.sh installs the one that fits the Venus OS):

- v1: gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), internal types
- v2: gui-v2 v1.4.3+ (Venus OS 3.90+), stable API Victron.GuiPlugins

Both add the page "FoxESS" (PV strings, power limit) to the device page of every device with product
id 0xFFFF (Settings -> Devices -> <inverter>; it only shows data for
dbus-foxess-micro inverters) and the menu Settings -> Integrations -> UI plugins
-> FoxESS with the pages "Software update" and "Feed-in limit (§9 EEG)".

Needs Qt's rcc (qt6-base). Same output format as gui-v2's own
tools/gui-v2-plugin-compiler.py. Instead of lupdate/lrelease (qt6-tools) the
translations below are written as .qm files directly (write_qm); the pages use
qsTrId() with these ids. gui-v2 loads <Plugin>_en.qm as fallback and the file of
the GUI language, e.g. <Plugin>_de.qm.

    python3 tools/build-gui-plugins.py           # build
    python3 tools/build-gui-plugins.py --check   # are the JSON files up to date?
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "gui-v2", "src")
OUT = os.path.join(ROOT, "gui-v2")
NAME = "FoxESS"   # shown under Settings -> Integrations -> UI plugins; = app directory name

PRODUCT_ID = "0xFFFF"          # foxess/victron.py PRODUCT_ID
TITLE = "foxessmicro_pv_strings"   # translation id: list entry on the device page

# id -> {language: text}. "en" is required: gui-v2 shows the bare id without it.
TRANSLATIONS = {
    # list entry on the device page and title of that page
    "foxessmicro_pv_strings": {"en": "FoxESS", "de": "FoxESS"},
    "foxessmicro_no_data": {"en": "No FoxESS string data for this device.",
                            "de": "Keine FoxESS-String-Daten für dieses Gerät."},
    "foxessmicro_waiting": {"en": "Waiting for data...", "de": "Warte auf Daten..."},
    "foxessmicro_no_device": {"en": "(no device)", "de": "(kein Gerät)"},
    "foxessmicro_update_title": {"en": "Software update", "de": "Software-Update"},
    "foxessmicro_update_available_short": {"en": "v%1 available", "de": "v%1 verfügbar"},
    "foxessmicro_not_running": {"en": "The dbus-foxess-micro service is not running.",
                                "de": "Der Dienst dbus-foxess-micro läuft nicht."},
    "foxessmicro_installed": {"en": "Installed", "de": "Installiert"},
    "foxessmicro_channel": {"en": "Update channel", "de": "Update-Kanal"},
    "foxessmicro_channel_stable": {"en": "Stable (releases)", "de": "Stable (Releases)"},
    "foxessmicro_channel_develop": {"en": "Develop (untested)", "de": "Develop (ungetestet)"},
    "foxessmicro_available": {"en": "Available", "de": "Verfügbar"},
    "foxessmicro_last_check": {"en": "Last check", "de": "Zuletzt geprüft"},
    "foxessmicro_state_checking": {"en": "Checking...", "de": "Prüfe..."},
    "foxessmicro_state_updating": {"en": "Updating...", "de": "Update läuft..."},
    "foxessmicro_state_updated": {"en": "Updated", "de": "Aktualisiert"},
    "foxessmicro_state_update_failed": {"en": "Update failed", "de": "Update fehlgeschlagen"},
    "foxessmicro_state_check_failed": {"en": "Check failed", "de": "Prüfung fehlgeschlagen"},
    "foxessmicro_state_update_available": {"en": "Update available", "de": "Update verfügbar"},
    "foxessmicro_state_up_to_date": {"en": "Up to date", "de": "Aktuell"},
    "foxessmicro_state_develop_installed": {"en": "Development version installed", "de": "Entwicklungsstand installiert"},
    "foxessmicro_back_to_stable": {"en": "Back to stable", "de": "Zurück zu Stable"},
    "foxessmicro_back_to_stable_hint": {
        "en": "Replaces the development version with the current release. Versions before 0.8.0 have no update page.",
        "de": "Ersetzt den Entwicklungsstand durch das aktuelle Release. Versionen vor 0.8.0 haben keine Update-Seite."},
    "foxessmicro_check_now": {"en": "Check for updates", "de": "Nach Updates suchen"},
    "foxessmicro_check": {"en": "Check", "de": "Prüfen"},
    "foxessmicro_install_update": {"en": "Install update", "de": "Update installieren"},
    "foxessmicro_install_develop": {"en": "Install develop version", "de": "Develop-Version installieren"},
    "foxessmicro_install_hint": {
        "en": "The service restarts. If the new version does not start, the old one is restored.",
        "de": "Der Dienst startet neu. Startet die neue Version nicht, wird die alte wiederhergestellt."},
    "foxessmicro_develop_warning": {
        "en": "Untested development state, for testing only. Back to releases: choose Stable and install.",
        "de": "Ungetesteter Entwicklungsstand, nur zum Testen. Zurück zu Releases: Stable wählen und installieren."},
    "foxessmicro_reload_hint": {
        "en": "Remote Console: after an update reload the page in the browser, otherwise new pages are missing.",
        "de": "Remote Console: nach einem Update die Seite im Browser neu laden, sonst fehlen neue Anzeigen."},
    # feed-in curtailment (§9 EEG)
    "foxessmicro_curtail_title": {"en": "Feed-in limit (§9 EEG)", "de": "Einspeisebegrenzung (§9 EEG)"},
    "foxessmicro_curtail_off": {"en": "Off", "de": "Aus"},
    "foxessmicro_curtail_standby": {"en": "Ready, no signal", "de": "Bereit, kein Signal"},
    "foxessmicro_curtail_active": {"en": "Active: %1 W", "de": "Aktiv: %1 W"},
    "foxessmicro_curtail_no_input": {"en": "Input not readable", "de": "Eingang nicht lesbar"},
    "foxessmicro_curtail_enable": {"en": "Limit FoxESS inverters", "de": "FoxESS-Wechselrichter abregeln"},
    "foxessmicro_curtail_enable_hint": {
        "en": "While the grid operator's control box switches the digital input, all FoxESS inverters are limited "
              "to the power below. Wire the contact to AUX1 of the MultiPlus and, through a coupling relay, to a "
              "digital input of the GX.",
        "de": "Solange die Steuerbox des Netzbetreibers den Digitaleingang schaltet, werden alle FoxESS-"
              "Wechselrichter auf die Leistung unten begrenzt. Den Kontakt auf AUX1 des MultiPlus und über ein "
              "Koppelrelais auf einen Digitaleingang des GX legen."},
    "foxessmicro_curtail_input": {"en": "Digital input", "de": "Digitaleingang"},
    "foxessmicro_curtail_input_n": {"en": "Digital input %1", "de": "Digitaleingang %1"},
    "foxessmicro_curtail_active_when": {"en": "Limit when the contact is", "de": "Abregeln, wenn Kontakt"},
    "foxessmicro_contact_closed": {"en": "closed", "de": "geschlossen"},
    "foxessmicro_contact_open": {"en": "open", "de": "offen"},
    "foxessmicro_curtail_power": {"en": "Power while limited", "de": "Leistung bei Abregelung"},
    "foxessmicro_curtail_power_hint": {
        "en": "Total of all FoxESS inverters, split in proportion to their normal limits and never above them. "
              "0 W = no feed-in.",
        "de": "Summe aller FoxESS-Wechselrichter, aufgeteilt im Verhältnis ihrer normalen Grenzen und nie darüber. "
              "0 W = keine Einspeisung."},
    "foxessmicro_curtail_contact": {"en": "Contact at digital input %1", "de": "Kontakt an Digitaleingang %1"},
    "foxessmicro_curtail_type_hint": {
        "en": "Input type is \"%1\". To be read it must be \"Generic I/O\".",
        "de": "Eingangstyp ist „%1“. Zum Auslesen muss er „Generic I/O“ sein."},
    "foxessmicro_curtail_set_generic": {"en": "Set digital input %1 to Generic I/O",
                                        "de": "Digitaleingang %1 auf Generic I/O stellen"},
    "foxessmicro_curtail_set": {"en": "Set", "de": "Umstellen"},
    "foxessmicro_power_limit": {"en": "Limit in the inverter", "de": "Grenze im Wechselrichter"},
    "foxessmicro_power_limit_readonly": {
        "en": "Only read. Setting it is verified on M1 from firmware 1.80; for other models switch on \"untested "
              "models\" under Settings → Integrations → UI plugins → FoxESS.",
        "de": "Nur gelesen. Setzen ist bei M1 ab Firmware 1.80 geprüft; für andere Modelle „ungeprüfte Modelle“ "
              "unter Einstellungen → Integrationen → UI-Plugins → FoxESS einschalten."},
    "foxessmicro_power_limit_experimental": {
        "en": "Experimental: not verified on this model yet. Check that the AC power really stays below the limit.",
        "de": "Experimentell: bei diesem Modell noch nicht geprüft. Bitte prüfen, ob die AC-Leistung wirklich "
              "unter der Grenze bleibt."},
    "foxessmicro_limit_permanent": {"en": "Permanent power limit", "de": "Dauerhafte Leistungsgrenze"},
    "foxessmicro_limit_permanent_hint": {
        "en": "0 W = keep the inverter's own limit (originally %1). Set in steps of 1 % of the rated power.",
        "de": "0 W = Grenze des Wechselrichters behalten (ursprünglich %1). Gesetzt wird in Schritten von 1 % "
              "der Nennleistung."},
    # diagnose log
    "foxessmicro_diag_title": {"en": "Diagnose", "de": "Diagnose"},
    "foxessmicro_diag_on": {"en": "On", "de": "An"},
    "foxessmicro_diag_enable": {"en": "Diagnose log", "de": "Diagnose-Log"},
    "foxessmicro_diag_remaining": {"en": "%1 h %2 min left", "de": "noch %1 h %2 min"},
    "foxessmicro_diag_enable_hint": {
        "en": "Writes a detailed log for troubleshooting: power limits, Modbus bytes, every data frame. "
              "Switches itself off after 24 h. Stays on this device.",
        "de": "Schreibt ein ausführliches Log zur Fehlersuche: Leistungsgrenzen, Modbus-Bytes, jedes Datenpaket. "
              "Schaltet sich nach 24 h aus. Bleibt auf diesem Gerät."},
    "foxessmicro_diag_export": {"en": "Save to USB stick / SD card", "de": "Auf USB-Stick / SD-Karte speichern"},
    "foxessmicro_diag_save": {"en": "Save", "de": "Speichern"},
    "foxessmicro_diag_no_media": {"en": "No medium", "de": "Kein Speicher"},
    "foxessmicro_diag_export_hint": {
        "en": "Insert a USB stick or SD card into the GX device first. Saves the overview and the whole diagnose log.",
        "de": "Vorher einen USB-Stick oder eine SD-Karte in das GX-Gerät stecken. Speichert die Übersicht und das "
              "ganze Diagnose-Log."},
    "foxessmicro_diag_summary": {"en": "Overview", "de": "Übersicht"},
    "foxessmicro_diag_lines": {"en": "Latest entries (newest first)", "de": "Letzte Einträge (neueste oben)"},
    "foxessmicro_diag_no_lines": {"en": "Switch on the diagnose log to see entries here.",
                                  "de": "Diagnose-Log einschalten, dann erscheinen hier Einträge."},
    "foxessmicro_untested": {"en": "Set limits on untested models (experimental)",
                             "de": "Grenzen auch bei ungeprüften Modellen setzen (experimentell)"},
    "foxessmicro_untested_hint": {
        "en": "For Q1 and for M1 before firmware 1.80 it is not known yet whether the inverter applies the limit. "
              "Only for testing: each inverter's page shows the limit read back from it.",
        "de": "Bei Q1 und bei M1 vor Firmware 1.80 ist noch nicht bekannt, ob der Wechselrichter die Grenze "
              "umsetzt. Nur zum Testen: die Seite jedes Wechselrichters zeigt die zurückgelesene Grenze."},
}
LANGUAGES = ("en", "de")
PLUGIN_VERSION = "1.8"     # raise when the pages change

# variant -> gui-v2 versions; the pages have the same file names in both
PAGE = "FoxESS_PvStrings.qml"       # device sub-page
SETTINGS_PAGE = "FoxESS_Settings.qml"  # Settings -> Integrations -> UI plugins -> FoxESS
SUB_PAGES = ("FoxESS_Update.qml", "FoxESS_Curtail.qml", "FoxESS_Diag.qml")   # opened from the menu
PLUGINS = {
    "v1": {
        "page": PAGE,
        "minRequiredVersion": "v1.2.14",
        "maxRequiredVersion": "v1.3.999",
    },
    "v2": {
        "page": PAGE,
        "minRequiredVersion": "v1.4.3",
        "maxRequiredVersion": "",
        "requiredGuiPluginsVersion": "1.0",
    },
}


def json_path(variant: str) -> str:
    return os.path.join(OUT, variant, NAME + ".json")


def find_rcc() -> str:
    for cand in ("rcc", "/usr/lib/qt6/rcc", "/usr/lib/qt6/bin/rcc", "/usr/libexec/rcc", "/usr/lib/qt6/libexec/rcc"):
        path = shutil.which(cand) or (cand if os.path.isfile(cand) and os.access(cand, os.X_OK) else None)
        if path:
            return path
    sys.exit("rcc not found (Arch: qt6-base, Debian/Ubuntu: qt6-base-dev-tools)")


def source_files(name: str) -> list[str]:
    d = os.path.join(SRC, name)
    return sorted(f for f in os.listdir(d) if f.endswith((".qml", ".svg", ".png")))


def _elf_hash(data: bytes) -> int:
    """Hash of QTranslator's lookup table (qtranslator.cpp elfHash)."""
    h = 0
    for c in data:
        h = ((h << 4) + c) & 0xFFFFFFFF
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h or 1


def write_qm(texts: dict[str, str], language: str) -> bytes:
    """Id-based Qt .qm file (as lrelease -idbased writes it) for qsTrId(id).

    qsTrId() looks up an empty context and the id as source text, so each message
    only needs its translation and source text.
    """
    import struct

    msgs = bytearray()
    hashes = []
    for msg_id, text in sorted(texts.items()):
        src = msg_id.encode("utf-8")
        tr = text.encode("utf-16-be")
        hashes.append((_elf_hash(src), len(msgs)))
        msgs += b"\x03" + struct.pack(">I", len(tr)) + tr       # Tag_Translation
        msgs += b"\x06" + struct.pack(">I", len(src)) + src     # Tag_SourceText
        msgs += b"\x01"                                         # Tag_End
    hashes.sort()
    table = b"".join(struct.pack(">II", h, o) for h, o in hashes)
    lang = language.encode()
    out = bytes([0x3C, 0xB8, 0x64, 0x18, 0xCA, 0xEF, 0x9C, 0x95, 0xCD, 0x21, 0x1C, 0xBF, 0x60, 0xA1, 0xBD, 0xDD])
    out += b"\xa7" + struct.pack(">I", len(lang)) + lang      # Language
    out += b"\x42" + struct.pack(">I", len(table)) + table    # Hashes
    out += b"\x69" + struct.pack(">I", len(msgs)) + bytes(msgs)  # Messages
    return out


def source_hash(name: str) -> str:
    h = hashlib.sha256()
    for f in source_files(name):
        h.update(f.encode() + b"\0")
        with open(os.path.join(SRC, name, f), "rb") as fh:
            h.update(fh.read())
    h.update(json.dumps(TRANSLATIONS, sort_keys=True).encode())
    return h.hexdigest()


def build(variant: str, spec: dict, rcc: str, version: str) -> dict:
    src = os.path.join(SRC, variant)
    files = source_files(variant)
    with tempfile.TemporaryDirectory() as tmp:
        qm_files = []
        for lang in LANGUAGES:
            qm = f"{NAME}_{lang}.qm"   # gui-v2 loads :/<name>/<name>_<lang>.qm
            with open(os.path.join(tmp, qm), "wb") as fh:
                fh.write(write_qm({k: v[lang] for k, v in TRANSLATIONS.items() if lang in v}, lang))
            qm_files.append(qm)
        qrc = os.path.join(tmp, NAME + ".qrc")
        with open(qrc, "w", encoding="utf-8") as fh:
            fh.write(f'<RCC>\n<qresource prefix="/{NAME}">\n')
            for f in files:
                fh.write(f'<file alias="{f}">{os.path.join(src, f)}</file>\n')
            for qm in qm_files:
                fh.write(f'<file alias="{qm}">{os.path.join(tmp, qm)}</file>\n')
            fh.write("</qresource>\n</RCC>\n")
        out = os.path.join(tmp, NAME + ".rcc")
        # zlib and format 3: readable by the Qt of every Venus OS with plugin support
        subprocess.run([rcc, "-binary", "--compress-algo", "zlib", "--format-version", "3", "-o", out, qrc], check=True)
        with open(out, "rb") as fh:
            resource = base64.b64encode(fh.read()).decode()

    data = {
        "name": NAME,
        "version": version,
        "minRequiredVersion": spec["minRequiredVersion"],
        "maxRequiredVersion": spec["maxRequiredVersion"],
    }
    if spec.get("requiredGuiPluginsVersion"):
        data["requiredGuiPluginsVersion"] = spec["requiredGuiPluginsVersion"]
    data.update({
        "translations": [f"qrc:/{NAME}/{NAME}_{lang}.qm" for lang in LANGUAGES],
        "integrations": [
            {"type": 1, "url": f"qrc:/{NAME}/{SETTINGS_PAGE}"},
            {"type": 2, "productId": PRODUCT_ID, "url": f"qrc:/{NAME}/{spec['page']}", "title": TITLE},
        ],
        "resource": resource,
        # not read by gui-v2: lets --check / the tests see stale JSON files
        "sourceSha256": source_hash(variant),
    })
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only check that gui-v2/*/FoxESS.json match the sources")
    args = ap.parse_args()

    if args.check:
        stale = []
        for variant in PLUGINS:
            try:
                with open(json_path(variant), encoding="utf-8") as fh:
                    have = json.load(fh).get("sourceSha256")
            except (OSError, ValueError):
                have = None
            if have != source_hash(variant):
                stale.append(variant)
        if stale:
            print("stale, run tools/build-gui-plugins.py:", ", ".join(stale))
            return 1
        print("gui-v2 plugins up to date")
        return 0

    rcc = find_rcc()
    for variant, spec in PLUGINS.items():
        data = build(variant, spec, rcc, PLUGIN_VERSION)
        path = json_path(variant)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=4)
            fh.write("\n")
        print(f"{os.path.relpath(path, ROOT)}: {len(data['resource'])} bytes resource")
    return 0


if __name__ == "__main__":
    sys.exit(main())
