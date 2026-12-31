#!/bin/bash
# Double-click to open PowerScope.
cd "$(dirname "$0")" || exit 1
python3 server.py || { echo; read -r -p "PowerScope stopped. Press Return to close."; }
