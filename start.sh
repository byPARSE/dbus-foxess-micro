#!/bin/sh
# Startet den Dienst und hebt einen dauerhaften Stopp (stop.sh) auf.
DIR=/data/dbus-foxess-micro
rm -f "$DIR/service/down"
[ -e /service/dbus-foxess-micro ] || ln -sfn "$DIR/service" /service/dbus-foxess-micro
sleep 1
svc -u /service/dbus-foxess-micro && echo ">> Dienst gestartet. Log: tail -F /var/log/dbus-foxess-micro/current | tai64nlocal"
