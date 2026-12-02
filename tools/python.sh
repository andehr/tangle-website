# Finds a Python 3.8+ for run.sh and edit.sh (macOS, Linux, Git Bash on Windows). Sets PY.
for candidate in python3 python py; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
    PY=("$candidate")
    return 0 2>/dev/null || true
  fi
done
if command -v uv >/dev/null 2>&1; then
  PY=(uv run --no-project python)
  return 0 2>/dev/null || true
fi
echo "Python 3 is needed. Install it from https://www.python.org/downloads/ and run this again." >&2
exit 1
