#!/usr/bin/env bash
# One command to start the console:  ./run.sh
# Creates the virtual environment the first time, keeps packages up to date,
# then starts the app. A virtual environment (.venv) is a private folder of
# Python packages just for this project, so nothing touches your system Python.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo "Creating virtual environment in .venv …"
  if ! python3 -m venv .venv; then
    echo "Could not create it. On Debian/Ubuntu run:  sudo apt install python3-venv python3-full"
    exit 1
  fi
fi

# Reinstall only when requirements.txt changed since the last install.
stamp=.venv/.requirements.installed
if [ ! -f "$stamp" ] || [ requirements.txt -nt "$stamp" ]; then
  echo "Installing Python packages …"
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
  touch "$stamp"
fi

# Stop an older copy that is still holding port 8080, otherwise the browser
# keeps showing the old version.
if pkill -f 'python[0-9.]* main\.py' 2>/dev/null; then
  echo "Stopped an older copy of the console."
  sleep 1
fi

echo "Starting the console on http://localhost:8080  (Ctrl+C to stop)"
exec .venv/bin/python main.py
