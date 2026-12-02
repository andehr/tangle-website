#!/usr/bin/env bash
# Build the Python docs from your Tangle folder and copy them into this site:
#
#   ./update-docs.sh                    uses ../tangle
#   ./update-docs.sh /path/to/tangle    uses another folder
#   ./update-docs.sh --public-install   also publishes the Install page as written
#
# Run it once per release (check out the release in your Tangle folder first), then
# preview with ./run.sh and send it with Commit & push in ./edit.sh.
set -euo pipefail
cd "$(dirname "$0")"
repo="../tangle"
extra=()
for arg in "$@"; do
  case "$arg" in
    --public-install) extra+=(--public-install) ;;
    *) repo="$arg" ;;
  esac
done
if [ ! -x "$repo/docs.sh" ]; then
  echo "Can't find the Tangle repository at $repo. Pass its folder: ./update-docs.sh /path/to/tangle" >&2
  exit 1
fi
(cd "$repo" && ./docs.sh build)
source tools/python.sh
"${PY[@]}" tools/python_docs.py "$repo" "${extra[@]+"${extra[@]}"}"
