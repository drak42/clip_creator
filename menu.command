#!/bin/sh
# Double-click on a Mac, or run ./menu.command on Linux.
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python ]; then exec .venv/bin/python menu.py; fi
exec python3 menu.py
