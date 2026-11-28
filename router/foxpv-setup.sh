#!/bin/sh
# =============================================================================
#  foxpv-setup.sh  -  Fox-Mikrowechselrichter-Gateway fuer OpenWrt (GL.iNet Mango)
#
#  Macht aus einem frisch geflashten OpenWrt-Router ein Gateway, das
#   - ein eigenes 2,4-GHz-WLAN fuer die Fox-Wechselrichter aufspannt,
#   - deren Cloud-Verbindung (TCP 14431) auf den Victron Cerbo umleitet,
#   - jeden anderen Internetverkehr der Wechselrichter sperrt,
#   - sich per Kabel (bevorzugt) oder WLAN mit dem Hausnetz verbindet,
#   - sich bei dauerhaftem Verbindungsverlust selbst neu startet.
#
#  Aufruf auf dem Router:  sh /tmp/foxpv-setup.sh
#  Das Skript kann gefahrlos mehrfach ausgefuehrt werden.
# =============================================================================

# ===== Pro Anlage anpassen ===================================================
CERBO_IP="192.168.178.XXX"   # IP des Cerbo im Hausnetz (feste IP in der FritzBox!)
HOME_SSID=""                 # Hausseitiges WLAN. LEER lassen bei Kabelanschluss!
HOME_KEY=""                  # Passwort hausseitiges WLAN
FOXPV_SSID="fox-pv"          # WLAN fuer die Wechselrichter
FOXPV_KEY=""                 # Passwort fox-pv (8-63 Zeichen)
ROUTER_PW=""                 # Admin-Passwort fuer den Router (root)
# =============================================================================

# ----- Feste Einstellungen (normalerweise nicht aendern) ---------------------
LAN_IP="192.168.77.1"        # LAN-Buchse des Routers (Wartungszugang per Kabel)
FOXPV_IP="192.168.78.1"      # Netz der Wechselrichter
FOX_PORT="14431"             # Port der Fox-Cloud-Verbindung
ADMIN_FROM_HOME="1"          # 1 = SSH/Weboberflaeche auch aus dem Hausnetz erreichbar

# ----- Pruefungen ------------------------------------------------------------
fail() { echo "FEHLER: $*" >&2; exit 1; }

valid_ip() {
	echo "$1" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$' || return 1
	for o in $(echo "$1" | tr '.' ' '); do [ "$o" -le 255 ] || return 1; done
}

[ -f /etc/openwrt_release ] || fail "Das ist kein OpenWrt-System."
valid_ip "$CERBO_IP" || fail "CERBO_IP ist nicht ausgefuellt oder ungueltig: '$CERBO_IP'"
[ ${#FOXPV_KEY} -ge 8 ] && [ ${#FOXPV_KEY} -le 63 ] || fail "FOXPV_KEY muss 8-63 Zeichen lang sein."
[ -n "$FOXPV_SSID" ] || fail "FOXPV_SSID ist leer."
[ ${#ROUTER_PW} -ge 8 ] || fail "ROUTER_PW muss mindestens 8 Zeichen lang sein."
if [ -n "$HOME_SSID" ]; then
	[ ${#HOME_KEY} -ge 8 ] || fail "HOME_KEY fehlt oder ist zu kurz (WLAN-Uplink gewaehlt)."
fi
uci -q get wireless.radio0 >/dev/null || fail "Kein WLAN-Funkmodul radio0 gefunden."

echo ">> Konfiguriere Fox-PV-Gateway (Cerbo: $CERBO_IP, Uplink: ${HOME_SSID:+WLAN '$HOME_SSID' + }Kabel)"

# ----- System ----------------------------------------------------------------
uci set system.@system[0].hostname='foxpv-gw'
uci set system.@system[0].zonename='Europe/Berlin'
uci set system.@system[0].timezone='CET-1CEST,M3.5.0,M10.5.0/3'
uci set system.ntp.enabled='1'
uci set system.ntp.enable_server='1'      # Router dient den Wechselrichtern als Zeitserver

# ----- Netzwerk --------------------------------------------------------------
uci set network.lan.ipaddr="$LAN_IP"
uci set network.lan.netmask='255.255.255.0'

uci set network.foxpv='interface'
uci set network.foxpv.proto='static'
uci set network.foxpv.ipaddr="$FOXPV_IP"
uci set network.foxpv.netmask='255.255.255.0'

uci set network.wan.metric='10'           # Kabel hat Vorrang vor WLAN
if [ -n "$HOME_SSID" ]; then
	uci set network.wwan='interface'
	uci set network.wwan.proto='dhcp'
	uci set network.wwan.metric='20'
else
	uci -q delete network.wwan
fi

# ----- DHCP / DNS ------------------------------------------------------------
uci set dhcp.foxpv='dhcp'
uci set dhcp.foxpv.interface='foxpv'
uci set dhcp.foxpv.start='100'
uci set dhcp.foxpv.limit='100'
uci set dhcp.foxpv.leasetime='12h'
uci set dhcp.foxpv.dhcpv6='disabled'      # kein IPv6 fuer die Wechselrichter:
uci set dhcp.foxpv.ra='disabled'          # sie sollen nur IPv4 (umgeleitet) nutzen

# ----- WLAN ------------------------------------------------------------------
uci set wireless.radio0.disabled='0'
uci set wireless.radio0.country='DE'
uci set wireless.radio0.channel='auto'
uci set wireless.radio0.htmode='HT20'     # 20 MHz: robuster, reicht voellig
uci -q delete wireless.default_radio0     # offenes Standard-WLAN "OpenWrt" entfernen

uci set wireless.foxpv='wifi-iface'
uci set wireless.foxpv.device='radio0'
uci set wireless.foxpv.mode='ap'
uci set wireless.foxpv.network='foxpv'
uci set wireless.foxpv.ssid="$FOXPV_SSID"
uci set wireless.foxpv.encryption='psk2+ccmp'  # WPA2: verstehen alle Wechselrichter
uci set wireless.foxpv.key="$FOXPV_KEY"

if [ -n "$HOME_SSID" ]; then
	uci set wireless.home='wifi-iface'
	uci set wireless.home.device='radio0'
	uci set wireless.home.mode='sta'
	uci set wireless.home.network='wwan'
	uci set wireless.home.ssid="$HOME_SSID"
	uci set wireless.home.encryption='psk2'
	uci set wireless.home.key="$HOME_KEY"
else
	uci -q delete wireless.home
fi

# ----- Firewall --------------------------------------------------------------
# wwan in die WAN-Zone aufnehmen
WANZ=""
i=0
while uci -q get firewall.@zone[$i] >/dev/null; do
	[ "$(uci -q get firewall.@zone[$i].name)" = "wan" ] && WANZ="@zone[$i]"
	i=$((i + 1))
done
[ -n "$WANZ" ] || fail "Firewall-Zone 'wan' nicht gefunden."
uci -q del_list firewall.$WANZ.network='wwan'
[ -n "$HOME_SSID" ] && uci add_list firewall.$WANZ.network='wwan'

# Zone der Wechselrichter: darf nichts, ausser was unten erlaubt wird
uci set firewall.foxpv_zone='zone'
uci set firewall.foxpv_zone.name='foxpv'
uci set firewall.foxpv_zone.network='foxpv'
uci set firewall.foxpv_zone.input='REJECT'
uci set firewall.foxpv_zone.output='ACCEPT'
uci set firewall.foxpv_zone.forward='REJECT'

# Wechselrichter duerfen beim Router: DHCP, DNS, Zeit
uci set firewall.foxpv_dhcp='rule'
uci set firewall.foxpv_dhcp.name='FoxPV-DHCP'
uci set firewall.foxpv_dhcp.src='foxpv'
uci set firewall.foxpv_dhcp.proto='udp'
uci set firewall.foxpv_dhcp.dest_port='67-68'
uci set firewall.foxpv_dhcp.target='ACCEPT'

uci set firewall.foxpv_dns='rule'
uci set firewall.foxpv_dns.name='FoxPV-DNS'
uci set firewall.foxpv_dns.src='foxpv'
uci set firewall.foxpv_dns.proto='tcp udp'
uci set firewall.foxpv_dns.dest_port='53'
uci set firewall.foxpv_dns.target='ACCEPT'

uci set firewall.foxpv_ntp='rule'
uci set firewall.foxpv_ntp.name='FoxPV-NTP'
uci set firewall.foxpv_ntp.src='foxpv'
uci set firewall.foxpv_ntp.proto='udp'
uci set firewall.foxpv_ntp.dest_port='123'
uci set firewall.foxpv_ntp.target='ACCEPT'

# DIE Umleitung: jede Verbindung auf TCP 14431 (egal an welche Ziel-IP) -> Cerbo
uci set firewall.fox_to_cerbo='redirect'
uci set firewall.fox_to_cerbo.name='Fox-to-Cerbo'
uci set firewall.fox_to_cerbo.target='DNAT'
uci set firewall.fox_to_cerbo.src='foxpv'
uci set firewall.fox_to_cerbo.dest='wan'
uci set firewall.fox_to_cerbo.proto='tcp'
uci set firewall.fox_to_cerbo.src_dport="$FOX_PORT"
uci set firewall.fox_to_cerbo.dest_ip="$CERBO_IP"
uci set firewall.fox_to_cerbo.dest_port="$FOX_PORT"

# Wartungszugang aus dem Hausnetz (SSH + Weboberflaeche)
if [ "$ADMIN_FROM_HOME" = "1" ]; then
	uci set firewall.admin_home='rule'
	uci set firewall.admin_home.name='Admin-from-Home'
	uci set firewall.admin_home.src='wan'
	uci set firewall.admin_home.proto='tcp'
	uci set firewall.admin_home.dest_port='22 80 443'
	uci set firewall.admin_home.target='ACCEPT'
else
	uci -q delete firewall.admin_home
fi

# ----- Watchdog --------------------------------------------------------------
cat > /usr/bin/foxpv-watchdog.sh <<'EOF'
#!/bin/sh
# Startet den Router neu, wenn der Cerbo 30 Minuten lang nicht erreichbar ist.
# Wird alle 5 Minuten per cron aufgerufen.
TARGET="$(uci -q get firewall.fox_to_cerbo.dest_ip)"
CNT=/tmp/foxpv-wd.count
MAX=6
UP=$(cut -d. -f1 /proc/uptime)
[ -n "$TARGET" ] || exit 0
[ "$UP" -lt 1800 ] && exit 0      # nach Neustart 30 min Ruhe -> keine Neustart-Schleife
if ping -c 3 -W 3 "$TARGET" >/dev/null 2>&1; then
	echo 0 > "$CNT"
	exit 0
fi
N=$(( $(cat "$CNT" 2>/dev/null || echo 0) + 1 ))
echo "$N" > "$CNT"
logger -t foxpv-watchdog "Cerbo $TARGET nicht erreichbar ($N/$MAX)"
if [ "$N" -ge "$MAX" ]; then
	logger -t foxpv-watchdog "Neustart wegen dauerhaftem Verbindungsverlust"
	sync; reboot
fi
EOF
chmod 755 /usr/bin/foxpv-watchdog.sh

# Hilfsbefehl: Cerbo-IP nachtraeglich aendern
cat > /usr/bin/foxpv-set-cerbo <<'EOF'
#!/bin/sh
# Aufruf: foxpv-set-cerbo 192.168.178.50
IP="$1"
echo "$IP" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$' || { echo "Aufruf: foxpv-set-cerbo <IP>"; exit 1; }
uci set firewall.fox_to_cerbo.dest_ip="$IP"
uci commit firewall
/etc/init.d/firewall reload
echo "Cerbo-IP ist jetzt $IP"
EOF
chmod 755 /usr/bin/foxpv-set-cerbo

CRON=/etc/crontabs/root
touch "$CRON"
sed -i '/foxpv-watchdog/d' "$CRON"
echo '*/5 * * * * /usr/bin/foxpv-watchdog.sh' >> "$CRON"
/etc/init.d/cron enable

# Eigene Dateien bei OpenWrt-Updates behalten
for f in /usr/bin/foxpv-watchdog.sh /usr/bin/foxpv-set-cerbo; do
	grep -qx "$f" /etc/sysupgrade.conf 2>/dev/null || echo "$f" >> /etc/sysupgrade.conf
done

# ----- Passwort & Abschluss --------------------------------------------------
printf '%s\n%s\n' "$ROUTER_PW" "$ROUTER_PW" | passwd root >/dev/null 2>&1 \
	|| fail "Passwort konnte nicht gesetzt werden."

uci commit
echo ""
echo ">> Fertig. Der Router startet jetzt neu (ca. 2 Minuten)."
echo ">> Danach erreichbar:"
echo "     per Kabel an der LAN-Buchse:  http://$LAN_IP  bzw. ssh root@$LAN_IP"
echo "     aus dem Hausnetz:             IP von 'foxpv-gw' in der FritzBox nachsehen"
echo ">> WLAN fuer die Wechselrichter:   $FOXPV_SSID"
sleep 3
reboot
