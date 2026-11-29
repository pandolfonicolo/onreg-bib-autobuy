#!/bin/zsh
set -e
cd -- "${0:A:h}"

if [[ -x .venv/bin/python ]]; then
    exec .venv/bin/python autobuy_ui.py
fi
exec python3 autobuy_ui.py
