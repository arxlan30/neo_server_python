#!/usr/bin/env bash
# Copy server/google-services.json into the NEO Android app.
set -euo pipefail
cd "$(dirname "$0")"
SRC="google-services.json"
DST="../android/app/google-services.json"
if [[ ! -f "$SRC" ]]; then
  echo "Missing server/google-services.json"
  echo "Generate it: cd server && ./venv/bin/python fetch_google_services.py"
  echo "Or download from Firebase Console (project neoone-d3486, package com.message.neo)"
  exit 1
fi
cp "$SRC" "$DST"
echo "Copied $SRC -> $DST"
