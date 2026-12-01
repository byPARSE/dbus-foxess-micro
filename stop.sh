#!/bin/sh
# Stops the service PERMANENTLY (also after a reboot and after update.sh).
# Stoppt den Dienst DAUERHAFT (auch nach Neustart und nach update.sh).
DIR=/data/dbus-foxess-micro
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' /data/dbus-foxess-micro/config.ini 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }
touch "$DIR/service/down"
svc -d /service/dbus-foxess-micro 2>/dev/null
echo ">> $(m "Service stopped and stays off. Start again:" "Dienst gestoppt und bleibt aus. Wieder starten:") sh $DIR/start.sh"
