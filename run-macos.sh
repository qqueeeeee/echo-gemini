#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$root/scripts/unix-tools.sh"
python=$(find_python) || { echo 'Run ./setup-macos.sh first.' >&2; exit 1; }
exec "$python" "$root/scripts/launch.py" "$@"
