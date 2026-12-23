#!/bin/bash
# Double-click to run the Annachi Kadai demo live with Gemini on Vertex AI.
cd "$(dirname "$0")"
echo "Installing the two small Python packages (first time only)..."
python3 -m pip install --user -q -r requirements.txt 2>/dev/null || python3 -m pip install --user -q --break-system-packages -r requirements.txt
if ! gcloud auth application-default print-access-token >/dev/null 2>&1; then
  echo "Signing in to Google Cloud for apps (a browser window will open)..."
  gcloud auth application-default login
fi
echo "Starting the demo at http://localhost:8000 ..."
(sleep 2; open "http://localhost:8000/app.html#shop") &
python3 serve.py "$@"
