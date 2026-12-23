#!/bin/bash
# Double-click on a Mac to start Vetri. The first start installs what it needs into .venv.
cd "$(dirname "$0")" || exit 1
for p in python3.13 python3.12 python3.11 python3.10 python3 python3.14; do
  if command -v $p >/dev/null && $p -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then PY=$p; break; fi
done
if [ -z "$PY" ]; then
  echo "Vetri needs Python 3.10 or newer. Get it from https://www.python.org/downloads/ and try again."
  read -r -p "Press Enter to close."; exit 1
fi
if [ ! -x .venv/bin/vetri ]; then
  echo "Setting up (first time only)..."
  "$PY" -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -e . ||
    { echo "Setup failed. The message above says why."; read -r -p "Press Enter to close."; exit 1; }
fi
if [ -z "$GOOGLE_CLOUD_PROJECT" ] && command -v gcloud >/dev/null; then
  export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project 2>/dev/null)"
fi
echo "Press Control+C to stop."
exec .venv/bin/vetri serve --open "$@"
