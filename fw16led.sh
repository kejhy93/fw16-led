#!/bin/sh
# Launcher: works from a symlink (e.g. ~/.local/bin/fw16led) without installing.
here=$(dirname "$(readlink -f "$0")")
PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m fw16led "$@"
