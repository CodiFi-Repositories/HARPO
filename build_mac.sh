#!/bin/bash
# Builds HARPO.app and a .dmg installer. Run on a Mac:  bash build_mac.sh
set -e
cd "$(dirname "$0")"
echo "== Building HARPO for macOS =="
# use the first Python 3.11 or newer that is installed
PY=""
for c in python3 python3.15 python3.14 python3.13 python3.12 python3.11; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "ERROR: Python 3.11 or newer is needed. Install the latest Python from python.org, then run this again."
  exit 1
fi
echo "Using $("$PY" --version)"
rm -rf .venv
"$PY" -m venv .venv
source .venv/bin/activate
pip install --upgrade pip >/dev/null
pip install -r requirements-build.txt
pyinstaller --noconfirm --clean HARPO.spec
rm -rf dmg && mkdir dmg
cp -R dist/HARPO.app dmg/
ln -s /Applications dmg/Applications
ARCH=$(uname -m)
hdiutil create -volname HARPO -srcfolder dmg -ov -format UDZO "dist/HARPO-3.6.0-mac-$ARCH.dmg"
rm -rf dmg
echo ""
echo "SUCCESS! Share this file with your team: dist/HARPO-3.6.0-mac-$ARCH.dmg"
open dist
