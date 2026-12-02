#!/usr/bin/env bash
# Edit the website's text in your browser, save it, and commit & push: ./edit.sh   (Ctrl+C to stop)
cd "$(dirname "$0")" || exit 1
source tools/python.sh
exec "${PY[@]}" tools/cms.py --edit "$@"
