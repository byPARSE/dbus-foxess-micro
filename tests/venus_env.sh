#!/bin/sh
# Builds a shell environment that mimics Venus OS for testing the scripts:
# only the BusyBox applets of a real Ekrano GX (tests/venus-busybox-applets.txt)
# plus the Venus tools the scripts rely on (python3, openssl, wget).
#
#   sh tests/venus_env.sh <dir>           -> creates <dir>/bin
#   env -i PATH=<dir>/bin sh <script>     -> run a script in that environment
#
# Needs a local busybox binary (Arch: /usr/lib/initcpio/busybox).
set -e
OUT=${1:?usage: venus_env.sh <dir>}
HERE="$(cd "$(dirname "$0")" && pwd)"
BB=${BUSYBOX:-$(command -v busybox || echo /usr/lib/initcpio/busybox)}
[ -x "$BB" ] || { echo "busybox not found" >&2; exit 1; }

rm -rf "$OUT/bin"; mkdir -p "$OUT/bin"
LOCAL=" $("$BB" --list | tr '\n' ' ') "
missing=""
for a in $(cat "$HERE/venus-busybox-applets.txt"); do
	case "$LOCAL" in
		*" $a "*) ln -s "$BB" "$OUT/bin/$a" ;;
		*) missing="$missing $a" ;;
	esac
done
[ -n "$missing" ] && echo "note: local busybox lacks:$missing (scripts must not need them)" >&2

# Venus OS BusyBox rejects the obsolete 'head -N' form - emulate that strictly.
rm -f "$OUT/bin/head"
cat > "$OUT/bin/head" <<EOF
#!$BB sh
for a in "\$@"; do case "\$a" in -[0-9]*) echo "head: invalid option -- '\${a#-}'" >&2; exit 1;; esac; done
exec $BB head "\$@"
EOF
chmod +x "$OUT/bin/head"

# Non-BusyBox tools present on Venus OS
for t in python3 openssl; do ln -sf "$(command -v $t)" "$OUT/bin/$t"; done
cat > "$OUT/bin/wget" <<'EOF'
#!/bin/sh
# GNU wget stand-in (-q, -O FILE, -O -), backed by curl
out=-; while [ $# -gt 1 ]; do case "$1" in -qO|-O) out=$2; shift 2;; *) shift;; esac; done
if [ "$out" = "-" ]; then exec /usr/bin/curl -fsSL "$1"; else exec /usr/bin/curl -fsSL -o "$out" "$1"; fi
EOF
chmod +x "$OUT/bin/wget"
echo "Venus test environment: $OUT/bin"
