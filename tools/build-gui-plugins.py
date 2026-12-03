#!/usr/bin/env python3
"""Builds the gui-v2 UI plugins in gui-v2/ from the QML sources in gui-v2/src/.

A gui-v2 plugin is a JSON file with the QML pages packed as a base64 Qt resource
(rcc). GX devices have no Qt tools, so the built JSON files are part of the
repository and install.sh only copies them.

Two plugins, because gui-v2 changed its plugin API:

- FoxEssMicroV1: gui-v2 v1.2.14 .. v1.3.x (Venus OS 3.70 .. 3.8x), internal types
- FoxEssMicro:   gui-v2 v1.4.3+ (Venus OS 3.90+), stable API Victron.GuiPlugins

Both add the page "PV strings" to the device page of every device with product
id 0xFFFF (Settings -> Devices -> <inverter>). The page only shows data for
dbus-foxess-micro inverters.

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

PRODUCT_ID = "0xFFFF"          # foxess/victron.py PRODUCT_ID
TITLE = "foxessmicro_pv_strings"   # translation id: list entry on the device page

# id -> {language: text}. "en" is required: gui-v2 shows the bare id without it.
TRANSLATIONS = {
    "foxessmicro_pv_strings": {"en": "PV strings", "de": "PV-Strings"},
    "foxessmicro_no_data": {"en": "No FoxESS string data for this device.",
                            "de": "Keine FoxESS-String-Daten für dieses Gerät."},
    "foxessmicro_waiting": {"en": "Waiting for data...", "de": "Warte auf Daten..."},
    "foxessmicro_no_device": {"en": "(no device)", "de": "(kein Gerät)"},
}
LANGUAGES = ("en", "de")
PLUGIN_VERSION = "1.0"     # raise when the pages change

PLUGINS = {
    "FoxEssMicroV1": {
        "page": "FoxEssMicroV1_PvStrings.qml",
        "minRequiredVersion": "v1.2.14",
        "maxRequiredVersion": "v1.3.999",
    },
    "FoxEssMicro": {
        "page": "FoxEssMicro_PvStrings.qml",
        "minRequiredVersion": "v1.4.3",
        "maxRequiredVersion": "",
        "requiredGuiPluginsVersion": "1.0",
    },
}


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


def build(name: str, spec: dict, rcc: str, version: str) -> dict:
    src = os.path.join(SRC, name)
    files = source_files(name)
    with tempfile.TemporaryDirectory() as tmp:
        qm_files = []
        for lang in LANGUAGES:
            qm = f"{name}_{lang}.qm"
            with open(os.path.join(tmp, qm), "wb") as fh:
                fh.write(write_qm({k: v[lang] for k, v in TRANSLATIONS.items() if lang in v}, lang))
            qm_files.append(qm)
        qrc = os.path.join(tmp, name + ".qrc")
        with open(qrc, "w", encoding="utf-8") as fh:
            fh.write(f'<RCC>\n<qresource prefix="/{name}">\n')
            for f in files:
                fh.write(f'<file alias="{f}">{os.path.join(src, f)}</file>\n')
            for qm in qm_files:
                fh.write(f'<file alias="{qm}">{os.path.join(tmp, qm)}</file>\n')
            fh.write("</qresource>\n</RCC>\n")
        out = os.path.join(tmp, name + ".rcc")
        # zlib and format 3: readable by the Qt of every Venus OS with plugin support
        subprocess.run([rcc, "-binary", "--compress-algo", "zlib", "--format-version", "3", "-o", out, qrc], check=True)
        with open(out, "rb") as fh:
            resource = base64.b64encode(fh.read()).decode()

    data = {
        "name": name,
        "version": version,
        "minRequiredVersion": spec["minRequiredVersion"],
        "maxRequiredVersion": spec["maxRequiredVersion"],
    }
    if spec.get("requiredGuiPluginsVersion"):
        data["requiredGuiPluginsVersion"] = spec["requiredGuiPluginsVersion"]
    data.update({
        "translations": [f"qrc:/{name}/{name}_{lang}.qm" for lang in LANGUAGES],
        "integrations": [{
            "type": 2,
            "productId": PRODUCT_ID,
            "url": f"qrc:/{name}/{spec['page']}",
            "title": TITLE,
        }],
        "resource": resource,
        # not read by gui-v2: lets --check / the tests see stale JSON files
        "sourceSha256": source_hash(name),
    })
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only check that gui-v2/*.json match the sources")
    args = ap.parse_args()

    if args.check:
        stale = []
        for name in PLUGINS:
            path = os.path.join(OUT, name + ".json")
            try:
                with open(path, encoding="utf-8") as fh:
                    have = json.load(fh).get("sourceSha256")
            except (OSError, ValueError):
                have = None
            if have != source_hash(name):
                stale.append(name)
        if stale:
            print("stale, run tools/build-gui-plugins.py:", ", ".join(stale))
            return 1
        print("gui-v2 plugins up to date")
        return 0

    rcc = find_rcc()
    for name, spec in PLUGINS.items():
        data = build(name, spec, rcc, PLUGIN_VERSION)
        path = os.path.join(OUT, name + ".json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=4)
            fh.write("\n")
        print(f"{path}: {len(data['resource'])} bytes resource")
    return 0


if __name__ == "__main__":
    sys.exit(main())
