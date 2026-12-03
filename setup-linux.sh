#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$root/scripts/unix-tools.sh"

need_python=0
if python=$(find_python); then
    "$python" -c 'import ensurepip, venv' 2>/dev/null || need_python=1
else
    need_python=1
fi
need_git=0
need_adb=0
command -v git >/dev/null || need_git=1
command -v adb >/dev/null || need_adb=1

install_packages() {
    if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi
}

set --
if [ "$need_python$need_git$need_adb" != 000 ]; then
    if command -v apt-get >/dev/null; then
        [ "$need_python" = 0 ] || set -- "$@" python3 python3-venv
        [ "$need_git" = 0 ] || set -- "$@" git
        [ "$need_adb" = 0 ] || set -- "$@" adb
        install_packages apt-get update
        install_packages apt-get install -y "$@"
    elif command -v dnf >/dev/null; then
        [ "$need_python" = 0 ] || set -- "$@" python3
        [ "$need_git" = 0 ] || set -- "$@" git
        [ "$need_adb" = 0 ] || set -- "$@" android-tools
        install_packages dnf install -y "$@"
    elif command -v pacman >/dev/null; then
        [ "$need_python" = 0 ] || set -- "$@" python
        [ "$need_git" = 0 ] || set -- "$@" git
        [ "$need_adb" = 0 ] || set -- "$@" android-tools
        install_packages pacman -S --needed "$@"
    else
        printf '%s\n' 'Install Python 3.11+, Git, and ADB with your distribution package manager.' >&2
        exit 1
    fi
fi
if ! python=$(find_python); then
    printf '%s\n' 'This distribution did not install Python 3.11 or newer. Install a supported Python and rerun setup.' >&2
    exit 1
fi
"$python" -c 'import ensurepip, venv'
git --version >/dev/null
adb version >/dev/null
printf '%s\n' 'Setup complete. Connect the Echo and run ./run-linux.sh.'
