#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
# TuxoTacho – Installation für alle gängigen Linux-Distributionen
# (Debian/Ubuntu/Mint, Fedora/RHEL, openSUSE, Arch/Manjaro, Alpine, Void). Das Programm selbst
# landet ohne root in ~/.local; nur die Systempakete für den Kartenleser brauchen sudo.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
VENV="$PREFIX/share/tuxotacho/venv"
SUDO=""
[ "$(id -u)" -ne 0 ] && SUDO="sudo"

# Pakete einzeln installieren: fehlt eines in einer Distribution, läuft der Rest trotzdem durch
try_install() {
  local cmd="$1"; shift
  for p in "$@"; do
    $SUDO $cmd "$p" >/dev/null 2>&1 && echo "    ✓ $p" || echo "    – $p (nicht verfügbar, wird übersprungen)"
  done
}

echo "==> Systempakete für Kartenleser und Oberfläche – benötigt sudo"
. /etc/os-release 2>/dev/null || true
echo "    Distribution: ${PRETTY_NAME:-unbekannt}"
if command -v apt-get >/dev/null; then
  $SUDO apt-get update -qq || true
  try_install "apt-get install -y -qq" python3 pcscd libccid pcsc-tools python3-venv python3-pip python3-pyscard \
      libxcb-cursor0 libegl1 libpcsclite-dev swig gcc python3-dev
elif command -v dnf >/dev/null; then
  try_install "dnf install -y -q" python3 pcsc-lite pcsc-lite-ccid pcsc-tools python3-pip python3-pyscard \
      xcb-util-cursor mesa-libEGL pcsc-lite-devel swig gcc python3-devel
elif command -v zypper >/dev/null; then
  try_install "zypper --non-interactive install --no-recommends" python3 pcsc-lite pcsc-ccid pcsc-tools python3-pip \
      python3-pyscard libxcb-cursor0 Mesa-libEGL1 pcsc-lite-devel swig gcc python3-devel
elif command -v pacman >/dev/null; then
  try_install "pacman -S --needed --noconfirm" python pcsclite ccid pcsc-tools python-pip python-pyscard \
      xcb-util-cursor libglvnd swig gcc
elif command -v apk >/dev/null; then
  try_install "apk add" python3 pcsc-lite ccid pcsc-tools py3-pip pcsc-lite-dev swig gcc musl-dev python3-dev \
      xcb-util-cursor mesa-egl
elif command -v xbps-install >/dev/null; then
  try_install "xbps-install -y" python3 pcsclite ccid pcsc-tools python3-pip pcsclite-devel swig gcc python3-devel \
      xcb-util-cursor
else
  echo "    Unbekannter Paketmanager. Bitte selbst installieren: pcsc-lite (pcscd), ccid, pcsc-tools,"
  echo "    und für pyscard: pcsc-lite-devel, swig, gcc, python3-devel."
fi

echo "==> Kartenleser-Dienst pcscd starten"
if command -v systemctl >/dev/null && [ -d /run/systemd/system ]; then
  $SUDO systemctl enable --now pcscd.socket 2>/dev/null || $SUDO systemctl enable --now pcscd 2>/dev/null || true
elif command -v rc-update >/dev/null; then
  $SUDO rc-update add pcscd default 2>/dev/null || true
  $SUDO rc-service pcscd start 2>/dev/null || true
elif [ -d /etc/sv/pcscd ]; then
  $SUDO ln -sf /etc/sv/pcscd /var/service/ 2>/dev/null || true
fi

PY="$(command -v python3 || true)"
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Python 3.10 oder neuer wird benötigt." >&2
  exit 1
fi

echo "==> Python-Umgebung in $VENV"
"$PY" -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --upgrade pip >/dev/null
# editierbar installiert: spätere Updates im Ordner wirken sofort, ohne Neuinstallation
# pyscard kommt aus der Distribution oder wird hier aus den Quellen gebaut (pcsc-lite-devel, swig, gcc)
"$VENV/bin/pip" install -e "$HERE"
"$VENV/bin/python" -c "import smartcard, PySide6" || {
  echo "pyscard oder PySide6 ließ sich nicht installieren – siehe Meldungen oben." >&2; exit 1; }

echo "==> Alte Installation unter dem früheren Namen TachoLinux entfernen (Archiv bleibt erhalten)"
rm -f "$PREFIX/share/applications/tacholinux.desktop" "$PREFIX/bin/tacholinux" "$PREFIX/bin/tacholinux-cli" \
      "$PREFIX/share/icons/hicolor/scalable/apps/tacholinux.svg" "$PREFIX/share/mime/packages/tacholinux.xml"
OLD_DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")/tacholinux.desktop"
rm -f "$OLD_DESK"
if [ -x "$PREFIX/share/tacholinux/venv/bin/python" ]; then
  rm -rf "$PREFIX/share/tacholinux"
fi

echo "==> Startmenü-Eintrag"
mkdir -p "$PREFIX/bin" "$PREFIX/share/applications" "$PREFIX/share/icons/hicolor/scalable/apps" "$PREFIX/share/mime/packages"
ln -sf "$VENV/bin/tuxotacho" "$PREFIX/bin/tuxotacho"
ln -sf "$VENV/bin/tuxotacho-cli" "$PREFIX/bin/tuxotacho-cli"
install -m644 "$HERE/tuxotacho/resources/tuxotacho.svg" "$PREFIX/share/icons/hicolor/scalable/apps/tuxotacho.svg"
# Menüeintrag unter "Büro" mit absolutem Pfad (das Menü kennt ~/.local/bin oft nicht im PATH)
sed -e "s|^Exec=tuxotacho|Exec=$VENV/bin/tuxotacho|" -e "s|^TryExec=tuxotacho|TryExec=$VENV/bin/tuxotacho|" \
    -e "s|^Icon=tuxotacho|Icon=$PREFIX/share/icons/hicolor/scalable/apps/tuxotacho.svg|" \
    "$HERE/packaging/tuxotacho.desktop" > "$PREFIX/share/applications/tuxotacho.desktop"
chmod 644 "$PREFIX/share/applications/tuxotacho.desktop"
# Starter auf dem Schreibtisch (Abfrage; ohne Rückfrage: TUXOTACHO_DESKTOP=1 bzw. =0)
WANT_DESK="${TUXOTACHO_DESKTOP:-}"
if [ -z "$WANT_DESK" ]; then
  if [ -t 0 ]; then
    read -r -p "    Starter auf dem Schreibtisch anlegen? [J/n] " ans || ans=""
    case "${ans,,}" in n|nein) WANT_DESK=0 ;; *) WANT_DESK=1 ;; esac
  else
    WANT_DESK=1
  fi
fi
if [ "$WANT_DESK" = "1" ]; then
  DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
  mkdir -p "$DESK"
  install -m755 "$PREFIX/share/applications/tuxotacho.desktop" "$DESK/tuxotacho.desktop"
  gio set "$DESK/tuxotacho.desktop" metadata::trusted true 2>/dev/null || true
  echo "    Starter angelegt: $DESK/tuxotacho.desktop"
fi
install -m644 "$HERE/packaging/tuxotacho-mime.xml" "$PREFIX/share/mime/packages/tuxotacho.xml"
update-mime-database "$PREFIX/share/mime" 2>/dev/null || true
update-desktop-database "$PREFIX/share/applications" 2>/dev/null || true
gtk-update-icon-cache -q -t "$PREFIX/share/icons/hicolor" 2>/dev/null || true
xdg-desktop-menu forceupdate 2>/dev/null || true

echo
echo "Fertig. Start über das Menü: Büro › TuxoTacho – oder im Terminal mit: tuxotacho"
echo "Kartenleser prüfen: pcsc_scan"
