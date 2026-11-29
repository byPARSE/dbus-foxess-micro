#!/bin/sh
# Installs/updates dbus-foxess-micro on Venus OS (Cerbo GX / Ekrano GX).
set -e
DIR=/data/dbus-foxess-micro
NAME=dbus-foxess-micro
HERE="$(cd "$(dirname "$0")" && pwd)"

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

# Start bei jedem Boot (ueberlebt Firmware-Updates, da /data erhalten bleibt)
RC=/data/rc.local
LINE="ln -sfn $DIR/service /service/$NAME"
[ -f "$RC" ] || printf '#!/bin/sh\n' > "$RC"
grep -qxF "$LINE" "$RC" || echo "$LINE" >> "$RC"
chmod 755 "$RC"

ln -sfn "$DIR/service" "/service/$NAME"
sleep 2
svc -t "/service/$NAME" 2>/dev/null || true
echo ">> Version $(cat "$DIR/version.txt") installiert."
echo ">> Neueste Version auf GitHub: $(wget -qO- https://raw.githubusercontent.com/byPARSE/dbus-foxess-micro/stable/version.txt 2>/dev/null || echo "(nicht abrufbar)")"
echo ">> Log ansehen: tail -F /var/log/$NAME/current | tai64nlocal"
