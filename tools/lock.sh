#!/bin/sh
# jedna rzecz naraz: tools/lock.sh <nazwa> komenda...   (np. gpu, blender, build)
L=/tmp/rakow_lock_$1; shift
while ! mkdir "$L" 2>/dev/null; do p=$(cat "$L/pid" 2>/dev/null); [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null && rm -f "$L/pid" && rmdir "$L" 2>/dev/null; sleep 1; done
echo $$ > "$L/pid"
trap 'rm -f "$L/pid"; rmdir "$L"' EXIT INT TERM
"$@"
