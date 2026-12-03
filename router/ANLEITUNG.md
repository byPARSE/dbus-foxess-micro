# Fox-PV-Gateway: Einrichtung GL.iNet Mango (GL-MT300N-V2)

🇬🇧 [English](README.md) · 🇩🇪 **Deutsch**

Der Mango spannt ein eigenes WLAN **fox-pv** für die Fox-Wechselrichter auf und leitet
deren Cloud-Verbindung (TCP-Port 14431) auf den Victron Cerbo um. Alles andere, was die
Wechselrichter ins Internet schicken wollen, wird gesperrt.

```
 Fox-WR ))) fox-pv-WLAN ))) Mango ──Kabel oder WLAN── FritzBox ── Cerbo GX
                             │
                             └─ Port 14431 → Cerbo-IP, Rest gesperrt
```

**Du brauchst:** Mango + USB-Netzteil (5 V), Netzwerkkabel, Laptop, die Datei
`foxpv-setup.sh` und etwa 20 Minuten.

---

## Schritt 1: Offizielles OpenWrt aufspielen

1. Im Browser **https://firmware-selector.openwrt.org** öffnen und nach `GL-MT300N-V2` suchen.
   Die aktuelle stabile Version wählen (25.12.x) und die Datei **SYSUPGRADE** herunterladen.
   Der Name sieht etwa so aus: `openwrt-25.12.x-ramips-mt76x8-glinet_gl-mt300n-v2-squashfs-sysupgrade.bin`.
2. Mango mit Strom versorgen und den Laptop per Kabel an die **LAN-Buchse** anschließen
   (nicht an WAN).
3. **http://192.168.8.1** öffnen. Das ist die GL.iNet-Oberfläche. Sprache und Admin-Passwort
   festlegen, das Passwort ist nur vorübergehend.
4. **System → Upgrade → Local Upgrade**: die `.bin`-Datei hochladen und
   **„Keep Settings“ deaktivieren**. Dann installieren.
5. Etwa 3 Minuten warten, bis die LED ruhig leuchtet. Danach meldet sich der Router unter
   **192.168.1.1** mit reinem OpenWrt. Das Netzwerkkabel ziehst du dafür kurz ab und
   steckst es wieder ein.

> **Notfall, falls der Router nicht mehr reagiert:** Reset-Knopf gedrückt halten,
> Strom einstecken und den Knopf weitere 5–10 Sekunden halten, bis die LED mehrmals blinkt.
> Den Laptop auf die feste IP `192.168.1.2/24` stellen, dann **http://192.168.1.1** öffnen.
> Dort kann man das Image erneut hochladen.

## Schritt 2: Konfiguration ausfüllen

`foxpv-setup.sh` mit einem Texteditor öffnen und **nur den oberen Block** ausfüllen:

| Wert | Bedeutung |
|---|---|
| `CERBO_IP` | IP des Cerbo, z. B. `192.168.178.50`. Den Cerbo in der FritzBox auf eine **feste IP** stellen: *Heimnetz → Netzwerk → Gerät bearbeiten → „Immer dieselbe IPv4-Adresse zuweisen“*. |
| `HOME_SSID` / `HOME_KEY` | Nur wenn der Mango **per WLAN** mit der FritzBox verbunden wird. Bei **Kabel beide leer lassen**. |
| `FOXPV_SSID` | Name des Wechselrichter-WLANs, Standard `fox-pv`. |
| `FOXPV_KEY` | Passwort für fox-pv, 8–63 Zeichen. **Notieren**, der Wechselrichter braucht es in Schritt 5. |
| `ROUTER_PW` | Admin-Passwort für den Mango, mindestens 8 Zeichen. |
| `LANGUAGE` | Sprache der Skriptausgaben: `en` oder `de`. |

Das Skript bricht mit einer Fehlermeldung ab, solange ein Pflichtwert fehlt. Dabei wird
nichts verstellt.

> 🔒 Die ausgefüllte Datei enthält Passwörter im Klartext: nicht in Clouds oder Git
> ablegen. Am besten eine leere Vorlage behalten und pro Anlage eine Kopie ausfüllen.

## Schritt 3: Konfiguration aufspielen

Den Laptop weiter an der LAN-Buchse lassen. Im Terminal, im Ordner mit der Datei:

```sh
scp -O foxpv-setup.sh root@192.168.1.1:/tmp/
ssh root@192.168.1.1 sh /tmp/foxpv-setup.sh
```

Frisches OpenWrt hat noch kein Passwort, Enter reicht. Falls `ssh` wegen eines alten
Schlüssels meckert: `ssh-keygen -R 192.168.1.1`.

> **Heimnetz ist auch 192.168.x.1?** Frisches OpenWrt benutzt am LAN `192.168.1.1`.
> Liegt dein Heimnetz ebenfalls in `192.168.1.0/24`, die **WAN-Buchse erst nach diesem
> Schritt** anschließen. Danach liegt das LAN auf `192.168.77.1`, und es gibt keinen Konflikt mehr.

> **SSH-Schlüssel statt Passwort:** Das OpenWrt-Image für den Mango (ramips/mt76x8) kann
> **kein ED25519**, nur RSA. Ein ED25519-Schlüssel wird ohne Meldung abgelehnt. Also einen
> RSA-Schlüssel nehmen, z. B. `ssh-keygen -t rsa -b 3072 -f ~/.ssh/id_rsa_foxpv`, und
> eintragen mit `ssh root@192.168.77.1 'cat > /etc/dropbear/authorized_keys' < ~/.ssh/id_rsa_foxpv.pub`.

Das Skript richtet alles ein und startet den Router neu. **Danach hat er neue Adressen:**

- Per Kabel an der LAN-Buchse: **http://192.168.77.1** bzw. `ssh root@192.168.77.1`
- Aus dem Hausnetz: in der FritzBox nach dem Gerät **foxpv-gw** schauen

## Schritt 4: An die FritzBox anschließen und aufstellen

- **Mit Kabel:** Kabel von der **WAN-Buchse** des Mango zur FritzBox bzw. zu einem Switch.
- **Per WLAN:** Er verbindet sich von selbst mit `HOME_SSID`. Das funktioniert nur
  über **2,4 GHz**. Die FritzBox muss am Aufstellort also im 2,4-GHz-Band ankommen.

Aufstellen möglichst nah an den Wechselrichtern, aber **im Schatten und trocken**:
Dachboden, Garagenwand. Der Router ist nur für 0–40 °C ausgelegt.

## Schritt 5: Wechselrichter ins fox-pv-WLAN bringen

Das geht einmalig per Bluetooth:
- über die **Fox-App** (Netzwerk-/WLAN-Einrichtung des Geräts): `fox-pv` auswählen und das
  Passwort aus `FOXPV_KEY` eintragen,
- oder ohne App mit dem Bluetooth-Skript des Projekts *foxess_local_gateway*.

> **War der Wechselrichter schon mit einem anderen WLAN verbunden?** Dann zeigt die App
> zunächst **keine WLAN-Liste** an. Erst die vorhandenen WLAN-Einstellungen des
> Wechselrichters in der App zurücksetzen bzw. löschen. Danach erscheint die Liste wieder,
> und `fox-pv` lässt sich ohne Probleme auswählen. So erlebt beim ersten echten Einsatz
> (Q1-2400-E).

Nach 1–2 Minuten sollte er im fox-pv-WLAN auftauchen (Prüfung siehe unten).

## Cerbo-IP nachträglich eintragen oder ändern

Per SSH auf dem Mango:

```sh
foxpv-set-cerbo 192.168.178.50
```

Alternativ in der Weboberfläche: **Netzwerk → Firewall → Portweiterleitungen →
„Fox-to-Cerbo“ → Interne IP-Adresse** ändern, dann *Speichern & Anwenden*.
Der Watchdog liest die IP von dort automatisch mit.

---

## Prüfen, ob alles läuft

Per SSH auf dem Mango:

| Befehl | Erwartung |
|---|---|
| `cat /tmp/dhcp.leases` | Der Wechselrichter steht mit einer IP `192.168.78.x` drin. |
| `ping -c3 <CERBO_IP>` | Antworten kommen. Wichtig für den Watchdog. |
| `grep 14431 /proc/net/nf_conntrack` | Verbindungen vom Wechselrichter auf Port 14431 mit Ziel Cerbo-IP. |
| `iwinfo` | `fox-pv` aktiv. Bei WLAN-Uplink ist zusätzlich die FritzBox verbunden. |
| `logread -e foxpv` | Meldungen des Watchdogs, falls der Cerbo nicht erreichbar war. |

> Solange der Fox-Dienst auf dem Cerbo noch nicht installiert ist, werden die
> Verbindungen dort abgewiesen. Das ist normal: Die Umleitung funktioniert trotzdem,
> man sieht sie in `nf_conntrack`.

## Was der Router sonst noch tut

- **Watchdog:** Ist der Cerbo 30 Minuten lang nicht per Ping erreichbar, startet der
  Mango neu, höchstens etwa einmal pro Stunde. Antwortet der Cerbo grundsätzlich nicht
  auf Ping, startet er also stündlich neu. Das ist harmlos, lässt sich aber prüfen
  (siehe Tabelle oben).
- **Kein IPv6** im fox-pv-Netz, damit die Wechselrichter nicht an der Umleitung vorbei
  über IPv6 rausgehen.
- **Zeitserver:** Der Router stellt den Wechselrichtern die Uhrzeit bereit.
- **Updates:** OpenWrt-Updates per *System → Sicherung/Firmware aktualisieren* mit
  „Einstellungen beibehalten“. Die Fox-Einstellungen bleiben erhalten.

## Fehlersuche

| Problem | Lösung |
|---|---|
| Wechselrichter findet `fox-pv` nicht | Er kann nur 2,4 GHz. Abstand verringern. `iwinfo` prüfen. |
| App zeigt keine WLAN-Liste an | Alte WLAN-Einstellungen des Wechselrichters in der App zurücksetzen, siehe Schritt 5. |
| Bei WLAN-Uplink fehlt `fox-pv` ganz | Mango und FritzBox teilen sich ein Funkmodul. Ist die FritzBox nicht erreichbar, startet auch fox-pv nicht. FritzBox-Passwort und 2,4-GHz-Empfang prüfen. |
| Kein Zugriff mehr auf den Router | Per Kabel an LAN: `192.168.77.1`. Notfalls Reset-Knopf 10 Sekunden halten: Werkszustand, dann ab Schritt 3. |
| Cerbo-IP hat sich geändert | `foxpv-set-cerbo <neue IP>` und in der FritzBox eine feste IP vergeben. |
