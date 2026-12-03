#!/bin/sh

for prefix in /opt/homebrew/bin /usr/local/bin; do
    if [ -x "$prefix/brew" ]; then
        PATH="$prefix:$PATH"
        break
    fi
done
PATH="$root/.tools/platform-tools:$PATH"
export PATH

find_python() {
    for candidate in python3 python3.14 python3.13 python3.12 python3.11; do
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
            command -v "$candidate"
            return
        fi
    done
    return 1
}
