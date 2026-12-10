#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
OLD="$HOME/Downloads/polyglot-v06"
if [ -d "$OLD/model" ] && [ ! -e model ]; then ln -s "$OLD/model" model; fi
if [ -f "$OLD/cache.sqlite3" ] && [ ! -e cache.sqlite3 ]; then cp "$OLD/cache.sqlite3" cache.sqlite3; fi
./install_mac.command
