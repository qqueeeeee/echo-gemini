#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$root/scripts/unix-tools.sh"

if find_python >/dev/null && git --version >/dev/null 2>&1 && command -v adb >/dev/null; then
    printf '%s\n' 'Python, Git, and ADB are already available.'
    exit 0
fi
if ! command -v brew >/dev/null; then
    installer=$(mktemp)
    trap 'rm -f "$installer"' EXIT
    curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh -o "$installer"
    /bin/bash "$installer"
    rm -f "$installer"
    trap - EXIT
    . "$root/scripts/unix-tools.sh"
fi
find_python >/dev/null || brew install python
git --version >/dev/null 2>&1 || brew install git
command -v adb >/dev/null || brew install --cask android-platform-tools
find_python >/dev/null && git --version >/dev/null && adb version >/dev/null
printf '%s\n' 'Setup complete. Connect the Echo and run ./run-macos.sh.'
