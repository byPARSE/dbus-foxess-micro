#!/bin/sh
# Installs/updates dbus-foxess-micro on Venus OS (Cerbo GX / Ekrano GX).
# Installiert/aktualisiert dbus-foxess-micro auf Venus OS.
#
#   ./install.sh             install and (re)start / installieren und (neu) starten
#   ./install.sh --no-start  set up files and autostart only, do NOT start
set -e
DIR=/data/dbus-foxess-micro
NAME=dbus-foxess-micro
HERE="$(cd "$(dirname "$0")" && pwd)"
NOSTART=0
[ "$1" = "--no-start" ] && NOSTART=1
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' /data/dbus-foxess-micro/config.ini 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }

if [ "$HERE" != "$DIR" ]; then
	echo "$(m "Please extract to $DIR and run it there (currently: $HERE)." "Bitte nach $DIR entpacken und dort ausfuehren (aktuell: $HERE).")" >&2
	exit 1
fi

chmod 755 "$DIR/$NAME.py" "$DIR/service/run" "$DIR/service/log/run" "$DIR"/*.sh

if [ ! -f "$DIR/config.ini" ]; then
	cp "$DIR/config.sample.ini" "$DIR/config.ini"
	echo ">> $(m "config.ini created - please add your inverters:" "config.ini angelegt - bitte Wechselrichter eintragen:") nano $DIR/config.ini"
fi

command -v openssl >/dev/null 2>&1 || echo "$(m "WARNING: openssl not found - certificate cannot be created." "WARNUNG: openssl nicht gefunden - Zertifikat kann nicht erzeugt werden.")" >&2

# Autostart on every boot (survives firmware updates, /data is kept).
# If service/down exists (./stop.sh) the service still stays off.
RC=/data/rc.local
LINE="ln -sfn $DIR/service /service/$NAME"
[ -f "$RC" ] || printf '#!/bin/sh\n' > "$RC"
grep -qxF "$LINE" "$RC" || echo "$LINE" >> "$RC"
chmod 755 "$RC"

echo ">> $(m "Version" "Version") $(cat "$DIR/version.txt") $(m "installed." "installiert.")"
if [ "$NOSTART" = "1" ]; then
	echo ">> $(m "Service was NOT started (--no-start)." "Dienst wurde NICHT gestartet (--no-start).")"
elif [ -f "$DIR/service/down" ]; then
	ln -sfn "$DIR/service" "/service/$NAME"
	echo ">> $(m "Service is permanently stopped (service/down) - start with:" "Dienst ist dauerhaft gestoppt (service/down) - starten mit:") $DIR/start.sh"
else
	ln -sfn "$DIR/service" "/service/$NAME"
	sleep 2
	svc -u "/service/$NAME/log" 2>/dev/null || true   # log first: without it the service would block
	svc -u "/service/$NAME" 2>/dev/null || true
	svc -t "/service/$NAME" 2>/dev/null || true
	echo ">> $(m "Service is running. View log:" "Dienst laeuft. Log ansehen:") tail -F /var/log/$NAME/current | tai64nlocal"
fi
echo ">> $(m "Latest stable version on GitHub:" "Neueste stabile Version auf GitHub:") $(wget -qO- https://raw.githubusercontent.com/byPARSE/dbus-foxess-micro/stable/version.txt 2>/dev/null || m "(not available)" "(nicht abrufbar)")"
