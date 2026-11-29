#!/bin/sh
# Removes the service (files incl. config.ini are kept) / Entfernt den Dienst (Dateien bleiben)
NAME=dbus-foxess-micro
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' /data/dbus-foxess-micro/config.ini 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }
svc -d "/service/$NAME" 2>/dev/null
svc -d "/service/$NAME/log" 2>/dev/null
rm -f "/service/$NAME"
[ -f /data/rc.local ] && sed -i "\#/service/$NAME#d" /data/rc.local
echo ">> $(m "Service removed. Files are still in /data/$NAME (incl. config.ini)." "Dienst entfernt. Dateien liegen noch in /data/$NAME (inkl. config.ini).")"
