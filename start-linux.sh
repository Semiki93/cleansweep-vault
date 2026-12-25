#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -f .venv/ready-0.3 ]; then
  echo "Setting up CleanSweep. This happens once and needs internet."
  if ! { python3 -m venv .venv && .venv/bin/python -m pip install -q -r requirements.txt; }; then
    echo "Setup failed. On Mint or Ubuntu, run: sudo apt install python3-venv"
    exit 1
  fi
  touch .venv/ready-0.3
fi
exec .venv/bin/python -m cleansweep "$@"
