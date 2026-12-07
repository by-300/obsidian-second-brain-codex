#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
works() {
    "$1" -I -c 'import sys, venv; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}
if [ -n "${KB_PYTHON:-}" ]; then
    if works "$KB_PYTHON"; then
        exec "$KB_PYTHON" -I -B "$root/scripts/setup_demo.py"
    fi
else
    for interpreter in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
        if works "$interpreter"; then
            exec "$interpreter" -I -B "$root/scripts/setup_demo.py"
        fi
    done
fi
printf '%s\n' 'A Python 3.10+ interpreter with venv is required. Set KB_PYTHON to its executable.' >&2
exit 1
