# dbus-foxess-micro

🇬🇧 **English** · 🇩🇪 [Deutsch](README.de.md)

**FoxESS M1/Q1 micro inverters as PV inverters in the Victron system, fully local, no cloud.**

> ✅ **Runs on real hardware:** a FoxESS **Q1-2400-E** on a Cerbo GX (Venus OS 3.85), router
> GL.iNet Mango with Wi-Fi uplink, since December 2026. The values show up correctly in the
> Victron system and in VRM.
>
> ⚠️ **Still beta.** The protocol comes from reverse engineering (see [Credits](#credits)).
> Feedback with other models (especially the M1 series) is welcome.

---

## How it works

FoxESS micro inverters cannot be polled. They open a TLS connection to the FoxESS cloud
themselves (TCP port **14431**) and push their measurements **about every 90 seconds**.
This project impersonates that cloud on the Cerbo:

```
 Fox inverter ))) Wi-Fi "fox-pv" ))) mini router (OpenWrt) ── home network ── Cerbo GX
                                     └ redirects TCP 14431 to the Cerbo,      └ dbus-foxess-micro
                                       blocks everything else                   → com.victronenergy.pvinverter.*
```

1. **Router** (folder [`router/`](router/), guide: [`router/README.md`](router/README.md)): a cheap
   OpenWrt router such as the GL.iNet Mango (about €25) provides a separate Wi-Fi for the
   inverters. It redirects their cloud connection to the Cerbo and blocks all other internet
   traffic. It also works with a simple consumer router, via cable or Wi-Fi uplink.
2. **Cerbo service** (this repository): accepts the connections, answers the handshake, decodes
   the measurements and creates **one dbus device per inverter**. Inverters are matched by the
   serial number each one sends when it connects.

## Supported devices

| Model | Inputs | Status |
|---|---|---|
| M1-600/800/1000/1200-E | 2 | M1-800-E tested in the reference project |
| Q1-1600/2000/2400/2500-E | 4 | **Q1-2400-E tested with this project** on a Cerbo GX; Q1-2000-E tested in the reference project |

Victron: Cerbo GX / Ekrano GX with Venus OS 3.x.

## Values in the Victron system

| dbus path | Content |
|---|---|
| `/Ac/Power`, `/Ac/Lx/Power` | AC power (W) |
| `/Ac/Lx/Voltage`, `/Ac/Lx/Current` | grid voltage, current |
| `/Ac/Frequency` | grid frequency |
| `/Ac/Energy/Forward` | lifetime yield (kWh) |
| `/Ac/MaxPower` | from the model name (Q1-2400-E → 2400 W) or `maxpower` |
| `/StatusCode` | 7 = running, 8 = standby |
| `/Connected` | 0 when no data arrived for longer than `stale_timeout` |
| `/Pv/0..3/V`, `/I`, `/P`, `/Pv/Power` | **per input** voltage, current and power. PV1 is `/Pv/0`, as Victron numbers trackers. Voltage and power also go to VRM (see below) |
| `/Temperature` | device temperature *(not Victron standard)* |

### PV strings on the GX display

The Victron GUI shows no strings for PV inverters. A small **GUI plugin** adds a page for it:
*Settings → Devices → <inverter> → **PV strings*** (at the bottom of the device page). It lists
voltage, current and power of each input, the total PV power and the temperature. The page
follows the GUI language: English and German; other languages show English.

- Needs **Venus OS 3.70 or newer** (gui-v2). `install.sh` and `update.sh` set it up, and it is
  chosen again at every boot: Venus OS 3.70–3.8x and 3.90+ need different plugins, so it keeps
  fitting after a firmware update.
- Works on the GX display and in the **Remote Console in the browser** (tested on an Ekrano GX
  with Venus OS 3.86 via the Remote Console in the LAN).
- The page sits at every device with product id `0xFFFF`, which other third-party drivers use
  too. For those it only says that there is no FoxESS data.

```sh
sh /data/dbus-foxess-micro/gui-plugin.sh status   # what is installed
sh /data/dbus-foxess-micro/gui-plugin.sh off      # remove, stays off
sh /data/dbus-foxess-micro/gui-plugin.sh on       # enable again
```

If the entry does not show up right away: `svc -t /service/start-gui` restarts the GUI.

### PV strings in VRM

The GX device's VRM logger sends the **voltage and power of each input** (`/Pv/0..3/V`, `/P`)
of a PV inverter to VRM, but not the current. VRM has no ready-made widget for them, but you
can build one in the portal: **Advanced → custom widget**, then choose the FoxESS PV inverter
and its tracker values (up to 6 per widget, e.g. one widget for the power of all inputs and
one for the voltages). Tested with an Ekrano GX (Venus OS 3.86).

## Installation

### 1. Set up the router

See [`router/README.md`](router/README.md). The Cerbo needs a **fixed IP** in the home network.

### 2. Install the service on the Cerbo

Enable SSH (Victron docs "Root Access"): *Settings → General → Access level "Superuser"*,
set a root password, enable SSH on LAN. Then:

```sh
ssh root@<cerbo-ip>

cd /tmp
wget -O fox.tgz https://github.com/byPARSE/dbus-foxess-micro/archive/refs/heads/stable.tar.gz
tar xzf fox.tgz
mkdir -p /data/dbus-foxess-micro
cp -r /tmp/dbus-foxess-micro-stable/. /data/dbus-foxess-micro/
sh /data/dbus-foxess-micro/install.sh
# clean up the temporary files
rm -rf /tmp/fox.tgz /tmp/dbus-foxess-micro-stable
```

`/tmp` lives in RAM on Venus OS and is emptied on every reboot anyway. `update.sh` cleans up
after itself.

**Check the version:**

```sh
cat /data/dbus-foxess-micro/version.txt                                                 # installed
wget -qO- https://raw.githubusercontent.com/byPARSE/dbus-foxess-micro/stable/version.txt   # latest
```

`install.sh` shows both versions at the end. Every start writes a line
`===== Start dbus-foxess-micro vX.Y.Z =====` to the log, so you can tell which part of the log
belongs to which version.

The service lives in `/data`, so it survives firmware updates. It is started via `/data/rc.local`.

### Updates

**From the GUI (Remote Console or GX display):** *Settings → Integrations → UI plugins →
**FoxESS***, or *PV strings → Software update*. The page shows the installed and the available
version and has a button to install it. The update channel can be chosen there:

| Channel | Installs |
|---|---|
| **Stable** (default) | the latest release, only when it is newer than the installed one |
| **Develop** | the development state, whenever it has new commits (for testing; back: choose Stable → **Back to stable**, from v0.8.0 on) |

Choosing the channel and installing need the access level **Installer** (user and installer
password of the GX device); checking works for everyone. The service checks GitHub once a day
(`update_check=0` in `config.ini` turns that off). The installation is the same `update.sh` as
below, with backup, check and automatic rollback; the page shows the result. Needs a running
service.

**From the command line:**

```sh
sh /data/dbus-foxess-micro/update.sh             # latest stable version (default)
sh /data/dbus-foxess-micro/update.sh --develop   # development state, for testing only
sh /data/dbus-foxess-micro/update.sh v0.2.0      # a specific version, e.g. downgrade
sh /data/dbus-foxess-micro/update.sh -f          # reinstall the same version
sh /data/dbus-foxess-micro/update.sh --start     # start afterwards even if it was stopped
```

What an update does:

1. Compare installed and available version. If already up to date, nothing happens.
2. Back up the current directory to `/data/dbus-foxess-micro.bak`.
3. Install the new version. `config.ini` and `cert/` are never touched.
4. **If the service was running**, it is restarted and the script waits up to 120 s until the
   new version runs cleanly. **If it was stopped**, it stays off and the new version is only
   verified with a self-test (configuration, modules, certificate) without starting it.
   If that fails, **the old version is restored automatically** (in place: a shell standing in
   `/data/dbus-foxess-micro` keeps working).
5. **New options** of the new version are listed. Your `config.ini` is never changed: options
   that are missing there simply use their default value.

### Starting and stopping the service

```sh
sh /data/dbus-foxess-micro/stop.sh      # stop; stays off, also after reboot and updates
sh /data/dbus-foxess-micro/start.sh     # start again
sh /data/dbus-foxess-micro/restart.sh   # restart, e.g. after editing config.ini
python3 /data/dbus-foxess-micro/dbus-foxess-micro.py --check   # check the configuration
```

`svc -d /service/dbus-foxess-micro` only stops the service until the next reboot of the Cerbo.
It also stays off during an update.

### Branches

| Branch | Content |
|---|---|
| `stable` | released versions (default for installation and `update.sh`) |
| `develop` | current development, may be untested |

Released versions are also available as [Releases](https://github.com/byPARSE/dbus-foxess-micro/releases).

### 3. Configure

```sh
nano /data/dbus-foxess-micro/config.ini
sh /data/dbus-foxess-micro/restart.sh
```

```ini
[GLOBAL]
language=en
listen_port=14431
stale_timeout=300
loglevel=INFO

[INVERTER0]
name=Garage roof
sn=66QXXXXXXXXXXX
deviceinstance=38
phase=L1
acposition=acoutput

[INVERTER1]
name=Carport
sn=66QYYYYYYYYYYY
deviceinstance=39
phase=3P
acposition=acinput
```

| Key | Values |
|---|---|
| `language` *(GLOBAL)* | `en` (default) or `de`: language of all log and script messages |
| `name` | display name |
| `sn` | serial number of the inverter |
| `deviceinstance` | unique Victron device instance |
| `phase` | `L1`, `L2`, `L3` or `3P` (power split evenly over three phases) |
| `acposition` | `acinput` (AC input) or `acoutput` (AC output of the Multi/Quattro); `acinput2` is also possible |
| `maxpower` | optional, in W |

**Duplicate device instances are prevented.** On start the service waits 20 seconds so other
drivers can come up. Then it checks all Victron devices on the dbus. If a `deviceinstance` from
`config.ini` is already taken, **that one** inverter is not registered, the others keep running.
The log names the device that already uses the number:

```
ERROR foxess: [INVERTER0] deviceinstance 38 is already used by com.victronenergy.pvinverter.fronius_... -
inverter will NOT be registered. Please choose a free deviceinstance in config.ini.
```

The check is repeated every 5 minutes. If another device with the same number shows up later,
a warning appears in the log.

**Serial number unknown?** Just let the inverter connect. Unknown inverters show up in the log
with a ready-to-paste configuration snippet:

```sh
tail -F /var/log/dbus-foxess-micro/current | tai64nlocal
# WARNING foxess: Unknown inverter connected: sn=66Q...
```

**Missing options:** every option has a default value, so an older `config.ini` keeps working
after updates. `config.sample.ini` is replaced on every update and documents all options.
To see which ones your `config.ini` does not set:

```sh
sh /data/dbus-foxess-micro/config-diff.sh
```

### Uninstall

```sh
sh /data/dbus-foxess-micro/uninstall.sh
```

`install.sh` and `uninstall.sh` also stop stray instances of the service that run outside the
service supervisor (they would keep the dbus name taken). If the name is taken anyway, the
service logs which process holds it and retries every 30 s.

## Limitations

- **Updates about every 90 s.** That is how often the inverters send. Not suitable for fast
  control loops such as zero feed-in.
- **Read-only.** The devices support a power limit, but it is not implemented here (yet).
- **Fault codes:** the Q1 fault format is still unknown, so there are no fault codes, only the
  operating state.
- **Daily yield:** calculated by the Victron system / VRM from the lifetime counter.
- Without the FoxESS cloud there are **no firmware updates** from FoxESS.

## Development and testing without hardware

```sh
python3 -m unittest discover -s tests

# service without dbus, values only in the log:
python3 dbus-foxess-micro.py --config config.sample.ini --dry-run
# second terminal - simulated Q1:
python3 tools/fake_inverter.py --serial SERIALNUMBER --interval 5

# against a real Cerbo/Ekrano (gentle: 20 W, counter starts at 0 kWh):
python3 tools/fake_inverter.py --host <cerbo-ip> --serial 66QTEST0001 --power 20 --interval 10
```

To test with dbus locally: clone velib_python into `ext/velib_python` and start
`FOXESS_DBUS_SESSION=1 dbus-run-session -- python3 dbus-foxess-micro.py ...`.
`FOXESS_LANG=de` overrides the language for a single run.

The GUI plugins (`gui-v2/v1|v2/FoxESS.json`) are built from the QML sources in `gui-v2/src/` with Qt's
`rcc`, because GX devices have no Qt tools. After changing a page:

```sh
python3 tools/build-gui-plugins.py           # rebuild gui-v2/v1|v2/FoxESS.json
python3 tools/build-gui-plugins.py --check   # are they up to date? (the tests check this too)
```

Shell scripts are tested in an environment that only offers the BusyBox applets of a real
Ekrano GX (`tests/venus-busybox-applets.txt`):

```sh
sh tests/venus_env.sh /tmp/venus
env -i PATH=/tmp/venus/bin sh update.sh --help
```

## Credits

The protocol knowledge (frame format, handshake, telemetry offsets) comes from
[040medien/foxess_local_gateway](https://github.com/040medien/foxess_local_gateway) (GPL-3.0).
Many thanks for the reverse engineering!

## License

[GPL-3.0](LICENSE). This project is not affiliated with FoxESS or Victron Energy. Use at your
own risk.
