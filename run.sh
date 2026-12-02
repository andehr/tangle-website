#!/usr/bin/env bash
# Preview the website on this computer: ./run.sh   (Ctrl+C to stop)
cd "$(dirname "$0")" || exit 1
source tools/python.sh
exec "${PY[@]}" tools/cms.py "$@"
