#!/bin/sh
# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Builds tuxotacho_<version>_amd64.deb for Debian, Ubuntu, Linux Mint and derivatives.
# PySide6 is not packaged by most of these distributions, so its wheels are shipped inside
# the package and installed offline into /opt/tuxotacho/venv when the package is installed.
#
#   sh packaging/build-deb.sh [output folder]
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(realpath -m "${1:-$HERE/dist}")"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$HERE/pyproject.toml")"
QT="${PYSIDE_VERSION:-6.8.3}"
WORK="$(mktemp -d)"
ROOT="$WORK/tuxotacho_${VERSION}_amd64"
trap 'rm -rf "$WORK"' EXIT

mkdir -p "$ROOT/DEBIAN" "$ROOT/opt/tuxotacho/src" "$ROOT/opt/tuxotacho/wheels" "$ROOT/usr/bin" \
         "$ROOT/usr/share/applications" "$ROOT/usr/share/icons/hicolor/scalable/apps" \
         "$ROOT/usr/share/mime/packages" "$ROOT/usr/share/doc/tuxotacho" "$OUT"

# program sources (no tests, no pictures)
if [ -d "$HERE/.git" ]; then
  git -C "$HERE" archive HEAD tuxotacho pyproject.toml README.md LICENSE | tar -x -C "$ROOT/opt/tuxotacho/src"
else
  cp -r "$HERE/tuxotacho" "$HERE/pyproject.toml" "$HERE/README.md" "$HERE/LICENSE" "$ROOT/opt/tuxotacho/src/"
fi
find "$ROOT/opt/tuxotacho/src" -name __pycache__ -prune -exec rm -rf {} +

# PySide6 wheels (abi3: one wheel works with every Python 3.9+)
python3 -m pip download -q --only-binary=:all: --no-deps --platform manylinux_2_28_x86_64 \
    --python-version 3.10 --implementation cp -d "$ROOT/opt/tuxotacho/wheels" \
    "PySide6-Essentials==$QT" "shiboken6==$QT"

for cmd in tuxotacho tuxotacho-cli; do
  printf '#!/bin/sh\nexec /opt/tuxotacho/venv/bin/python3 -m tuxotacho "$@"\n' > "$ROOT/usr/bin/$cmd"
  chmod 755 "$ROOT/usr/bin/$cmd"
done
install -m644 "$HERE/packaging/tuxotacho.desktop" "$ROOT/usr/share/applications/tuxotacho.desktop"
install -m644 "$HERE/tuxotacho/resources/tuxotacho.svg" "$ROOT/usr/share/icons/hicolor/scalable/apps/tuxotacho.svg"
install -m644 "$HERE/packaging/tuxotacho-mime.xml" "$ROOT/usr/share/mime/packages/tuxotacho.xml"
install -m644 "$HERE/LICENSE" "$ROOT/usr/share/doc/tuxotacho/copyright"

SIZE="$(du -sk "$ROOT" | cut -f1)"
cat > "$ROOT/DEBIAN/control" <<CTRL
Package: tuxotacho
Version: $VERSION
Section: utils
Priority: optional
Architecture: amd64
Installed-Size: $SIZE
Depends: python3 (>= 3.10), python3-venv, python3-pyscard, pcscd, libccid, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libfontconfig1, libdbus-1-3, libglib2.0-0t64 | libglib2.0-0, libgssapi-krb5-2
Recommends: pcsc-tools
Maintainer: Christian Rumpf <holzdieb@noreply.codeberg.org>
Homepage: https://codeberg.org/holzdieb/tuxotacho
Description: download and analyse tachograph driver cards
 TuxoTacho reads driver cards with any PC/SC card reader, writes the download
 record to the card and analyses driver card and vehicle unit files (.DDD)
 under Regulation (EC) 561/2006 and the German Working Hours Act.
 Fahrerkarten und Fahrtenschreiber auslesen und auswerten.
CTRL
cp "$HERE/packaging/deb/postinst" "$HERE/packaging/deb/prerm" "$HERE/packaging/deb/postrm" "$ROOT/DEBIAN/"
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/prerm" "$ROOT/DEBIAN/postrm"

dpkg-deb --root-owner-group -Zxz --build "$ROOT" "$OUT/tuxotacho_${VERSION}_amd64.deb" >/dev/null
echo "$OUT/tuxotacho_${VERSION}_amd64.deb"
