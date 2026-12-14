#!/bin/sh
# =============================================================================
#  update.sh - update dbus-foxess-micro / dbus-foxess-micro aktualisieren
#
#    ./update.sh            latest stable version (branch "stable", default)
#    ./update.sh --develop  development state (branch "develop") - testing only!
#    ./update.sh v0.2.0     a specific release (e.g. downgrade)
#    ./update.sh -f         reinstall even if the version is the same
#    ./update.sh --start    start the service afterwards even if it was stopped
#
#  config.ini and cert/ are never touched. A backup is made first; if the new
#  version does not work, the old one is restored automatically.
#
#  The service state is kept: running -> restarted and verified; stopped
#  (svc -d or ./stop.sh) -> stays stopped, the new version is only verified
#  with a self-test (--check).
# =============================================================================

REPO="byPARSE/dbus-foxess-micro"
BRANCH="stable"
DIR=${FOX_DIR:-/data/dbus-foxess-micro}
BAK=${FOX_DIR:-/data/dbus-foxess-micro}.bak
NAME=dbus-foxess-micro
SVCDIR=${FOX_SERVICE_DIR:-/service/$NAME}   # test hook
TMP=/tmp/fox-update
LOG=${FOX_LOG:-/var/log/$NAME/current}
INSTALL=${FOX_INSTALL:-install.sh}   # Testhook
HEALTH_TIMEOUT=120  # seconds; the service waits 20 s for other drivers on start
STABLE_UPTIME=60    # a new process running this long without restart counts as healthy
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_CFG="${FOX_DIR:-/data/dbus-foxess-micro}/config.ini"
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' "$FOX_CFG" 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

# The script replaces itself during the update: continue from a copy in /tmp
# (removed again on exit).
[ "$FOX_UPDATE_COPY" = "1" ] && trap 'rm -f /tmp/fox-update.sh' EXIT
if [ "$FOX_UPDATE_COPY" != "1" ]; then
	cp "$0" /tmp/fox-update.sh && FOX_UPDATE_COPY=1 exec sh /tmp/fox-update.sh "$@"
	echo "ERROR: could not copy update.sh to /tmp" >&2
	exit 1
fi

say()  { echo ">> $*"; }
fail() { echo "$(m ERROR FEHLER): $*" >&2; rm -rf "$TMP"; exit 1; }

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
		-h|--help)  sed -n '3,16p' "$0"; exit 0 ;;
		*)          fail "$(m "unknown parameter" "unbekannter Parameter"): $arg" ;;
	esac
done

[ -d "$DIR" ] || fail "$(m "$DIR not found - install first (see README)." "$DIR nicht gefunden - erst installieren (siehe README).")"
OLD=$(cat "$DIR/version.txt" 2>/dev/null || echo "?")

# ----- Zustand des Dienstes: running | stopped | notinstalled ---------------
service_state() {
	[ -n "$FOX_STATE" ] && { echo "$FOX_STATE"; return; }          # Testhook
	[ -e "$SVCDIR" ] || { echo notinstalled; return; }
	[ -f "$DIR/service/down" ] && { echo stopped; return; }
	case "$(svstat "$SVCDIR" 2>/dev/null)" in
		*": up"*) echo running ;;
		*)        echo stopped ;;
	esac
}
STATE=$(service_state)

# svstat: "/service/x: up (pid 1234) 56 seconds" -> pid / uptime
svc_pid()    { svstat "$SVCDIR" 2>/dev/null | sed -n 's/.*: up (pid \([0-9]*\)).*/\1/p'; }
svc_uptime() { svstat "$SVCDIR" 2>/dev/null | sed -n 's/.*: up (pid [0-9]*) \([0-9]*\) seconds.*/\1/p'; }

[ "$START" = "1" ] && [ "$STATE" != "running" ] && say "$(m "Service is off ($STATE) - will be started after the update (--start)." "Dienst ist aus ($STATE) - wird wegen --start nach dem Update gestartet.")"

# ----- Zielversion bestimmen --------------------------------------------------
if [ -n "$TAG" ]; then
	URL="https://github.com/$REPO/archive/refs/tags/$TAG.tar.gz"
	NEW="${TAG#v}"
else
	URL="https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz"
	NEW=$(wget -qO- "https://raw.githubusercontent.com/$REPO/$BRANCH/version.txt" 2>/dev/null | sed -n '1{s/[[:space:]]//g;p;}')
	[ -n "$NEW" ] || fail "$(m "Cannot fetch latest version (internet? GitHub?)." "Neueste Version nicht abrufbar (Internet? GitHub?).")"
fi

if [ -n "$TAG" ]; then SRCLABEL="Release $TAG"; else SRCLABEL="$(m branch Branch) $BRANCH"; fi
say "$(m Installed Installiert): v$OLD   $(m Target Ziel): v$NEW ($SRCLABEL)"
[ -z "$TAG" ] && [ "$BRANCH" = "develop" ] && say "$(m "WARNING: develop is untested development code." "ACHTUNG: develop ist ungetesteter Entwicklungsstand.")"

if [ "$OLD" = "$NEW" ] && [ "$FORCE" != "1" ]; then
	say "$(m "Already up to date. (Use -f to reinstall anyway.)" "Bereits aktuell. (Mit -f trotzdem neu einspielen.)")"
	exit 0
fi

# ----- Herunterladen und pruefen ---------------------------------------------
rm -rf "$TMP" && mkdir -p "$TMP" || fail "$(m "cannot create" "kann nicht anlegen:") $TMP"
say "$(m Downloading Lade) $URL"
wget -qO "$TMP/fox.tgz" "$URL" || fail "$(m "Download failed." "Download fehlgeschlagen.")"
tar xzf "$TMP/fox.tgz" -C "$TMP" || fail "$(m "Archive is broken." "Archiv defekt.")"
SRC=$(ls -d "$TMP"/dbus-foxess-micro-* 2>/dev/null | head -n 1)
[ -f "$SRC/dbus-foxess-micro.py" ] && [ -f "$SRC/version.txt" ] || fail "$(m "Archive does not contain the service." "Archiv enthaelt den Dienst nicht.")"
GOT=$(sed -n '1{s/[[:space:]]//g;p;}' "$SRC/version.txt")
[ "$GOT" = "$NEW" ] || say "$(m "Note: archive contains" "Hinweis: Archiv enthaelt") v$GOT"
NEW="$GOT"

# ----- Sichern und einspielen ------------------------------------------------
# Restore in place: the directory itself stays, so a shell standing in it
# (cd /data/dbus-foxess-micro) keeps working.
restore_backup() {
	rm -rf "$DIR"/* "$DIR"/.[!.]* 2>/dev/null
	cp -a "$BAK/." "$DIR/" && rm -rf "$BAK"
}

# Options that are new in this version (compared to the sample of the old one)
new_options() {
	[ -f "$BAK/config.sample.ini" ] && [ -f "$DIR/config-diff.sh" ] || return 0
	NEWOPT=$(sh "$DIR/config-diff.sh" --raw "$DIR/config.sample.ini" "$BAK/config.sample.ini" 2>/dev/null)
	[ -n "$NEWOPT" ] || return 0
	say "$(m "New options in v$NEW (default value applies; set them in config.ini if needed, see config.sample.ini):" "Neue Optionen in v$NEW (es gilt der Standardwert; bei Bedarf in config.ini setzen, siehe config.sample.ini):")"
	echo "$NEWOPT" | sed 's/^/     /'
}

say "$(m "Backing up current version to" "Sichere aktuelle Version nach") $BAK"
rm -rf "$BAK"
cp -a "$DIR" "$BAK" || fail "$(m "Backup failed - nothing changed." "Sicherung fehlgeschlagen - nichts geaendert.")"

say "$(m "Installing v$NEW (config.ini and cert/ are kept)" "Spiele v$NEW ein (config.ini und cert/ bleiben erhalten)")"
rm -f "$SRC/config.ini"; rm -rf "$SRC/cert"           # niemals ueberschreiben
cp -r "$SRC/." "$DIR/" || {
	restore_backup
	fail "$(m "Copy failed - old version restored." "Kopieren fehlgeschlagen - alte Version wiederhergestellt.")"
}
# ----- Dienst war aus: nur einspielen und per Selbsttest pruefen -------------
if [ "$STATE" != "running" ] && [ "$START" != "1" ]; then
	chmod 755 "$DIR"/*.sh "$DIR/$NAME.py" "$DIR/service/run" "$DIR/service/log/run" 2>/dev/null
	[ "$STATE" = "stopped" ] && sh "$DIR/$INSTALL" --no-start >/dev/null 2>&1
	if CHECK=$(python3 "$DIR/$NAME.py" --check 2>&1); then
		say "$CHECK"
		new_options
		say "$(m "Update successful (v$OLD -> v$NEW). Service stays OFF ($STATE)." "Update erfolgreich (v$OLD -> v$NEW). Dienst bleibt AUS ($STATE).")"
		[ "$STATE" = "stopped" ] && say "$(m "Start with" "Starten mit"): sh $DIR/start.sh"
		rm -rf "$TMP"
		exit 0
	fi
	echo "$(m "ERROR: self-test of v$NEW failed:" "FEHLER: Selbsttest von v$NEW fehlgeschlagen:")" >&2
	echo "$CHECK" >&2
	say "$(m "Rolling back to" "Rolle zurueck auf") v$OLD"
	restore_backup
	rm -rf "$TMP"
	say "$(m "v$OLD restored. Service stays OFF." "v$OLD wiederhergestellt. Dienst bleibt AUS.")"
	exit 1
fi

[ "$START" = "1" ] && rm -f "$DIR/service/down"
PID_BEFORE=$(svc_pid)
svc -u "$SVCDIR/log" 2>/dev/null   # make sure the log is written
sh "$DIR/$INSTALL" >/dev/null 2>&1

# ----- Funktionstest ---------------------------------------------------------
# healthy if the log shows the new version's ready line, or - should the log not
# be written - if a NEW process has been running stably for STABLE_UPTIME seconds
healthy() {
	log_ready && return 0
	[ -n "$FOX_STATE" ] && return 1                               # test hook: no svstat
	pid=$(svc_pid); up=$(svc_uptime)
	[ -n "$pid" ] && [ "$pid" != "$PID_BEFORE" ] && [ "${up:-0}" -ge "$STABLE_UPTIME" ] || return 1
	say "$(m "Note: no log output - process runs stably (pid $pid, $up s)." "Hinweis: keine Log-Ausgabe - Prozess laeuft stabil (pid $pid, $up s).")"
	return 0
}

log_ready() {
	# log lines since the last start of the new version
	awk -v b="Start $NAME v$NEW " 'index($0,b){buf=""; seen=1} seen{buf=buf $0 "\n"} END{printf "%s", buf}' "$LOG" 2>/dev/null \
		| grep -qE "===== Ready|Listening on|Lausche auf"
}

say "$(m "Waiting for v$NEW to start (up to ${HEALTH_TIMEOUT} s) ..." "Warte auf den Start von v$NEW (bis ${HEALTH_TIMEOUT} s) ...")"
i=0
while [ $i -lt $HEALTH_TIMEOUT ]; do
	if healthy; then
		say "$(m "v$NEW is running. Update successful (v$OLD -> v$NEW)." "v$NEW laeuft. Update erfolgreich (v$OLD -> v$NEW).")"
		say "$(m "Remote Console: reload the page in the browser to see new GUI pages." "Remote Console: Seite im Browser neu laden, sonst fehlen neue Anzeigen.")"
		new_options
		say "$(m "Backup of the old version" "Sicherung der alten Version"): $BAK"
		rm -rf "$TMP"
		exit 0
	fi
	sleep 5; i=$((i + 5))
done

# ----- Rollback --------------------------------------------------------------
echo "$(m "ERROR: v$NEW does not start cleanly. Last log lines:" "FEHLER: v$NEW startet nicht sauber. Letzte Logzeilen:")" >&2
tail -n 15 "$LOG" 2>/dev/null | (tai64nlocal 2>/dev/null || cat) >&2
say "$(m "Rolling back to" "Rolle zurueck auf") v$OLD"
restore_backup
sh "$DIR/$INSTALL" >/dev/null 2>&1
rm -rf "$TMP"
say "$(m "v$OLD restored." "v$OLD wiederhergestellt.")"
exit 1
