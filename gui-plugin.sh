#!/bin/sh
# GUI plugin "PV strings" for gui-v2 (Venus OS 3.70+): shows the values of each
# PV input under Settings -> Devices -> <inverter> -> PV strings.
# GUI-Plugin "PV-Strings": zeigt die Werte jedes PV-Eingangs unter
# Einstellungen -> Geraete -> <Wechselrichter> -> PV-Strings.
#
#   sh gui-plugin.sh          enable the plugin that fits this Venus OS (also run at boot)
#   sh gui-plugin.sh off      remove it and keep it off (also after reboot and updates)
#   sh gui-plugin.sh on       enable it again
#   sh gui-plugin.sh status   show what is installed
#
# The plugin "FoxESS" also has the page Settings -> Integrations -> UI plugins ->
# FoxESS (software update). gui-v2 changed its plugin API: Venus OS 3.70-3.8x
# needs variant v1, 3.90+ variant v2 (gui-v2/v1, gui-v2/v2). The variant is chosen
# from /opt/victronenergy/version, so after a firmware update the next boot switches.
DIR=${FOX_DIR:-/data/dbus-foxess-micro}               # Testhook
APPS=${FOX_APPS:-/data/apps}                       # Testhook
VERSION_FILE=${FOX_VENUS_VERSION:-/opt/victronenergy/version}   # Testhook
OFF="$DIR/gui-v2/off"
NAME=FoxESS
OLD_NAMES="FoxEssMicroV1 FoxEssMicro"   # names up to v0.7.1
# Language for messages: [GLOBAL] language=en|de in config.ini (default en)
FOX_L=$(sed -n 's/^[[:space:]]*language[[:space:]]*=[[:space:]]*\([a-zA-Z]*\).*/\1/p' "$DIR/config.ini" 2>/dev/null | head -n 1)
[ -n "$FOXESS_LANG" ] && FOX_L="$FOXESS_LANG"
[ "$FOX_L" = "de" ] || FOX_L=en
m() { if [ "$FOX_L" = "de" ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }

# Venus OS version as a number: v3.86 -> 386, v3.90~15 -> 390
venus_version() {
	sed -n '1s/^v\{0,1\}\([0-9][0-9]*\)\.\([0-9][0-9]\).*/\1\2/p' "$VERSION_FILE" 2>/dev/null
}

# Plugin variant for this Venus OS, empty if it has no gui-v2 plugin support
wanted() {
	v=$(venus_version)
	[ -n "$v" ] || return 0
	if [ "$v" -ge 390 ]; then echo v2
	elif [ "$v" -ge 370 ]; then echo v1
	fi
}

remove_old() {
	for p in $OLD_NAMES; do
		rm -f "$APPS/enabled/$p"
		rm -rf "$APPS/available/$p"
	done
}

remove_all() {
	remove_old
	rm -f "$APPS/enabled/$NAME"
	rm -rf "$APPS/available/$NAME"
}

enable() {
	w=$(wanted)
	if [ -z "$w" ]; then
		remove_all
		echo ">> $(m "GUI plugin: needs Venus OS 3.70 or newer (found:" "GUI-Plugin: braucht Venus OS 3.70 oder neuer (gefunden:") $(head -n 1 "$VERSION_FILE" 2>/dev/null || echo ?))"
		return 0
	fi
	src="$DIR/gui-v2/$w/$NAME.json"
	dst="$APPS/available/$NAME/gui-v2/$NAME.json"
	if [ ! -f "$src" ]; then
		echo "$(m "GUI plugin: file missing:" "GUI-Plugin: Datei fehlt:") $src" >&2
		return 1
	fi
	remove_old
	mkdir -p "$APPS/available/$NAME/gui-v2" "$APPS/enabled"
	# copy only when changed: gui-v2 reloads its plugins on every change
	if [ "$(sha256sum < "$src")" != "$( { sha256sum < "$dst"; } 2>/dev/null)" ]; then
		cp "$src" "$dst.tmp" && mv "$dst.tmp" "$dst"
	fi
	[ "$(readlink "$APPS/enabled/$NAME" 2>/dev/null)" = "$APPS/available/$NAME" ] ||
		ln -sfn "$APPS/available/$NAME" "$APPS/enabled/$NAME"
	echo ">> $(m "GUI plugin $NAME ($w) enabled: Settings -> Devices -> <inverter> -> PV strings, Settings -> Integrations -> UI plugins -> FoxESS" "GUI-Plugin $NAME ($w) aktiv: Einstellungen -> Geraete -> <Wechselrichter> -> PV-Strings, Einstellungen -> Integrationen -> UI-Plugins -> FoxESS")"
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
		echo "Venus OS: $(head -n 1 "$VERSION_FILE" 2>/dev/null || echo ?) -> $(m "plugin" "Plugin"): $NAME $(wanted || true)"
		[ -f "$OFF" ] && echo "$(m "switched off (gui-plugin.sh off)" "ausgeschaltet (gui-plugin.sh off)")"
		for p in $NAME $OLD_NAMES; do
			[ -e "$APPS/enabled/$p" ] && echo "$(m "enabled:" "aktiv:") $APPS/enabled/$p -> $(readlink "$APPS/enabled/$p")"
		done
		exit 0 ;;
	-h|--help)
		sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//' ;;
	*)
		echo "$(m "Unknown option:" "Unbekannte Option:") $1 (on|off|status)" >&2
		exit 2 ;;
esac
