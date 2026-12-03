#!/bin/sh
# Removes the service (files incl. config.ini are kept) / Entfernt den Dienst (Dateien bleiben)
NAME=dbus-foxess-micro
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' /data/dbus-foxess-micro/config.ini 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }

# Stray instances: processes of the service that are NOT run by the service
# supervisor (manual start, left over from an earlier uninstall, ...). They
# keep the dbus name taken. Short --check / --dry-run runs are left alone.
# Verwaiste Instanzen: Prozesse des Dienstes ausserhalb der Dienstverwaltung.
kill_strays() {   # kill_strays [pid to keep]
	# pgrep -f sees the full command line (BusyBox ps cuts it to ~80 columns)
	strays=""
	for p in $(pgrep -f 'dbus-foxess-micro\.py' 2>/dev/null); do
		[ "$p" = "${1:-x}" ] && continue
		case "$(strings -n 1 "/proc/$p/cmdline" 2>/dev/null)" in
			*--check*|*--dry-run*|"") continue ;;
		esac
		strays="$strays $p"
	done
	strays=${strays# }
	[ -n "$strays" ] || return 0
	echo ">> $(m "Stopping stray instance(s) outside the service supervisor: pid" "Beende verwaiste Instanz(en) ausserhalb der Dienstverwaltung: pid") $strays"
	kill $strays 2>/dev/null || true
	sleep 3
	for p in $strays; do kill -0 "$p" 2>/dev/null && kill -9 "$p" 2>/dev/null; done
	return 0
}
svc -d "/service/$NAME" 2>/dev/null
svc -d "/service/$NAME/log" 2>/dev/null
rm -f "/service/$NAME"
sleep 2
kill_strays
[ -f /data/rc.local ] && sed -i -e "\#/service/$NAME#d" -e "\#/$NAME/gui-plugin.sh#d" /data/rc.local
[ -f "/data/$NAME/gui-plugin.sh" ] && sh "/data/$NAME/gui-plugin.sh" remove
echo ">> $(m "Service removed. Files are still in /data/$NAME (incl. config.ini)." "Dienst entfernt. Dateien liegen noch in /data/$NAME (inkl. config.ini).")"
