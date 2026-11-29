#!/bin/sh
# Stoppt den Dienst DAUERHAFT (auch nach Neustart des Cerbo und nach update.sh).
DIR=/data/dbus-foxess-micro
touch "$DIR/service/down"
svc -d /service/dbus-foxess-micro 2>/dev/null
echo ">> Dienst gestoppt und bleibt aus. Wieder starten: $DIR/start.sh"
