#!/bin/sh
# Restarts the service, e.g. after editing config.ini / Neustart, z. B. nach Aenderung der config.ini
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' /data/dbus-foxess-micro/config.ini 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }
svc -u /service/dbus-foxess-micro/log 2>/dev/null
svc -t /service/dbus-foxess-micro && echo ">> $(m "Service restarted" "Dienst neu gestartet")"
