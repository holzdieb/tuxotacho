#!/bin/sh
# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
# Windows setup (64 bit), built on Linux without Wine:
# Python for Windows (NuGet package) + Windows wheels of PySide6 and pyscard + TuxoTacho,
# a small TuxoTacho.exe starter and an NSIS installer.
# Needs: python3 with pip, makensis (package nsis), unzip, ImageMagick (convert) or Pillow.
# Code signing (optional): osslsigncode and a certificate, see packaging/windows/sign.sh.
# Usage: packaging/build-windows.sh [output folder]
#        packaging/build-windows.sh --prepare DIR   only the program files incl. TuxoTacho.exe
#        packaging/build-windows.sh --setup DIR [output folder]   setup from such a folder
# (two steps, so that an external service such as SignPath can sign TuxoTacho.exe in between)
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
STAGE=all
case "${1:-}" in
    --prepare) STAGE=prepare; PREP="$(realpath -m "$2")"; shift 2 ;;
    --setup) STAGE=setup; PREP="$(realpath -m "$2")"; shift 2 ;;
esac
OUT="$(realpath -m "${1:-$HERE/dist}")"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$HERE/pyproject.toml")"
PYVER="${TUXOTACHO_WIN_PY:-3.12.8}"
PYSIDE="${TUXOTACHO_PYSIDE:-6.8.3}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
BUILD="$WORK/build"
[ "$STAGE" = setup ] && BUILD="$PREP"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/tuxotacho-build"
mkdir -p "$BUILD" "$OUT" "$CACHE"
SIGN="$HERE/packaging/windows/sign.sh"
ICON="$BUILD/tuxotacho.ico"

if [ "$STAGE" != setup ]; then

NUPKG="$CACHE/python.$PYVER.nupkg"
[ -s "$NUPKG" ] || curl -fsSL -o "$NUPKG" "https://api.nuget.org/v3-flatcontainer/python/$PYVER/python.$PYVER.nupkg"
unzip -q "$NUPKG" "tools/*" -d "$WORK/nuget"
mv "$WORK/nuget/tools" "$BUILD/python"
PY="$BUILD/python"
# not needed at run time
rm -rf "$PY/Lib/test" "$PY/Lib/idlelib" "$PY/Lib/tkinter" "$PY/Lib/turtledemo" "$PY/Lib/ensurepip" \
       "$PY/include" "$PY/libs" "$PY/DLLs/_tkinter.pyd" "$PY/DLLs/tcl"* "$PY/DLLs/tk"*

SITE="$PY/Lib/site-packages"
mkdir -p "$SITE"
PYTAG="$(echo "$PYVER" | cut -d. -f1,2)"
python3 -m pip install -q --disable-pip-version-check --target "$SITE" --platform win_amd64 \
    --python-version "$PYTAG" --only-binary=:all: --implementation cp \
    "PySide6-Essentials==$PYSIDE" "pyscard>=2.0" tzdata
cp -r "$HERE/tuxotacho" "$SITE/"
find "$SITE/tuxotacho" -name __pycache__ -prune -exec rm -rf {} +
cp "$HERE/LICENSE" "$BUILD/LICENSE.txt"

if ! convert -background none "$HERE/tuxotacho/resources/tuxotacho.svg" \
        -define icon:auto-resize=256,64,48,32,16 "$ICON" 2>/dev/null; then
    python3 - "$HERE/tuxotacho/resources/tuxotacho.svg" "$ICON" <<'PYEOF'
import sys
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PIL import Image
app = QGuiApplication(["x"])
img = QImage(256, 256, QImage.Format_ARGB32); img.fill(0)
p = QPainter(img); QSvgRenderer(sys.argv[1]).render(p); p.end()
img.save(sys.argv[2] + ".png")
Image.open(sys.argv[2] + ".png").save(sys.argv[2], sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])
PYEOF
    rm -f "$ICON.png"
fi

makensis -V2 -DOUT="$BUILD/TuxoTacho.exe" -DICON="$ICON" -DVERSION="$VERSION" "$HERE/packaging/windows/launcher.nsi"
"$SIGN" "$BUILD/TuxoTacho.exe"
if [ "$STAGE" = prepare ]; then
    rm -rf "$PREP"; mkdir -p "$(dirname "$PREP")"; cp -a "$BUILD" "$PREP"
    echo "$PREP"; exit 0
fi
fi
SETUP="$OUT/TuxoTacho-$VERSION-setup.exe"
SIGNDEF=""
[ -z "${TUXOTACHO_SIGN_PFX:-}${TUXOTACHO_SIGN_PKCS11_MODULE:-}" ] || SIGNDEF="-DSIGN=$SIGN"
# shellcheck disable=SC2086
makensis -V2 -DOUT="$SETUP" -DICON="$ICON" -DVERSION="$VERSION" -DSRC="$HERE" -DBUILD="$BUILD" $SIGNDEF \
    "$HERE/packaging/windows/setup.nsi"
"$SIGN" "$SETUP"
echo "$SETUP"
