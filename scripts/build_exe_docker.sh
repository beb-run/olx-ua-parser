#!/usr/bin/env bash
set -euo pipefail

# Cross-build Windows x64 olx-ua-parser.exe on Linux/macOS using tobix/pywine:3.12
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "Building Windows x64 olx-ua-parser.exe via Docker (tobix/pywine:3.12)..."
docker run --rm \
  -e HOST_UID="$(id -u)" \
  -e HOST_GID="$(id -g)" \
  -v "$PROJECT_DIR:/src" \
  -w /src \
  tobix/pywine:3.12 \
  bash -lc '
    set -euo pipefail
    wine python -m pip install --no-warn-script-location --upgrade pip
    wine python -m pip install --no-warn-script-location pyinstaller .
    wine pyinstaller --clean --noconfirm olx-ua-parser.spec
    chown -R "$HOST_UID:$HOST_GID" dist build || true
  '

echo "Build complete: $PROJECT_DIR/dist/olx-ua-parser.exe"
ls -lh "$PROJECT_DIR/dist/olx-ua-parser.exe"
