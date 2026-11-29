#!/bin/sh
# Installs/updates dbus-foxess-micro on Venus OS (Cerbo GX / Ekrano GX).
#
#   ./install.sh             installieren und (neu) starten
#   ./install.sh --no-start  nur Dateien/Autostart einrichten, Dienst NICHT starten
set -e
DIR=/data/dbus-foxess-micro
NAME=dbus-foxess-micro
HERE="$(cd "$(dirname "$0")" && pwd)"
NOSTART=0
[ "$1" = "--no-start" ] && NOSTART=1

if [ "$HERE" != "$DIR" ]; then
	echo "Bitte nach $DIR entpacken und dort ausfuehren (aktuell: $HERE)." >&2
	exit 1
fi

chmod 755 "$DIR/$NAME.py" "$DIR/service/run" "$DIR/service/log/run" "$DIR"/*.sh

if [ ! -f "$DIR/config.ini" ]; then
	cp "$DIR/config.sample.ini" "$DIR/config.ini"
	echo ">> config.ini angelegt - bitte Wechselrichter eintragen: nano $DIR/config.ini"
fi

command -v openssl >/dev/null 2>&1 || echo "WARNUNG: openssl nicht gefunden - Zertifikat kann nicht erzeugt werden." >&2

# Start bei jedem Boot (ueberlebt Firmware-Updates, da /data erhalten bleibt).
# Liegt service/down vor (./stop.sh), bleibt der Dienst trotzdem aus.
RC=/data/rc.local
LINE="ln -sfn $DIR/service /service/$NAME"
[ -f "$RC" ] || printf '#!/bin/sh\n' > "$RC"
grep -qxF "$LINE" "$RC" || echo "$LINE" >> "$RC"
chmod 755 "$RC"

echo ">> Version $(cat "$DIR/version.txt") installiert."
if [ "$NOSTART" = "1" ]; then
	echo ">> Dienst wurde NICHT gestartet (--no-start)."
elif [ -f "$DIR/service/down" ]; then
	ln -sfn "$DIR/service" "/service/$NAME"
	echo ">> Dienst ist dauerhaft gestoppt (service/down) - starten mit: $DIR/start.sh"
else
	ln -sfn "$DIR/service" "/service/$NAME"
	sleep 2
	svc -u "/service/$NAME" 2>/dev/null || true
	svc -t "/service/$NAME" 2>/dev/null || true
	echo ">> Dienst laeuft. Log ansehen: tail -F /var/log/$NAME/current | tai64nlocal"
fi
echo ">> Neueste stabile Version auf GitHub: $(wget -qO- https://raw.githubusercontent.com/byPARSE/dbus-foxess-micro/stable/version.txt 2>/dev/null || echo "(nicht abrufbar)")"
