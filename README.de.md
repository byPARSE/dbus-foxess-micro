# dbus-foxess-micro

🇬🇧 [English](README.md) · 🇩🇪 **Deutsch**

**FoxESS M1/Q1 Mikrowechselrichter als PV-Wechselrichter im Victron-System, ganz ohne Cloud.**

> ✅ **Läuft mit echter Hardware:** ein FoxESS **Q1-2400-E** an einem Cerbo GX (Venus OS 3.85),
> Router GL.iNet Mango mit WLAN-Uplink, seit Dezember 2026. Die Werte kommen korrekt im
> Victron-System und im VRM an.
>
> ⚠️ **Weiterhin Beta.** Das Protokoll stammt aus Reverse Engineering (siehe [Credits](#credits)).
> Rückmeldungen mit anderen Modellen (vor allem der M1-Serie) sind willkommen.

---

## Funktionsweise

Fox-Mikrowechselrichter lassen sich nicht abfragen. Sie bauen selbst eine TLS-Verbindung
zur Fox-Cloud auf (TCP-Port **14431**) und schicken **etwa alle 90 Sekunden** ihre Messwerte.
Dieses Projekt gibt sich auf dem Cerbo als diese Cloud aus:

```
 Fox-WR ))) WLAN "fox-pv" ))) Mini-Router (OpenWrt) ── Hausnetz ── Cerbo GX
                               └ leitet TCP 14431 auf den Cerbo um,     └ dbus-foxess-micro
                                 sperrt alles andere                      → com.victronenergy.pvinverter.*
```

1. **Router** (Ordner [`router/`](router/), Anleitung: [`router/ANLEITUNG.md`](router/ANLEITUNG.md)): Ein günstiger OpenWrt-Router, z. B. GL.iNet Mango
   (ca. 25 €), spannt ein eigenes WLAN für die Wechselrichter auf. Er leitet deren
   Cloud-Verbindung auf den Cerbo um und sperrt jeden anderen Internetverkehr. Er funktioniert
   auch mit einer einfachen FritzBox, per Kabel oder per WLAN-Uplink.
2. **Cerbo-Dienst** (dieses Repository): nimmt die Verbindungen an, beantwortet den Handshake,
   dekodiert die Messwerte und legt **pro Wechselrichter ein eigenes dbus-Gerät** an. Die
   Zuordnung läuft über die Seriennummer, die jeder Wechselrichter beim Verbindungsaufbau sendet.

## Unterstützte Geräte

| Modell | Eingänge | Status |
|---|---|---|
| M1-600/800/1000/1200-E | 2 | M1-800-E im Referenzprojekt getestet |
| Q1-1600/2000/2400/2500-E | 4 | **Q1-2400-E mit diesem Projekt getestet** (Cerbo GX); Q1-2000-E im Referenzprojekt getestet |

Victron: Cerbo GX / Ekrano GX mit Venus OS 3.x.

## Welche Werte im Victron-System ankommen

| dbus-Pfad | Inhalt |
|---|---|
| `/Ac/Power`, `/Ac/Lx/Power` | AC-Leistung (W) |
| `/Ac/Lx/Voltage`, `/Ac/Lx/Current` | Netzspannung, Strom |
| `/Ac/Frequency` | Netzfrequenz |
| `/Ac/Energy/Forward` | Gesamtertrag (kWh) |
| `/Ac/MaxPower` | aus dem Modellnamen (Q1-2400-E → 2400 W) oder `maxpower` |
| `/StatusCode` | 7 = läuft, 8 = Standby |
| `/Connected` | 0, wenn länger als `stale_timeout` keine Daten kamen |
| `/Pv/0..3/V`, `/I`, `/P`, `/Pv/Power` | **pro Eingang** Spannung, Strom und Leistung. PV1 ist `/Pv/0`, wie Victron Tracker zählt. Spannung und Leistung gehen auch ins VRM (siehe unten) |
| `/Temperature` | Gerätetemperatur *(nicht Victron-Standard)* |

### PV-Strings auf dem GX-Display

Die Victron-Oberfläche zeigt bei PV-Wechselrichtern keine Strings an. Ein kleines
**GUI-Plugin** ergänzt dafür eine Seite: *Einstellungen → Geräte → <Wechselrichter> →
**FoxESS*** (ganz unten auf der Geräteseite). Dort stehen Spannung, Strom und Leistung jedes
Eingangs, die PV-Gesamtleistung und die Temperatur. Die Seite folgt der Sprache der Oberfläche:
Deutsch und Englisch, andere Sprachen zeigen Englisch.

- Braucht **Venus OS 3.70 oder neuer** (gui-v2). `install.sh` und `update.sh` richten es ein,
  und es wird bei jedem Start neu ausgewählt: Venus OS 3.70–3.8x und 3.90+ brauchen verschiedene
  Plugins, so passt es auch nach einem Firmware-Update.
- Funktioniert auf dem GX-Display und in der **Remote Console im Browser** (getestet auf einem
  Ekrano GX mit Venus OS 3.86 über die Remote Console im LAN).
- Die Seite hängt an jedem Gerät mit der Produkt-ID `0xFFFF`, die auch andere Fremd-Treiber
  verwenden. Dort zeigt sie nur an, dass keine FoxESS-Daten vorliegen.

```sh
sh /data/dbus-foxess-micro/gui-plugin.sh status   # was ist installiert
sh /data/dbus-foxess-micro/gui-plugin.sh off      # entfernen, bleibt aus
sh /data/dbus-foxess-micro/gui-plugin.sh on       # wieder einschalten
```

Erscheint der Eintrag nicht sofort: `svc -t /service/start-gui` startet die Oberfläche neu.

### PV-Strings im VRM

Der VRM-Logger des GX-Geräts schickt **Spannung und Leistung jedes Eingangs** (`/Pv/0..3/V`,
`/P`) eines PV-Wechselrichters ins VRM, den Strom aber nicht. Ein fertiges Widget dafür hat VRM
nicht, man kann sich aber eins im Portal anlegen: **Erweitert (Advanced) → benutzerdefiniertes
Widget**, dann den FoxESS-PV-Wechselrichter und seine Tracker-Werte wählen (bis zu 6 pro
Widget, z. B. ein Widget für die Leistung aller Eingänge und eins für die Spannungen).
Getestet mit einem Ekrano GX (Venus OS 3.86).

### Leistungsgrenze pro Wechselrichter *(develop, experimentell)*

Jeder Wechselrichter kann eine **dauerhafte Leistungsgrenze in Watt** bekommen: *Einstellungen →
Geräte → <Wechselrichter> → FoxESS → Dauerhafte Leistungsgrenze*. 0 W lässt
die im Wechselrichter eingestellte Grenze, wie sie ist. Der Wert wird im Wechselrichter
gespeichert (% seiner Nennleistung, Schritte von 1 %) und bei jeder neuen Verbindung wieder
gesetzt. Die Seite zeigt auch die aus dem Wechselrichter zurückgelesene Grenze und seine
**ursprüngliche** Grenze; mit 0 W bekommt er diese zurück. Die Einspeisebegrenzung unten regelt
zusätzlich darunter.

### Einspeisebegrenzung (§9 EEG) *(develop, experimentell)*

Die Steuerbox des Netzbetreibers (Rundsteuerempfänger / FNN-Steuerbox) fordert eine
Einspeisebegrenzung an, indem sie einen Kontakt schließt. Victrons eigene §9-Funktion (Kontakt
auf **AUX1** des ersten MultiPlus-II) unterbindet nur die Einspeisung von **DC-gekoppelter** PV.
AC-gekoppelte Wechselrichter wie die FoxESS speisen weiter. Mit dieser Funktion regelt der Dienst
auch sie ab:

1. Den Kontakt der Steuerbox auf AUX1 des MultiPlus **und** auf einen Digitaleingang des GX legen
   (Cerbo GX: 4, Ekrano GX / Cerbo-S: 2). Am besten über ein **Koppelrelais mit zwei
   potentialfreien Kontakten**, je einer pro Eingang, statt beide Eingänge parallel zu schalten.
2. *Einstellungen → Integrationen → UI-Plugins → FoxESS → Einspeisebegrenzung (§9 EEG)*:
   einschalten, den Digitaleingang wählen, ob ein **geschlossener** oder **offener** Kontakt
   „abregeln“ bedeutet, und die **Gesamtleistung** aller FoxESS-Wechselrichter während der
   Abregelung (0 W = keine Einspeisung).
3. Der Eingang muss den Typ **Generic I/O** haben (Einstellungen → Integrationen → Digitale
   Eingänge). Die Seite zeigt den Typ und hat einen Knopf zum Umstellen.

Die Seite zeigt den Zustand (aus / bereit / **aktiv**), den Kontakt und die Grenze jedes
Wechselrichters. Die Gesamtleistung wird im Verhältnis der normalen Grenzen der Wechselrichter
aufgeteilt (dauerhafte Grenze, sonst die ursprüngliche) und liegt nie darüber.

**Welche Wechselrichter begrenzt werden:**

| Wechselrichter | Leistungsgrenze |
|---|---|
| M1 mit Firmware **1.80** oder neuer | wird gesetzt (geprüft von [foxess_local](https://github.com/040medien/foxess_local)) |
| M1 älter als 1.80, **Q1** | wird nur gelesen und angezeigt, außer *Grenzen auch bei ungeprüften Modellen setzen (experimentell)* ist eingeschaltet (*Einstellungen → Integrationen → UI-Plugins → FoxESS*). Dann wird nur gesetzt, wenn das Register einen plausiblen Wert von 0–100 % liefert, und jeder Wert wird zurückgelesen. Bitte prüfen, ob die AC-Leistung wirklich folgt. |

Einstellungen (localsettings): `/Settings/FoxEssMicro/Curtail/{Enabled,Input,ActiveWhen,Power}`,
`/Settings/FoxEssMicro/PowerLimitUntested`, `/Settings/FoxEssMicro/Inverter/<Seriennummer>/PowerLimit`.
Zustand: `com.victronenergy.foxessmicro` `/Curtail/...`, pro Wechselrichter `/PowerLimit/Percent`,
`/PowerLimit/Original` und `/PowerLimit/Supported` (0 nur gelesen, 1 geprüft, 2 experimentell).
Jede Änderung steht im Log.

## Installation

### 1. Router einrichten

Siehe [`router/ANLEITUNG.md`](router/ANLEITUNG.md). Der Cerbo braucht eine **feste IP** im
Hausnetz.

### 2. Dienst auf dem Cerbo installieren

SSH-Zugang aktivieren (Victron-Doku „Root Access“): *Einstellungen → Allgemein →
Zugriffsebene „Superuser“*, Root-Passwort setzen, SSH im LAN einschalten. Dann:

```sh
ssh root@<cerbo-ip>

cd /tmp
wget -O fox.tgz https://github.com/byPARSE/dbus-foxess-micro/archive/refs/heads/stable.tar.gz
tar xzf fox.tgz
mkdir -p /data/dbus-foxess-micro
cp -r /tmp/dbus-foxess-micro-stable/. /data/dbus-foxess-micro/
sh /data/dbus-foxess-micro/install.sh
# temporaere Dateien aufraeumen
rm -rf /tmp/fox.tgz /tmp/dbus-foxess-micro-stable
```

`/tmp` liegt bei Venus OS im Arbeitsspeicher und wird bei jedem Neustart ohnehin geleert.
`update.sh` räumt hinter sich selbst auf.

**Version prüfen:**

```sh
cat /data/dbus-foxess-micro/version.txt                                                 # installiert
wget -qO- https://raw.githubusercontent.com/byPARSE/dbus-foxess-micro/stable/version.txt   # neueste
```

`install.sh` zeigt beide Versionen am Ende an. Jeder Start des Dienstes schreibt eine Zeile
`===== Start dbus-foxess-micro vX.Y.Z =====` ins Log. So sieht man, welcher Log-Abschnitt von
welcher Version stammt.

Der Dienst liegt unter `/data` und übersteht dadurch Firmware-Updates, gestartet wird er über
`/data/rc.local`.

### Updates

Was sich in jeder Version geändert hat: [CHANGELOG.md](CHANGELOG.md).

**Aus der Oberfläche (Remote Console oder GX-Display):** *Einstellungen → Integrationen →
UI-Plugins → **FoxESS***, oder *Einstellungen → Geräte → <Wechselrichter> → FoxESS → Software-Update*. Die Seite zeigt installierte und
verfügbare Version und hat einen Knopf zum Installieren. Dort lässt sich auch der Update-Kanal
wählen:

| Kanal | Installiert |
|---|---|
| **Stable** (Standard) | das neueste Release, nur wenn es neuer ist als das installierte |
| **Develop** | den Entwicklungsstand, sobald er neue Commits hat (zum Testen; zurück: Stable wählen → **Zurück zu Stable**, ab v0.8.0) |

> **Remote Console:** nach jedem Update **die Seite im Browser neu laden** (F5). Bis dahin zeigt der
> Browser die alten Seiten, neue Seiten und Einstellungen fehlen.

Kanal wählen und Installieren brauchen die Zugriffsstufe **Installer** (Benutzer- und
Installateur-Passwort des GX-Geräts), Prüfen geht für alle. Der Dienst schaut einmal täglich auf
GitHub nach (`update_check=0` in `config.ini` schaltet das ab). Installiert wird mit demselben
`update.sh` wie unten, mit Sicherung, Prüfung und automatischem Zurückrollen; die Seite zeigt das
Ergebnis. Der Dienst muss dafür laufen.

**Von der Kommandozeile:**

```sh
sh /data/dbus-foxess-micro/update.sh             # neueste stabile Version (Standard)
sh /data/dbus-foxess-micro/update.sh --develop   # Entwicklungsstand, nur zum Testen
sh /data/dbus-foxess-micro/update.sh v0.2.0      # bestimmte Version, z. B. Downgrade
sh /data/dbus-foxess-micro/update.sh -f          # gleiche Version erneut einspielen
sh /data/dbus-foxess-micro/update.sh --start     # danach starten, auch wenn er aus war
```

So läuft ein Update ab:

1. Installierte und verfügbare Version vergleichen. Ist schon alles aktuell, passiert nichts.
2. Das aktuelle Verzeichnis nach `/data/dbus-foxess-micro.bak` sichern.
3. Die neue Version einspielen. `config.ini` und `cert/` bleiben unangetastet.
4. **Lief der Dienst**, wird er neu gestartet. Das Skript wartet bis zu 120 s, bis die neue
   Version sauber läuft. **War er gestoppt**, bleibt er aus. Die neue Version wird dann nur per
   Selbsttest geprüft (Konfiguration, Module, Zertifikat), ohne sie zu starten.
   Schlägt das fehl, wird **automatisch die alte Version zurückgespielt**. Das geschieht im
   bestehenden Verzeichnis, eine Shell in `/data/dbus-foxess-micro` funktioniert also weiter.
5. **Neue Optionen** der neuen Version werden aufgelistet. Deine `config.ini` wird nie verändert:
   Optionen, die dort fehlen, haben einfach ihren Standardwert.

### Dienst starten und stoppen

```sh
sh /data/dbus-foxess-micro/stop.sh      # stoppen; bleibt aus, auch nach Neustart und Updates
sh /data/dbus-foxess-micro/start.sh     # wieder starten
sh /data/dbus-foxess-micro/restart.sh   # neu starten, z. B. nach Änderung der config.ini
python3 /data/dbus-foxess-micro/dbus-foxess-micro.py --check   # Konfiguration prüfen
```

`svc -d /service/dbus-foxess-micro` stoppt den Dienst nur bis zum nächsten Neustart des
Cerbo. Auch so bleibt er bei einem Update aus.

### Branches

| Branch | Inhalt |
|---|---|
| `stable` | freigegebene Versionen (Standard für Installation und `update.sh`) |
| `develop` | aktuelle Entwicklung, kann ungetestet sein |

Freigegebene Versionen gibt es zusätzlich als [Releases](https://github.com/byPARSE/dbus-foxess-micro/releases).

### 3. Konfigurieren

```sh
nano /data/dbus-foxess-micro/config.ini
sh /data/dbus-foxess-micro/restart.sh
```

```ini
[GLOBAL]
language=de
listen_port=14431
stale_timeout=300
loglevel=INFO
update_check=1
; für Fortgeschrittene, meist unverändert:
;listen_host=0.0.0.0
;certfile=cert/foxess-cert.pem
;keyfile=cert/foxess-key.pem

[INVERTER0]
name=Garagendach
sn=66QXXXXXXXXXXX
deviceinstance=38
phase=L1
acposition=acoutput
;maxpower=2400

[INVERTER1]
name=Carport
sn=66QYYYYYYYYYYY
deviceinstance=39
phase=3P
acposition=acinput
```

Zeilen mit `;` am Anfang sind Kommentare. Jede `[GLOBAL]`-Option ist optional; fehlt sie, gilt
der Standardwert.

**`[GLOBAL]`: Einstellungen für den ganzen Dienst**

| Schlüssel | Standard | Werte |
|---|---|---|
| `language` | `en` | `en` oder `de`: Sprache aller Log- und Skriptmeldungen (`install.sh`, `update.sh`, …). Die GX-Seiten richten sich dagegen nach der Sprache der Oberfläche. |
| `listen_port` | `14431` | TCP-Port, auf dem die Wechselrichter ankommen (1–65535). Muss zum Port passen, auf den der Router umleitet (Schritt 1). |
| `stale_timeout` | `300` | Sekunden ohne Daten, bis ein Wechselrichter als offline gilt: 0 W, `/Connected` = 0 (60–86400). Die Fox-Geräte senden etwa alle 90 s, der Wert sollte also deutlich darüber liegen. |
| `loglevel` | `INFO` | `DEBUG`, `INFO`, `WARNING` oder `ERROR`. `DEBUG` protokolliert zusätzlich jede Verbindung und jedes verworfene Paket, für die Fehlersuche. |
| `update_check` | `1` | `1` = einmal täglich auf GitHub nach einer neuen Version schauen und sie in der Oberfläche anzeigen; `0` = nur bei **Nach Updates suchen**. Ebenfalls erlaubt: `yes`/`no`, `true`/`false`, `on`/`off`. |
| `listen_host` | `0.0.0.0` | Adresse, auf der der Dienst lauscht. `0.0.0.0` = alle Netzwerkschnittstellen. |
| `certfile` | `cert/foxess-cert.pem` | TLS-Zertifikat für die Verbindung zum Wechselrichter. Relative Pfade beginnen bei `/data/dbus-foxess-micro`. Wird automatisch erzeugt, wenn es fehlt. |
| `keyfile` | `cert/foxess-key.pem` | Privater Schlüssel zu `certfile`. Wird zusammen damit erzeugt. |

Der Update-Kanal (Stable/Develop) steht nicht in der `config.ini`: Er wird auf der Seite in der
Oberfläche gewählt (siehe [Updates](#updates)) und in den GX-Einstellungen gespeichert.

**`[INVERTER0]`, `[INVERTER1]`, …: ein Abschnitt pro Wechselrichter**

| Schlüssel | Standard | Werte |
|---|---|---|
| `name` | Abschnittsname | Anzeigename im Victron-System und im VRM |
| `sn` | *Pflicht* | Seriennummer des Wechselrichters (Typenschild, oder aus dem Log, siehe unten) |
| `deviceinstance` | *Pflicht* | eindeutige Victron-Geräteinstanz, 0–999 (z. B. 30–99) |
| `phase` | `L1` | `L1`, `L2`, `L3` oder `3P` (Leistung gleichmäßig auf drei Phasen verteilt) |
| `acposition` | `acinput` | `acinput` (AC-Eingang, Netzseite) oder `acoutput` (AC-Ausgang des Multi/Quattro); `acinput2` ist ebenfalls möglich |
| `maxpower` | aus dem Modellnamen | in W (1–100000), z. B. Q1-2400-E → 2400. Nur nötig, wenn der Modellname nicht erkannt wird. |

**Doppelte Geräteinstanzen werden verhindert.** Beim Start wartet der Dienst 20 Sekunden,
damit andere Treiber fertig hochfahren können. Dann prüft er alle Victron-Geräte auf dem
dbus. Ist eine `deviceinstance` aus der `config.ini` schon vergeben, wird **dieser eine**
Wechselrichter nicht angemeldet, die übrigen laufen normal weiter. Im Log steht dann, welches
Gerät die Nummer schon belegt:

```
ERROR foxess: [INVERTER0] deviceinstance 38 ist bereits vergeben an com.victronenergy.pvinverter.fronius_... -
Wechselrichter wird NICHT angemeldet. Bitte in config.ini eine freie deviceinstance waehlen.
```

Alle 5 Minuten prüft der Dienst erneut. Taucht später ein anderes Gerät mit derselben Nummer
auf, erscheint eine Warnung im Log.

**Seriennummer unbekannt?** Einfach verbinden lassen. Unbekannte Wechselrichter erscheinen im
Log mit fertigem Konfigurationsschnipsel:

```sh
tail -F /var/log/dbus-foxess-micro/current | tai64nlocal
# WARNING foxess: Unbekannter Wechselrichter verbunden: sn=66Q...
```

**Fehlende Optionen:** Jede Option hat einen Standardwert, eine ältere `config.ini` funktioniert
also nach Updates weiter. `config.sample.ini` wird bei jedem Update ersetzt und beschreibt alle
Optionen. Welche davon deine `config.ini` nicht setzt, zeigt:

```sh
sh /data/dbus-foxess-micro/config-diff.sh
```

### Deinstallieren

```sh
sh /data/dbus-foxess-micro/uninstall.sh
```

`install.sh` und `uninstall.sh` beenden auch verwaiste Instanzen des Dienstes, die außerhalb der
Dienstverwaltung laufen (sie würden den dbus-Namen blockieren). Ist der Name trotzdem belegt,
meldet der Dienst im Log, welcher Prozess ihn hält, und versucht es alle 30 s erneut.

### Diagnose-Log *(develop)*

*Einstellungen → Integrationen → UI-Plugins → FoxESS → Diagnose*: eingeschaltet schreibt der
Dienst ein ausführliches Log (Leistungsgrenzen, Modbus-Bytes, jedes Datenpaket) nach
`/data/dbus-foxess-micro.diag/` (höchstens 256 KB) und zeigt auf der Seite eine Übersicht je
Wechselrichter und die neuesten Einträge, auch in der VRM-Remote-Console. **Auf USB-Stick /
SD-Karte speichern** kopiert alles auf ein eingestecktes Medium. Nach 24 h schaltet es sich
selbst aus. Nichts verlässt das Gerät. Einschalten und Speichern brauchen wie alle Einstellungen
dieses Plugins die Zugriffsstufe Installateur; Ansehen nicht.

## Grenzen

- **Aktualisierung etwa alle 90 s.** So oft senden die Wechselrichter. Für schnelle Regelungen,
  etwa Nulleinspeisung, eignet sich das nicht.
- **Leistungsgrenze** geprüft nur bei M1 ab Firmware 1.80; beim Q1 nur experimentell.
- **Fehlercodes:** Beim Q1 ist das Fehlerformat noch unbekannt, daher gibt es keine
  Fehlercodes, nur den Betriebszustand.
- **Tagesertrag:** Den rechnet das Victron-System bzw. VRM aus dem Gesamtzähler.
- Ohne Fox-Cloud gibt es auch **keine Firmware-Updates** von Fox.

## Entwicklung und Test ohne Hardware

```sh
python3 -m unittest discover -s tests

# Dienst ohne dbus, Werte nur ins Log:
python3 dbus-foxess-micro.py --config config.sample.ini --dry-run
# zweites Terminal - simulierter Q1:
python3 tools/fake_inverter.py --serial SERIENNUMMER --interval 5

# gegen einen echten Cerbo/Ekrano (schonend: 20 W, Zähler ab 0 kWh):
python3 tools/fake_inverter.py --host <cerbo-ip> --serial 66QTEST0001 --power 20 --interval 10
```

Mit dbus lokal testen: velib_python nach `ext/velib_python` klonen und
`FOXESS_DBUS_SESSION=1 dbus-run-session -- python3 dbus-foxess-micro.py ...` starten.

**Umgebungsvariablen** für Test und Entwicklung. Im normalen Betrieb braucht man keine davon;
alles wird in der `config.ini` eingestellt.

| Variable | Wirkt auf | Wirkung |
|---|---|---|
| `FOXESS_LANG` | Dienst und alle Skripte | `en` oder `de`: überschreibt `language` aus der `config.ini` für einen Aufruf |
| `FOXESS_DBUS_SESSION` | Dienst | `1` = Session-Bus statt System-Bus (lokale Tests mit `dbus-run-session`) |
| `FOXESS_STARTUP_DELAY` | Dienst | Sekunden Wartezeit auf andere Treiber vor der Prüfung der Geräteinstanzen (Standard `20`) |
| `FOX_UPDATE_URL` | Update in der Oberfläche | URL der `version.txt`, `{branch}` wird durch `stable`/`develop` ersetzt (Standard: raw.githubusercontent.com) |
| `FOX_UPDATE_COMMIT_URL` | Update in der Oberfläche | URL für den neuesten Commit eines Branches, `{branch}` wie oben (Standard: GitHub-API) |
| `FOX_UPDATE_STATE` | Update in der Oberfläche | Verzeichnis für Update-Status und -Log (Standard `/data/dbus-foxess-micro.update`) |
| `FOX_DIR` | `update.sh`, `gui-plugin.sh` | Programmverzeichnis (Standard `/data/dbus-foxess-micro`) |
| `FOX_APPS` | `gui-plugin.sh` | App-Verzeichnis von gui-v2 (Standard `/data/apps`) |
| `FOX_VENUS_VERSION` | `gui-plugin.sh` | Datei mit der Venus-OS-Version (Standard `/opt/victronenergy/version`) |
| `FOX_SERVICE_DIR` | `update.sh` | Dienstverzeichnis (Standard `/service/dbus-foxess-micro`) |
| `FOX_LOG` | `update.sh` | Logdatei, die nach dem Update geprüft wird (Standard `/var/log/dbus-foxess-micro/current`) |
| `FOX_INSTALL` | `update.sh` | auszuführendes Installationsskript (Standard `install.sh`) |
| `FOX_STATE` | `update.sh` | so tun, als sei der Dienst `running`, `stopped` oder `notinstalled` |

`FOX_UPDATE_COPY`, `FOX_UPD_LOG` und `FOX_UPD_RESULT` setzen die Skripte intern; nicht selbst setzen.

Die GUI-Plugins (`gui-v2/v1|v2/FoxESS.json`) werden aus den QML-Quellen in `gui-v2/src/` mit Qts `rcc`
gebaut, weil GX-Geräte keine Qt-Werkzeuge haben. Nach einer Änderung an einer Seite:

```sh
python3 tools/build-gui-plugins.py           # gui-v2/v1|v2/FoxESS.json neu bauen
python3 tools/build-gui-plugins.py --check   # aktuell? (prüfen auch die Tests)
```

Die Shell-Skripte werden in einer Umgebung getestet, die nur die BusyBox-Befehle eines echten
Ekrano GX bietet (`tests/venus-busybox-applets.txt`):

```sh
sh tests/venus_env.sh /tmp/venus
env -i PATH=/tmp/venus/bin sh update.sh --help
```

## Credits

Das Protokollwissen (Frame-Format, Handshake, Telemetrie-Offsets) stammt aus
[040medien/foxess_local_gateway](https://github.com/040medien/foxess_local_gateway) (GPL-3.0).
Vielen Dank für das Reverse Engineering!

## Lizenz

[GPL-3.0](LICENSE). Dieses Projekt ist nicht mit FoxESS oder Victron Energy verbunden.
Nutzung auf eigene Verantwortung.
