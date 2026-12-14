# Changelog

> **After every update / Nach jedem Update:** in the **Remote Console** reload the page in the
> browser (F5), otherwise new pages and settings are missing. / In der **Remote Console** die
> Seite im Browser neu laden (F5), sonst fehlen neue Seiten und Einstellungen.

Update: *Settings → Integrations → UI plugins → FoxESS → Software update* (from v0.8.0) or
`sh /data/dbus-foxess-micro/update.sh`.

## 0.9.0 – unreleased (develop)

- **Power limit per inverter:** permanent limit in watts on the device page *FoxESS*;
  0 W keeps the inverter's own limit, its original limit is read first and restored. /
  **Leistungsgrenze pro Wechselrichter:** dauerhafte Grenze in Watt auf der Geräteseite *FoxESS*;
  0 W lässt die eigene Grenze des Wechselrichters, die ursprüngliche wird vorher gelesen und
  wiederhergestellt.
- **Feed-in limit (§9 EEG):** a GX digital input (Generic I/O) wired to the grid operator's control
  box limits all FoxESS inverters to a set total power on top of their limits. /
  **Einspeisebegrenzung (§9 EEG):** ein GX-Digitaleingang (Generic I/O) an der Steuerbox des
  Netzbetreibers begrenzt alle FoxESS-Wechselrichter zusätzlich auf eine eingestellte Gesamtleistung.
- Limits are set on M1 from firmware 1.80 (verified); Q1 and older M1 only with the switch
  *Set limits on untested models (experimental)*. Every value is read back. /
  Grenzen werden bei M1 ab Firmware 1.80 gesetzt (geprüft); Q1 und ältere M1 nur mit dem Schalter
  *Grenzen auch bei ungeprüften Modellen setzen (experimentell)*. Jeder Wert wird zurückgelesen.
- **Diagnose log:** switch it on under *FoxESS → Diagnose*; overview and newest entries on the page,
  export to a USB stick / SD card, switches itself off after 24 h. /
  **Diagnose-Log:** unter *FoxESS → Diagnose* einschalten; Übersicht und neueste Einträge auf der
  Seite, Export auf USB-Stick / SD-Karte, schaltet sich nach 24 h aus.
- GUI: *Settings → Integrations → UI plugins → FoxESS* is a menu (Software update, Feed-in limit,
  Diagnose); the device page *PV strings* is now called **FoxESS**. All settings need the access
  level Installer. / GUI: *Einstellungen → Integrationen → UI-Plugins → FoxESS* ist ein Menü
  (Software-Update, Einspeisebegrenzung, Diagnose); die Geräteseite *PV-Strings* heißt jetzt
  **FoxESS**. Alle Einstellungen brauchen die Zugriffsstufe Installateur.

## 0.8.0 – 2026-12-03

- Software update from the GUI (Remote Console or GX display), channels Stable / Develop,
  *Back to stable*. / Software-Update aus der Oberfläche, Kanäle Stable / Develop, *Zurück zu Stable*.
- GUI plugin renamed to **FoxESS**; old plugins are removed automatically. / GUI-Plugin heißt
  **FoxESS**; alte Plugins werden automatisch entfernt.
- New dbus service `com.victronenergy.foxessmicro`, setting `/Settings/FoxEssMicro/UpdateChannel`.
- From 0.7.x update once more on the command line. / Von 0.7.x ein letztes Mal auf der
  Kommandozeile updaten.

## 0.7.1 – 2026-12-03

- GUI page in German. / GUI-Seite auf Deutsch.

## 0.7.0 – 2026-12-03

- PV strings on the GX display (gui-v2 plugin, Venus OS 3.70+) and in VRM (custom widget). /
  PV-Strings auf dem GX-Display und im VRM.
- ⚠️ Breaking: inputs moved from `/Pv/1..4` to `/Pv/0..3`. / Inkompatibel: Eingänge jetzt `/Pv/0..3`.

## 0.6.2 – 2026-12-03

- Tested on real hardware: Q1-2400-E on a Cerbo GX (Venus OS 3.85). / Auf echter Hardware getestet.
- Router guide: reset the inverter's old Wi-Fi settings first. / Router-Anleitung: alte
  WLAN-Einstellungen des Wechselrichters zuerst zurücksetzen.

## 0.6.1 – 2026-12-01

- Docs use `sh …`; router notes (RSA keys, address conflict); router tested on real hardware.

## 0.6.0 – 2026-11-29

- dbus name taken: no crash, retry every 30 s; stray instances are stopped; update.sh rolls back in
  place and lists new options; new `config-diff.sh`.

## 0.5.3 / 0.5.2 / 0.5.1 – 2026-11-29

- Log service is started too; update.sh health check fallback; BusyBox fixes (`head -n 1`, no `tr`).

## 0.5.0 – 2026-11-29

- English / German messages (`language=en|de`), documentation in both languages.

## 0.4.0 – 2026-11-29

- update.sh keeps the service state; `stop.sh` / `start.sh`; `--check`.

## 0.3.0 – 2026-11-29

- `update.sh` with backup, health check and automatic rollback; branches `stable` / `develop`.

## 0.2.0 – 2026-11-29

- Duplicate device instance check; gentle simulator; `version.txt`.
