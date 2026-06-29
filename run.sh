#!/usr/bin/env bash
# Neo One Server — one-click start (macOS / Linux)

set -euo pipefail
cd "$(dirname "$0")"

echo ""
echo "=== Neo One Server ==="
echo ""

# 1. Python (prefer 3.10+ from Homebrew)
PYTHON=""
for candidate in python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done
if [[ -z "$PYTHON" ]]; then
  echo "ERROR: Python 3.10+ is not installed."
  echo "Install: brew install python@3.12"
  exit 1
fi
echo "Using $($PYTHON --version)"

# 2. Virtual environment
if [[ ! -d venv ]]; then
  echo "Creating Python virtual environment..."
  "$PYTHON" -m venv venv
fi

echo "Activating venv..."
# shellcheck disable=SC1091
source venv/bin/activate

echo "Installing dependencies..."
pip install -q -r requirements.txt

# 3. Config
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

if [[ ! -f firebase-service-account.json ]]; then
  echo ""
  echo "MISSING: firebase-service-account.json"
  echo ""
  echo "Do this once:"
  echo "  1. Open https://console.firebase.google.com/"
  echo "  2. Select project: neoone-d3486"
  echo "  3. Gear icon -> Project settings -> Service accounts"
  echo "  4. Generate new private key -> save as:"
  echo "     server/firebase-service-account.json"
  echo ""
  exit 1
fi

# 4. Show local IP for modem app (when NEO is on another device)
echo ""
echo "Server URLs:"
echo "  http://127.0.0.1:8080   (macOS modem on same Mac)"
if command -v ipconfig >/dev/null 2>&1; then
  for iface in en0 en1; do
    ip=$(ipconfig getifaddr "$iface" 2>/dev/null || true)
    if [[ -n "$ip" ]]; then
      echo "  http://${ip}:8080"
    fi
  done
fi
echo ""
echo "Starting server on port 8080..."
echo "Leave this terminal open. Press Ctrl+C to stop."
echo ""

# Fix gRPC DNS resolution on macOS (Firestore queries otherwise hang/fail).
export GRPC_DNS_RESOLVER=native

python -m neo_server
