#!/bin/sh
# Starts the service and lifts a permanent stop (stop.sh).
# Startet den Dienst und hebt einen dauerhaften Stopp (stop.sh) auf.
DIR=/data/dbus-foxess-micro
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' /data/dbus-foxess-micro/config.ini 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }
rm -f "$DIR/service/down"
[ -e /service/dbus-foxess-micro ] || ln -sfn "$DIR/service" /service/dbus-foxess-micro
sleep 1
svc -u /service/dbus-foxess-micro/log 2>/dev/null
svc -u /service/dbus-foxess-micro && echo ">> $(m "Service started. Log:" "Dienst gestartet. Log:") tail -F /var/log/dbus-foxess-micro/current | tai64nlocal"
