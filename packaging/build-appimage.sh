#!/bin/sh
# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Builds TuxoTacho-<version>-x86_64.AppImage: one file that runs on every common distribution.
# It contains its own Python (python-build-standalone), PySide6 and pyscard; only the card
# reader service pcscd has to be installed on the system.
#
# Needs: gcc, swig, the pcsc-lite headers (Debian/Mint: apt install gcc swig libpcsclite-dev
# libxcb-cursor0), python3 with pip, network access to PyPI and GitHub.
#
#   sh packaging/build-appimage.sh [output folder]
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(realpath -m "${1:-$HERE/dist}")"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$HERE/pyproject.toml")"
QT="${PYSIDE_VERSION:-6.8.3}"
PYVER="${PYTHON_VERSION:-3.12}"
WORK="$(mktemp -d)"
APP="$WORK/TuxoTacho.AppDir"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT" "$APP/usr"

# 1. relocatable Python
if [ -z "${TUXOTACHO_PY:-}" ]; then
  python3 -m pip install -q --target "$WORK/uv" uv
  PYTHONPATH="$WORK/uv" UV_PYTHON_INSTALL_DIR="$WORK/pythons" python3 -m uv python install "$PYVER" >/dev/null
  TUXOTACHO_PY="$(find "$WORK/pythons" -maxdepth 1 -type d -name "cpython-$PYVER*-linux-x86_64-gnu" | head -1)"
fi
cp -a "$TUXOTACHO_PY" "$APP/usr/python"
rm -f "$APP"/usr/python/lib/python3*/EXTERNALLY-MANAGED
PY="$APP/usr/python/bin/python3"

# 2. program and libraries
"$PY" -m pip install -q --no-warn-script-location "PySide6-Essentials==$QT" pyscard
if [ -d "$HERE/.git" ]; then
  mkdir "$WORK/src" && git -C "$HERE" archive HEAD | tar -x -C "$WORK/src"
else
  cp -r "$HERE" "$WORK/src"
fi
"$PY" -m pip install -q --no-deps --no-warn-script-location "$WORK/src"

# 3. Qt needs libxcb-cursor and (for the map) the Kerberos libraries, which some systems lack:
#    ship them next to the Qt libraries
QTLIB="$("$PY" -c 'import PySide6, os; print(os.path.join(os.path.dirname(PySide6.__file__), "Qt", "lib"))')"
for lib in libxcb-cursor.so.0 libxcb-image.so.0 libxcb-render-util.so.0 libxcb-util.so.1 \
           libgssapi_krb5.so.2 libkrb5.so.3 libk5crypto.so.3 libkrb5support.so.0 libcom_err.so.2 libkeyutils.so.1; do
  f="$(ldconfig -p | awk -v l="$lib" '$1 == l && /x86-64/ {print $NF; exit}')"
  [ -n "$f" ] && cp -L "$f" "$QTLIB/" || echo "Hinweis: $lib nicht gefunden, wird nicht mitgeliefert"
done

# 4. slim down
SITE="$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["stdlib"])')"
rm -rf "$SITE/test" "$SITE/idlelib" "$SITE/tkinter" "$SITE/turtledemo" "$SITE/ensurepip" \
       "$APP/usr/python/lib/libtcl"* "$APP/usr/python/lib/libtk"* "$APP/usr/python/lib/tcl"* "$APP/usr/python/lib/tk"* \
       "$APP/usr/python/share" "$APP/usr/python/include"
find "$APP/usr/python" -name __pycache__ -prune -exec rm -rf {} +

# 5. AppDir metadata
cat > "$APP/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
exec "$HERE/usr/python/bin/python3" -m tuxotacho "$@"
RUN
chmod 755 "$APP/AppRun"
install -m644 "$HERE/packaging/tuxotacho.desktop" "$APP/tuxotacho.desktop"
install -m644 "$HERE/tuxotacho/resources/tuxotacho.svg" "$APP/tuxotacho.svg"
ln -s tuxotacho.svg "$APP/.DirIcon"

# 6. pack
TOOL="$WORK/appimagetool"
curl -fsSL -o "$TOOL" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod 755 "$TOOL"
ARCH=x86_64 "$TOOL" --appimage-extract-and-run --no-appstream "$APP" "$OUT/TuxoTacho-$VERSION-x86_64.AppImage" >/dev/null 2>&1
echo "$OUT/TuxoTacho-$VERSION-x86_64.AppImage"
