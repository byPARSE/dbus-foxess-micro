#!/bin/sh
# =============================================================================
#  update.sh - dbus-foxess-micro auf die neueste stabile Version bringen
#
#    ./update.sh            neueste stabile Version (Branch "stable", Standard)
#    ./update.sh --develop  Entwicklungsstand (Branch "develop") - nur zum Testen!
#    ./update.sh v0.2.0     eine bestimmte freigegebene Version (z. B. Downgrade)
#    ./update.sh -f         auch dann neu einspielen, wenn die Version gleich ist
#    ./update.sh --start    nach dem Update starten, auch wenn er vorher aus war
#
#  config.ini und cert/ bleiben unangetastet. Vor dem Update wird gesichert;
#  funktioniert die neue Version nicht, wird automatisch zurueckgerollt.
#
#  Der Zustand des Dienstes bleibt erhalten: lief er, laeuft er danach wieder;
#  war er gestoppt (svc -d oder ./stop.sh), bleibt er aus - die neue Version
#  wird dann nur per Selbsttest geprueft, ohne zu starten.
# =============================================================================

REPO="byPARSE/dbus-foxess-micro"
BRANCH="stable"
DIR=${FOX_DIR:-/data/dbus-foxess-micro}
BAK=${FOX_DIR:-/data/dbus-foxess-micro}.bak
NAME=dbus-foxess-micro
TMP=/tmp/fox-update
LOG=${FOX_LOG:-/var/log/$NAME/current}
INSTALL=${FOX_INSTALL:-install.sh}   # Testhook
HEALTH_TIMEOUT=90   # Sekunden; der Dienst wartet beim Start 20 s auf andere Treiber

# Das Skript ersetzt sich gleich selbst: von einer Kopie in /tmp weiterlaufen.
if [ "$FOX_UPDATE_COPY" != "1" ]; then
	cp "$0" /tmp/fox-update.sh && FOX_UPDATE_COPY=1 exec sh /tmp/fox-update.sh "$@"
	echo "FEHLER: konnte update.sh nicht nach /tmp kopieren" >&2
	exit 1
fi

say()  { echo ">> $*"; }
fail() { echo "FEHLER: $*" >&2; rm -rf "$TMP"; exit 1; }

FORCE=0
START=0
TAG=""
for arg in "$@"; do
	case "$arg" in
		-f|--force)   FORCE=1 ;;
		-d|--develop) BRANCH="develop" ;;
		-s|--stable)  BRANCH="stable" ;;
		v[0-9]*)    TAG="$arg" ;;
		--start)      START=1 ;;
		-h|--help)  sed -n '3,17p' "$0"; exit 0 ;;
		*)          fail "unbekannter Parameter: $arg" ;;
	esac
done

[ -d "$DIR" ] || fail "$DIR nicht gefunden - erst installieren (siehe README)."
OLD=$(cat "$DIR/version.txt" 2>/dev/null || echo "unbekannt")

# ----- Zustand des Dienstes: running | stopped | notinstalled ---------------
service_state() {
	[ -n "$FOX_STATE" ] && { echo "$FOX_STATE"; return; }          # Testhook
	[ -e "/service/$NAME" ] || { echo notinstalled; return; }
	[ -f "$DIR/service/down" ] && { echo stopped; return; }
	case "$(svstat "/service/$NAME" 2>/dev/null)" in
		*": up"*) echo running ;;
		*)        echo stopped ;;
	esac
}
STATE=$(service_state)
[ "$START" = "1" ] && [ "$STATE" != "running" ] && say "Dienst ist aus ($STATE) - wird wegen --start nach dem Update gestartet."

# ----- Zielversion bestimmen --------------------------------------------------
if [ -n "$TAG" ]; then
	URL="https://github.com/$REPO/archive/refs/tags/$TAG.tar.gz"
	NEW="${TAG#v}"
else
	URL="https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz"
	NEW=$(wget -qO- "https://raw.githubusercontent.com/$REPO/$BRANCH/version.txt" 2>/dev/null | tr -d ' \r\n')
	[ -n "$NEW" ] || fail "Neueste Version nicht abrufbar (Internet? GitHub?)."
fi

if [ -n "$TAG" ]; then SRCLABEL="Release $TAG"; else SRCLABEL="Branch $BRANCH"; fi
say "Installiert: v$OLD   Ziel: v$NEW ($SRCLABEL)"
[ -z "$TAG" ] && [ "$BRANCH" = "develop" ] && say "ACHTUNG: develop ist ungetesteter Entwicklungsstand."

if [ "$OLD" = "$NEW" ] && [ "$FORCE" != "1" ]; then
	say "Bereits aktuell. (Mit -f trotzdem neu einspielen.)"
	exit 0
fi

# ----- Herunterladen und pruefen ---------------------------------------------
rm -rf "$TMP" && mkdir -p "$TMP" || fail "kann $TMP nicht anlegen"
say "Lade $URL"
wget -qO "$TMP/fox.tgz" "$URL" || fail "Download fehlgeschlagen."
tar xzf "$TMP/fox.tgz" -C "$TMP" || fail "Archiv defekt."
SRC=$(ls -d "$TMP"/dbus-foxess-micro-* 2>/dev/null | head -1)
[ -f "$SRC/dbus-foxess-micro.py" ] && [ -f "$SRC/version.txt" ] || fail "Archiv enthaelt den Dienst nicht."
GOT=$(tr -d ' \r\n' < "$SRC/version.txt")
[ "$GOT" = "$NEW" ] || say "Hinweis: Archiv enthaelt v$GOT"
NEW="$GOT"

# ----- Sichern und einspielen ------------------------------------------------
say "Sichere aktuelle Version nach $BAK"
rm -rf "$BAK"
cp -a "$DIR" "$BAK" || fail "Sicherung fehlgeschlagen - nichts geaendert."

say "Spiele v$NEW ein (config.ini und cert/ bleiben erhalten)"
rm -f "$SRC/config.ini"; rm -rf "$SRC/cert"           # niemals ueberschreiben
cp -r "$SRC/." "$DIR/" || {
	rm -rf "$DIR"; mv "$BAK" "$DIR"
	fail "Kopieren fehlgeschlagen - alte Version wiederhergestellt."
}
# ----- Dienst war aus: nur einspielen und per Selbsttest pruefen -------------
if [ "$STATE" != "running" ] && [ "$START" != "1" ]; then
	chmod 755 "$DIR"/*.sh "$DIR/$NAME.py" "$DIR/service/run" "$DIR/service/log/run" 2>/dev/null
	[ "$STATE" = "stopped" ] && sh "$DIR/$INSTALL" --no-start >/dev/null 2>&1
	if CHECK=$(python3 "$DIR/$NAME.py" --check 2>&1); then
		say "$CHECK"
		say "Update erfolgreich (v$OLD -> v$NEW). Dienst bleibt AUS ($STATE)."
		[ "$STATE" = "stopped" ] && say "Starten mit: $DIR/start.sh"
		rm -rf "$TMP"
		exit 0
	fi
	echo "FEHLER: Selbsttest von v$NEW fehlgeschlagen:" >&2
	echo "$CHECK" >&2
	say "Rolle zurueck auf v$OLD"
	rm -rf "$DIR" && mv "$BAK" "$DIR"
	rm -rf "$TMP"
	say "v$OLD wiederhergestellt. Dienst bleibt AUS."
	exit 1
fi

[ "$START" = "1" ] && rm -f "$DIR/service/down"
sh "$DIR/$INSTALL" >/dev/null 2>&1

# ----- Funktionstest ---------------------------------------------------------
healthy() {
	# Logzeilen ab dem letzten Start der neuen Version
	awk -v b="Start $NAME v$NEW " 'index($0,b){buf=""; seen=1} seen{buf=buf $0 "\n"} END{printf "%s", buf}' "$LOG" 2>/dev/null \
		| grep -q "Lausche auf"
}

say "Warte auf den Start von v$NEW (bis ${HEALTH_TIMEOUT} s) ..."
i=0
while [ $i -lt $HEALTH_TIMEOUT ]; do
	if healthy; then
		say "v$NEW laeuft. Update erfolgreich (v$OLD -> v$NEW)."
		say "Sicherung der alten Version: $BAK"
		rm -rf "$TMP"
		exit 0
	fi
	sleep 5; i=$((i + 5))
done

# ----- Rollback --------------------------------------------------------------
echo "FEHLER: v$NEW startet nicht sauber. Letzte Logzeilen:" >&2
tail -n 15 "$LOG" 2>/dev/null | (tai64nlocal 2>/dev/null || cat) >&2
say "Rolle zurueck auf v$OLD"
rm -rf "$DIR" && mv "$BAK" "$DIR"
sh "$DIR/$INSTALL" >/dev/null 2>&1
rm -rf "$TMP"
say "v$OLD wiederhergestellt."
exit 1
