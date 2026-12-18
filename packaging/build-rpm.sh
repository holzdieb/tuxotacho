#!/bin/sh
# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Builds tuxotacho-<version>-1.x86_64.rpm for Fedora, openSUSE and other RPM distributions.
# Like the .deb, the PySide6 wheels are shipped inside and installed offline into
# /opt/tuxotacho/venv when the package is installed. Needs rpmbuild (Debian/Mint: apt install rpm).
#
#   sh packaging/build-rpm.sh [output folder]
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(realpath -m "${1:-$HERE/dist}")"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$HERE/pyproject.toml")"
QT="${PYSIDE_VERSION:-6.8.3}"
WORK="$(mktemp -d)"
ROOT="$WORK/root"
trap 'rm -rf "$WORK"' EXIT

mkdir -p "$ROOT/opt/tuxotacho/src" "$ROOT/opt/tuxotacho/wheels" "$ROOT/usr/bin" \
         "$ROOT/usr/share/applications" "$ROOT/usr/share/icons/hicolor/scalable/apps" \
         "$ROOT/usr/share/mime/packages" "$OUT"
if [ -d "$HERE/.git" ]; then
  git -C "$HERE" archive HEAD tuxotacho pyproject.toml README.md LICENSE | tar -x -C "$ROOT/opt/tuxotacho/src"
else
  cp -r "$HERE/tuxotacho" "$HERE/pyproject.toml" "$HERE/README.md" "$HERE/LICENSE" "$ROOT/opt/tuxotacho/src/"
fi
find "$ROOT/opt/tuxotacho/src" -name __pycache__ -prune -exec rm -rf {} +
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
install -m644 "$HERE/LICENSE" "$ROOT/opt/tuxotacho/LICENSE"

cat > "$WORK/tuxotacho.spec" <<SPEC
Name:           tuxotacho
Version:        $VERSION
Release:        1
Summary:        Download and analyse tachograph driver cards
License:        GPL-3.0-or-later
URL:            https://codeberg.org/holzdieb/tuxotacho
BuildArch:      x86_64
AutoReqProv:    no
# package names differ between Fedora and openSUSE, hence the "or"
Requires:       python3 >= 3.10
Requires:       python3-pyscard
Requires:       (pcsc-lite or pcsc-lite-libs)
Requires:       (pcsc-lite-ccid or pcsc-ccid)
Requires:       (mesa-libEGL or Mesa-libEGL1)
Requires:       (libxkbcommon-x11 or libxkbcommon-x11-0)
Requires:       (xcb-util-cursor or libxcb-cursor0)
Requires:       fontconfig
Requires:       (glib2 or libgthread-2_0-0)
Requires:       (krb5-libs or krb5)

%description
TuxoTacho reads driver cards with any PC/SC card reader, writes the download
record to the card and analyses driver card and vehicle unit files (.DDD)
under Regulation (EC) 561/2006 and the German Working Hours Act.

%install
cp -a $ROOT/. %{buildroot}/

%post
rm -rf /opt/tuxotacho/venv
python3 -m venv --system-site-packages /opt/tuxotacho/venv
/opt/tuxotacho/venv/bin/pip install -q --no-index --find-links /opt/tuxotacho/wheels PySide6-Essentials
site="\$(/opt/tuxotacho/venv/bin/python3 -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
echo /opt/tuxotacho/src > "\$site/tuxotacho.pth"
if command -v systemctl >/dev/null && [ -d /run/systemd/system ]; then
  systemctl enable --now pcscd.socket >/dev/null 2>&1 || true
fi
update-mime-database /usr/share/mime >/dev/null 2>&1 || true
update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
exit 0

%preun
if [ "\$1" = 0 ]; then
  rm -rf /opt/tuxotacho/venv
  find /opt/tuxotacho/src -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
fi
exit 0

%postun
if [ "\$1" = 0 ]; then
  rm -rf /opt/tuxotacho
fi
exit 0

%files
/opt/tuxotacho
/usr/bin/tuxotacho
/usr/bin/tuxotacho-cli
/usr/share/applications/tuxotacho.desktop
/usr/share/icons/hicolor/scalable/apps/tuxotacho.svg
/usr/share/mime/packages/tuxotacho.xml
SPEC
rpmbuild -bb --quiet --define "_topdir $WORK/rpm" --define "_rpmdir $OUT" \
    --define "_build_id_links none" --define "__os_install_post %{nil}" \
    --define "_binary_payload w19.zstdio" "$WORK/tuxotacho.spec"
mv "$OUT/x86_64/tuxotacho-$VERSION-1.x86_64.rpm" "$OUT/" && rmdir "$OUT/x86_64" 2>/dev/null || true
echo "$OUT/tuxotacho-$VERSION-1.x86_64.rpm"
