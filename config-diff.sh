#!/bin/sh
# Shows options from config.sample.ini that are not set in config.ini.
# Zeigt Optionen aus config.sample.ini, die in config.ini nicht gesetzt sind.
#
#   ./config-diff.sh               human readable / lesbar
#   ./config-diff.sh --raw A B     options in file A missing in file B, one "[SECTION] key" per line
#
# Every option counts, also commented ones (";key=..."): an option you have
# commented out is known to you and not reported. All [INVERTERx] sections
# are compared as one [INVERTER] section.
DIR="$(cd "$(dirname "$0")" && pwd)"
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' "$DIR/config.ini" 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }

missing() {   # missing <A> <B>: keys of A not in B
	awk '
	function sect(line,  s) { s = line; sub(/^[;#]?[[:space:]]*\[/, "", s); sub(/\].*/, "", s)
		s = toupper(s); if (s ~ /^INVERTER/) s = "INVERTER"; return s }
	FNR == 1 { s = "" }
	/^[;#]?[[:space:]]*\[[A-Za-z0-9_]+\]/ { s = sect($0); next }
	s != "" && /^[;#]?[[:space:]]*[A-Za-z_][A-Za-z0-9_]*[[:space:]]*=/ {
		k = $0; sub(/^[;#]?[[:space:]]*/, "", k); sub(/[[:space:]]*=.*/, "", k)
		key = "[" s "] " tolower(k)
		if (NR == FNR) { if (!(key in a)) { a[key] = 1; order[++n] = key } } else b[key] = 1
	}
	END { for (i = 1; i <= n; i++) if (!(order[i] in b)) print order[i] }
	' "$1" "$2"
}

if [ "$1" = "--raw" ]; then
	[ -f "$2" ] && [ -f "$3" ] || { echo "usage: $0 --raw <A> <B>" >&2; exit 2; }
	missing "$2" "$3"
	exit 0
fi

[ -f "$DIR/config.ini" ] || { echo "$(m "No config.ini yet - copy config.sample.ini." "Noch keine config.ini - config.sample.ini kopieren.")" >&2; exit 1; }
LIST=$(missing "$DIR/config.sample.ini" "$DIR/config.ini")
if [ -z "$LIST" ]; then
	echo ">> $(m "config.ini contains all options of config.sample.ini." "config.ini enthaelt alle Optionen aus config.sample.ini.")"
else
	echo ">> $(m "Options not set in config.ini (their default value applies, see config.sample.ini):" "In config.ini nicht gesetzte Optionen (es gilt der Standardwert, siehe config.sample.ini):")"
	echo "$LIST" | sed 's/^/   /'
fi
