# Fox PV gateway: setting up a GL.iNet Mango (GL-MT300N-V2)

🇬🇧 **English** · 🇩🇪 [Deutsch](ANLEITUNG.md)

The Mango provides a separate Wi-Fi **fox-pv** for the FoxESS inverters and redirects their
cloud connection (TCP port 14431) to the Victron Cerbo. Everything else the inverters try to
send to the internet is blocked.

```
 Fox inverter ))) fox-pv Wi-Fi ))) Mango ──cable or Wi-Fi── home router ── Cerbo GX
                                    │
                                    └─ port 14431 → Cerbo IP, everything else blocked
```

**You need:** Mango + USB power supply (5 V), network cable, laptop, the file
`foxpv-setup.sh` and about 20 minutes.

---

## Step 1: Install official OpenWrt

1. Open **https://firmware-selector.openwrt.org** and search for `GL-MT300N-V2`.
   Choose the current stable version (25.12.x) and download the **SYSUPGRADE** file.
   It is named roughly `openwrt-25.12.x-ramips-mt76x8-glinet_gl-mt300n-v2-squashfs-sysupgrade.bin`.
2. Power the Mango and connect the laptop by cable to the **LAN port** (not WAN).
3. Open **http://192.168.8.1**. This is the GL.iNet web interface. Choose a language and set an
   admin password; the password is only temporary.
4. **System → Upgrade → Local Upgrade**: upload the `.bin` file and **uncheck
   "Keep Settings"**. Then install.
5. Wait about 3 minutes until the LED is steady. Afterwards the router answers at
   **192.168.1.1** with plain OpenWrt. Unplug and replug the network cable once.

> **Emergency, if the router no longer responds:** hold the reset button, plug in power and
> keep holding for another 5–10 seconds until the LED blinks several times. Set the laptop to
> the fixed IP `192.168.1.2/24` and open **http://192.168.1.1**. You can upload the image again
> there.

## Step 2: Fill in the configuration

Open `foxpv-setup.sh` in a text editor and fill in **only the block at the top**:

| Value | Meaning |
|---|---|
| `CERBO_IP` | IP of the Cerbo, e.g. `192.168.178.50`. Give the Cerbo a **fixed IP** in your home router (DHCP reservation). |
| `HOME_SSID` / `HOME_KEY` | Only if the Mango connects to the home router **via Wi-Fi**. **Leave both empty when using a cable.** |
| `FOXPV_SSID` | Name of the inverter Wi-Fi, default `fox-pv`. |
| `FOXPV_KEY` | Password for fox-pv, 8–63 characters. **Write it down**, the inverter needs it in step 5. |
| `ROUTER_PW` | Admin password for the Mango, at least 8 characters. |
| `LANGUAGE` | Language of the script output: `en` or `de`. |

The script aborts with an error message as long as a required value is missing. Nothing is
changed in that case.

> 🔒 The filled-in file contains passwords in plain text: do not store it in a cloud or in Git.
> Keep an empty template and make a filled-in copy per site.

## Step 3: Apply the configuration

Keep the laptop connected to the LAN port. In a terminal, in the folder with the file:

```sh
scp -O foxpv-setup.sh root@192.168.1.1:/tmp/
ssh root@192.168.1.1 sh /tmp/foxpv-setup.sh
```

Fresh OpenWrt has no password yet, just press Enter. If `ssh` complains about an old key:
`ssh-keygen -R 192.168.1.1`.

> **Home network also 192.168.1.x?** Fresh OpenWrt uses `192.168.1.1` on LAN. If your home
> network is `192.168.1.0/24` too, connect the **WAN port only after this step**. Afterwards
> the LAN is on `192.168.77.1` and there is no conflict.

> **SSH key instead of password:** the OpenWrt image for the Mango (ramips/mt76x8) supports
> **no ED25519**, only RSA. An ED25519 key is rejected silently. Use an RSA key, e.g.
> `ssh-keygen -t rsa -b 3072 -f ~/.ssh/id_rsa_foxpv`, and install it with
> `ssh root@192.168.77.1 'cat > /etc/dropbear/authorized_keys' < ~/.ssh/id_rsa_foxpv.pub`.

The script sets everything up and reboots the router. **Afterwards it has new addresses:**

- By cable at the LAN port: **http://192.168.77.1** or `ssh root@192.168.77.1`
- From the home network: look for the device **foxpv-gw** in your home router

## Step 4: Connect to the home router and place it

- **With cable:** cable from the Mango's **WAN port** to the home router or a switch.
- **Via Wi-Fi:** it connects to `HOME_SSID` by itself. This only works on **2.4 GHz**, so the
  home Wi-Fi must reach the location in the 2.4 GHz band.

Place it as close to the inverters as possible, but **in the shade and dry**: attic, garage
wall. The router is only rated for 0–40 °C.

## Step 5: Bring the inverters into the fox-pv Wi-Fi

This is done once via Bluetooth:
- with the **FoxESS app** (network / Wi-Fi setup of the device): select `fox-pv` and enter the
  password from `FOXPV_KEY`,
- or without the app using the Bluetooth script of the *foxess_local_gateway* project.

> **Was the inverter already connected to another Wi-Fi?** Then the app first shows **no
> Wi-Fi list**. Reset or delete the inverter's existing Wi-Fi settings in the app first. After
> that the list shows up again and `fox-pv` can be selected without problems. This is what
> happened on the first real installation (Q1-2400-E).

After 1–2 minutes it should appear in the fox-pv Wi-Fi (see checks below).

## Setting or changing the Cerbo IP later

Via SSH on the Mango:

```sh
foxpv-set-cerbo 192.168.178.50
```

Alternatively in the web interface: **Network → Firewall → Port Forwards → "Fox-to-Cerbo" →
Internal IP address**, then *Save & Apply*. The watchdog picks the IP up from there
automatically.

---

## Checking that everything works

Via SSH on the Mango:

| Command | Expected |
|---|---|
| `cat /tmp/dhcp.leases` | The inverter is listed with an IP `192.168.78.x`. |
| `ping -c3 <CERBO_IP>` | Replies arrive. Important for the watchdog. |
| `grep 14431 /proc/net/nf_conntrack` | Connections from the inverter on port 14431 with destination Cerbo IP. |
| `iwinfo` | `fox-pv` active. With a Wi-Fi uplink the home router is connected as well. |
| `logread -e foxpv` | Watchdog messages, if the Cerbo was unreachable. |

> As long as the Fox service is not yet installed on the Cerbo, the connections are refused
> there. That is normal: the redirect still works, you can see it in `nf_conntrack`.

## What else the router does

- **Watchdog:** if the Cerbo cannot be pinged for 30 minutes, the Mango reboots, at most about
  once per hour. If the Cerbo never answers pings, it reboots hourly. That is harmless but can
  be checked (see table above).
- **No IPv6** in the fox-pv network, so the inverters cannot bypass the redirect via IPv6.
- **Time server:** the router provides the time to the inverters.
- **Updates:** OpenWrt updates via *System → Backup / Flash Firmware* with "Keep settings".
  The Fox settings are kept.

## Troubleshooting

| Problem | Solution |
|---|---|
| Inverter does not find `fox-pv` | It only supports 2.4 GHz. Reduce the distance. Check `iwinfo`. |
| The app shows no Wi-Fi list | Reset the inverter's old Wi-Fi settings in the app, see step 5. |
| With Wi-Fi uplink `fox-pv` is missing entirely | Mango and home router share one radio. If the home router cannot be reached, fox-pv does not start either. Check the home Wi-Fi password and 2.4 GHz reception. |
| No access to the router anymore | By cable at LAN: `192.168.77.1`. If necessary hold the reset button for 10 seconds: factory reset, then continue at step 3. |
| The Cerbo IP has changed | `foxpv-set-cerbo <new IP>` and give the Cerbo a fixed IP in the home router. |
