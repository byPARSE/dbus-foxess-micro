"""Minimal message catalog (English / German).

Select the language with ``language=en|de`` in the [GLOBAL] section of
config.ini (default: en) or the FOXESS_LANG environment variable.
"""

from __future__ import annotations

import os

LANGUAGES = ("en", "de")
_lang = os.environ.get("FOXESS_LANG", "en") if os.environ.get("FOXESS_LANG") in LANGUAGES else "en"

MESSAGES: dict[str, tuple[str, str]] = {
    # --- update (GUI) -------------------------------------------------------
    "upd.available": ("Update available: v{version} ({channel}), installed: v{installed}",
                      "Update verfuegbar: v{version} ({channel}), installiert: v{installed}"),
    "upd.check_failed": ("Update check ({channel}) failed: {error}", "Update-Pruefung ({channel}) fehlgeschlagen: {error}"),
    "upd.start": ("Starting update from the GUI: {channel} v{version}", "Starte Update aus der Oberflaeche: {channel} v{version}"),
    "upd.running": ("Update running...", "Update laeuft..."),
    "upd.timeout": ("Update did not finish within 15 minutes", "Update nicht innerhalb von 15 Minuten fertig"),
    "upd.done": ("Update finished: {message}", "Update fertig: {message}"),
    "upd.failed": ("Update failed (exit {code}): {message}", "Update fehlgeschlagen (Exit {code}): {message}"),
    "upd.no_settings": ("Update channel setting not available, using stable",
                        "Einstellung Update-Kanal nicht verfuegbar, nehme stable"),
    "upd.service_failed": ("Update service not available: {error}", "Update-Dienst nicht verfuegbar: {error}"),
    # --- diagnose log -------------------------------------------------------
    "diag.on": ("Diagnose log ON (v{version}), switches off after {hours} h",
                "Diagnose-Log AN (v{version}), schaltet sich nach {hours} h aus"),
    "diag.off": ("Diagnose log off", "Diagnose-Log aus"),
    "diag.no_media": ("No USB stick / SD card found", "Kein USB-Stick / keine SD-Karte gefunden"),
    "diag.exported": ("Saved as {name} on {media}", "Gespeichert als {name} auf {media}"),
    "diag.export_failed": ("Saving failed: {error}", "Speichern fehlgeschlagen: {error}"),
    # --- feed-in curtailment (§9) -------------------------------------------
    "cur.service_failed": ("Feed-in curtailment not available: {error}",
                           "Einspeisebegrenzung nicht verfuegbar: {error}"),
    "main.part_failed": ("{part} not available: {error}", "{part} nicht verfuegbar: {error}"),
    "cur.read": ("{name} ({model}): power limit register 0xCA5A = {value}",
                 "{name} ({model}): Leistungsgrenze, Register 0xCA5A = {value}"),
    "cur.read_failed": ("{name}: reading the power limit failed: {error}",
                        "{name}: Leistungsgrenze lesen fehlgeschlagen: {error}"),
    "cur.write_failed": ("{name}: setting the power limit to {value} % failed: {error}",
                         "{name}: Leistungsgrenze {value} % setzen fehlgeschlagen: {error}"),
    "cur.set": ("{name}: power limit {value} % (about {watts} W) - {why}",
                "{name}: Leistungsgrenze {value} % (ca. {watts} W) - {why}"),
    "cur.why_curtail": ("feed-in limit {power} W active", "Einspeisebegrenzung {power} W aktiv"),
    "cur.why_limit": ("permanent limit {watts} W", "dauerhafte Grenze {watts} W"),
    "cur.why_original": ("original limit of the inverter", "urspruengliche Grenze des Wechselrichters"),
    "cur.not_taken": ("not taken, the inverter reads {value} %", "nicht uebernommen, Wechselrichter meldet {value} %"),
    "cur.state0": ("Feed-in curtailment switched off", "Einspeisebegrenzung ausgeschaltet"),
    "cur.state1": ("Feed-in curtailment: no signal on digital input {input}, inverters at their normal limit",
                   "Einspeisebegrenzung: kein Signal an Digitaleingang {input}, Wechselrichter mit normaler Grenze"),
    "cur.state2": ("Feed-in curtailment ACTIVE (digital input {input}): limiting the inverters to {power} W",
                   "Einspeisebegrenzung AKTIV (Digitaleingang {input}): regle die Wechselrichter auf {power} W"),
    "cur.state3": ("Feed-in curtailment: digital input {input} cannot be read (type must be Generic I/O)",
                   "Einspeisebegrenzung: Digitaleingang {input} nicht lesbar (Typ muss Generic I/O sein)"),
    "cur.store_failed": ("Could not save the power limits: {error}",
                         "Leistungsgrenzen konnten nicht gespeichert werden: {error}"),
    "cur.set_generic_io": ("Digital input {input} set to Generic I/O", "Digitaleingang {input} auf Generic I/O gestellt"),
    "cur.set_generic_io_failed": ("Could not set digital input {input} to Generic I/O: {error}",
                                  "Digitaleingang {input} konnte nicht auf Generic I/O gestellt werden: {error}"),
    # shown in the GUI (status line of the curtailment page)
    "cur.inv_limit": ("{name}: {value} % (~{watts} W)", "{name}: {value} % (~{watts} W)"),
    "cur.inv_offline": ("{name}: not connected", "{name}: nicht verbunden"),
    "cur.inv_reading": ("{name}: reading the limit", "{name}: lese Grenze"),
    "cur.inv_error": ("{name}: error ({error})", "{name}: Fehler ({error})"),
    "cur.inv_unsupported": ("{name}: {model} firmware {firmware} only read ({value} %); setting needs M1 from 1.80 "
                            "or the experimental switch",
                            "{name}: {model} Firmware {firmware} nur gelesen ({value} %); Setzen nur bei M1 ab 1.80 "
                            "oder mit dem Schalter experimentell"),
    "cfg.bool": ("[{section}] '{key}' must be 0 or 1, got '{raw}'", "[{section}] '{key}' muss 0 oder 1 sein, ist '{raw}'"),
    # --- config -------------------------------------------------------------
    "cfg.missing": ("[{section}] '{key}' is missing", "[{section}] '{key}' fehlt"),
    "cfg.not_number": ("[{section}] '{key}' must be a number, got '{raw}'",
                       "[{section}] '{key}' muss eine Zahl sein, ist '{raw}'"),
    "cfg.range": ("[{section}] '{key}' must be between {lo} and {hi}, got {value}",
                  "[{section}] '{key}' muss zwischen {lo} und {hi} liegen, ist {value}"),
    "cfg.not_found": ("Configuration file not found: {path}", "Konfigurationsdatei nicht gefunden: {path}"),
    "cfg.loglevel": ("[GLOBAL] invalid loglevel: {value}", "[GLOBAL] loglevel ungueltig: {value}"),
    "cfg.language": ("[GLOBAL] language must be en or de, got '{value}'",
                     "[GLOBAL] language muss en oder de sein, ist '{value}'"),
    "cfg.sn_missing": ("[{section}] 'sn' (serial number) is missing", "[{section}] 'sn' (Seriennummer) fehlt"),
    "cfg.phase": ("[{section}] phase must be {allowed}, got '{value}'",
                  "[{section}] phase muss {allowed} sein, ist '{value}'"),
    "cfg.acposition": ("[{section}] acposition must be {allowed}, got '{value}'",
                       "[{section}] acposition muss {allowed} sein, ist '{value}'"),
    "cfg.no_inverters": ("No [INVERTERx] sections in the configuration",
                         "Keine [INVERTERx]-Abschnitte in der Konfiguration"),
    "cfg.duplicate": ("{label} {value} used twice, in [{first}] and [{second}]",
                      "{label} {value} doppelt in [{first}] und [{second}]"),
    "cfg.label_sn": ("Serial number", "Seriennummer"),
    "cfg.error": ("Configuration: {error}", "Konfiguration: {error}"),
    # --- server -------------------------------------------------------------
    "srv.cert": ("Creating self-signed certificate {path}", "Erzeuge selbstsigniertes Zertifikat {path}"),
    "srv.thread_died": ("Server thread terminated", "Server-Thread beendet"),
    "srv.listening": ("Listening on {host}:{port} (TLS)", "Lausche auf {host}:{port} (TLS)"),
    "srv.too_many": ("Too many connections, rejecting {peer}", "Zu viele Verbindungen, lehne {peer} ab"),
    "srv.connect": ("Connection from {peer}", "Verbindung von {peer}"),
    "srv.idle": ("{serial} ({peer}): no data for {seconds} s, disconnecting",
                 "{serial} ({peer}): seit {seconds} s keine Daten, trenne"),
    "srv.closed": ("{peer}: connection closed: {error}", "{peer}: Verbindung beendet: {error}"),
    "srv.unexpected": ("{peer}: unexpected error", "{peer}: unerwarteter Fehler"),
    "srv.disconnected": ("{serial} disconnected ({peer})", "{serial} getrennt ({peer})"),
    "srv.bad_crc": ("{peer}: frame with bad checksum dropped", "{peer}: Frame mit falscher Pruefsumme verworfen"),
    "srv.registered": ("{serial} registered ({peer})", "{serial} angemeldet ({peer})"),
    "srv.bad_telemetry": ("{serial}: unreadable telemetry: {error}", "{serial}: Telemetrie nicht lesbar: {error}"),
    # --- main ---------------------------------------------------------------
    "main.start": ("===== Start dbus-foxess-micro v{version} =====", "===== Start dbus-foxess-micro v{version} ====="),
    # Identical in both languages: update.sh (also older versions, which look
    # for "Lausche auf") uses this line as the "service is up" marker.
    "main.ready": ("===== Ready - listening / Lausche auf {host}:{port} =====",
                   "===== Ready - listening / Lausche auf {host}:{port} ====="),
    "main.configured": ("{count} inverter(s) configured", "{count} Wechselrichter konfiguriert"),
    "main.instance_taken": (
        "[{section}] deviceinstance {instance} is already used by {owner} - inverter will NOT be registered. "
        "Please choose a free deviceinstance in config.ini.",
        "[{section}] deviceinstance {instance} ist bereits vergeben an {owner} - Wechselrichter wird NICHT "
        "angemeldet. Bitte in config.ini eine freie deviceinstance waehlen."),
    "main.name_taken": (
        "[{section}] dbus name {name} is already taken by {owner} - is a second instance running? "
        "Retrying every {seconds} s.",
        "[{section}] dbus-Name {name} ist bereits belegt von {owner} - laeuft eine zweite Instanz? "
        "Neuer Versuch alle {seconds} s."),
    "main.name_free": ("[{section}] dbus name is free again - inverter registered",
                       "[{section}] dbus-Name wieder frei - Wechselrichter angemeldet"),
    "main.unknown": (
        "Unknown inverter connected: sn={serial} - add it to config.ini:\n"
        "  [INVERTERx]\n  name=...\n  sn={serial}\n  deviceinstance=...\n  phase=L1\n  acposition=acinput",
        "Unbekannter Wechselrichter verbunden: sn={serial} - zum Einbinden in config.ini eintragen:\n"
        "  [INVERTERx]\n  name=...\n  sn={serial}\n  deviceinstance=...\n  phase=L1\n  acposition=acinput"),
    "main.data": ("{name} is sending data", "{name} liefert Daten"),
    "main.stale": ("{name}: no data for {seconds} s -> offline", "{name}: seit {seconds} s keine Daten -> offline"),
    "main.check_failed": ("Self-test failed: {error}", "Selbsttest fehlgeschlagen: {error}"),
    "main.check_ok": ("OK dbus-foxess-micro v{version}: {count} inverter(s), configuration {path}",
                      "OK dbus-foxess-micro v{version}: {count} Wechselrichter, Konfiguration {path}"),
    "main.none_registered": ("No inverter registered (all deviceinstances taken) - check config.ini",
                             "Kein Wechselrichter angemeldet (alle deviceinstances belegt) - pruefe config.ini"),
    "main.tls_failed": ("TLS server could not start: {error}", "TLS-Server konnte nicht starten: {error}"),
    "main.tls_died": ("TLS server thread crashed - exiting, daemontools will restart",
                      "TLS-Server-Thread ist abgestuerzt - beende, daemontools startet neu"),
    "main.instance_conflict_later": (
        "[{section}] deviceinstance {instance} is now ALSO used by {owner} - please change one of them!",
        "[{section}] deviceinstance {instance} wird inzwischen AUCH von {owner} benutzt - bitte eine der "
        "beiden Instanzen aendern!"),
    "main.recheck_failed": ("Instance re-check failed", "Instanz-Nachpruefung fehlgeschlagen"),
    "main.stopped": ("stopped", "beendet"),
    "main.help_dry_run": ("no dbus, only write values to the log", "ohne dbus, Werte nur ins Log schreiben"),
    "main.help_check": ("only check (configuration, modules, certificate) and exit - starts nothing",
                        "nur pruefen (Konfiguration, Module, Zertifikat) und beenden - startet nichts"),
    # --- victron ------------------------------------------------------------
    "vic.ready": ("dbus service {name} (instance {instance}, {phase}, {position}) ready",
                  "dbus-Dienst {name} (Instanz {instance}, {phase}, {position}) bereit"),
}


def set_language(lang: str) -> None:
    global _lang
    if lang in LANGUAGES:
        _lang = lang


def get_language() -> str:
    return _lang


def t(msg_id: str, /, **kwargs) -> str:
    en, de = MESSAGES[msg_id]
    text = de if _lang == "de" else en
    return text.format(**kwargs) if kwargs else text
