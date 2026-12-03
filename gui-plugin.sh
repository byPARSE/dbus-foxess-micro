#!/bin/sh
# GUI plugin "PV strings" for gui-v2 (Venus OS 3.70+): shows the values of each
# PV input under Settings -> Devices -> <inverter> -> PV strings.
# GUI-Plugin "PV strings": zeigt die Werte jedes PV-Eingangs unter
# Einstellungen -> Geraete -> <Wechselrichter> -> PV strings.
#
#   sh gui-plugin.sh          enable the plugin that fits this Venus OS (also run at boot)
#   sh gui-plugin.sh off      remove it and keep it off (also after reboot and updates)
#   sh gui-plugin.sh on       enable it again
#   sh gui-plugin.sh status   show what is installed
#
# gui-v2 changed its plugin API: Venus OS 3.70-3.8x needs FoxEssMicroV1,
# 3.90+ needs FoxEssMicro. Exactly one of them is enabled, chosen from
# /opt/victronenergy/version, so after a firmware update the next boot switches.
DIR=${FOX_DIR:-/data/dbus-foxess-micro}               # Testhook
APPS=${FOX_APPS:-/data/apps}                       # Testhook
VERSION_FILE=${FOX_VENUS_VERSION:-/opt/victronenergy/version}   # Testhook
OFF="$DIR/gui-v2/off"
PLUGINS="FoxEssMicroV1 FoxEssMicro"
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' "$DIR/config.ini" 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }

# Venus OS version as a number: v3.86 -> 386, v3.90~15 -> 390
venus_version() {
	sed -n '1s/^v\{0,1\}\([0-9][0-9]*\)\.\([0-9][0-9]\).*/\1\2/p' "$VERSION_FILE" 2>/dev/null
}

# Plugin for this Venus OS, empty if it has no gui-v2 plugin support
wanted() {
	v=$(venus_version)
	[ -n "$v" ] || return 0
	if [ "$v" -ge 390 ]; then echo FoxEssMicro
	elif [ "$v" -ge 370 ]; then echo FoxEssMicroV1
	fi
}

remove_all() {
	for p in $PLUGINS; do
		rm -f "$APPS/enabled/$p"
		rm -rf "$APPS/available/$p"
	done
}

enable() {
	w=$(wanted)
	if [ -z "$w" ]; then
		remove_all
		echo ">> $(m "GUI plugin: needs Venus OS 3.70 or newer (found:" "GUI-Plugin: braucht Venus OS 3.70 oder neuer (gefunden:") $(head -n 1 "$VERSION_FILE" 2>/dev/null || echo ?))"
		return 0
	fi
	if [ ! -f "$DIR/gui-v2/$w.json" ]; then
		echo "$(m "GUI plugin: file missing:" "GUI-Plugin: Datei fehlt:") $DIR/gui-v2/$w.json" >&2
		return 1
	fi
	for p in $PLUGINS; do
		[ "$p" = "$w" ] && continue
		rm -f "$APPS/enabled/$p"
		rm -rf "$APPS/available/$p"
	done
	mkdir -p "$APPS/available/$w/gui-v2" "$APPS/enabled"
	# copy only when changed: gui-v2 reloads its plugins on every change
	if [ "$(sha256sum < "$DIR/gui-v2/$w.json")" != "$( { sha256sum < "$APPS/available/$w/gui-v2/$w.json"; } 2>/dev/null)" ]; then
		cp "$DIR/gui-v2/$w.json" "$APPS/available/$w/gui-v2/$w.json.tmp" &&
			mv "$APPS/available/$w/gui-v2/$w.json.tmp" "$APPS/available/$w/gui-v2/$w.json"
	fi
	[ "$(readlink "$APPS/enabled/$w" 2>/dev/null)" = "$APPS/available/$w" ] ||
		ln -sfn "$APPS/available/$w" "$APPS/enabled/$w"
	echo ">> $(m "GUI plugin $w enabled: Settings -> Devices -> <inverter> -> PV strings" "GUI-Plugin $w aktiv: Einstellungen -> Geraete -> <Wechselrichter> -> PV strings")"
}

case "${1:-boot}" in
	boot|"")
		if [ -f "$OFF" ]; then remove_all; exit 0; fi
		enable ;;
	on)
		rm -f "$OFF"
		enable ;;
	off)
		mkdir -p "$DIR/gui-v2" && touch "$OFF"
		remove_all
		echo ">> $(m "GUI plugin removed and kept off. Enable again with:" "GUI-Plugin entfernt und bleibt aus. Wieder einschalten mit:") sh $DIR/gui-plugin.sh on" ;;
	remove)   # used by uninstall.sh: remove, but do not remember "off"
		remove_all ;;
	status)
		echo "Venus OS: $(head -n 1 "$VERSION_FILE" 2>/dev/null || echo ?) -> $(m "plugin" "Plugin"): $(wanted || true)"
		[ -f "$OFF" ] && echo "$(m "switched off (gui-plugin.sh off)" "ausgeschaltet (gui-plugin.sh off)")"
		for p in $PLUGINS; do
			[ -e "$APPS/enabled/$p" ] && echo "$(m "enabled:" "aktiv:") $APPS/enabled/$p -> $(readlink "$APPS/enabled/$p")"
		done
		exit 0 ;;
	-h|--help)
		sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//' ;;
	*)
		echo "$(m "Unknown option:" "Unbekannte Option:") $1 (on|off|status)" >&2
		exit 2 ;;
esac
