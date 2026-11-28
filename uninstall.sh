#!/bin/sh
NAME=dbus-foxess-micro
svc -d "/service/$NAME" 2>/dev/null
svc -d "/service/$NAME/log" 2>/dev/null
rm -f "/service/$NAME"
[ -f /data/rc.local ] && sed -i "\#/service/$NAME#d" /data/rc.local
echo ">> Dienst entfernt. Dateien liegen noch in /data/$NAME (inkl. config.ini)."
