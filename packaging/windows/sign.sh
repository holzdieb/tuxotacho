#!/bin/sh
# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
# Authenticode signature for a Windows .exe, in place, with osslsigncode. Does nothing when no
# certificate is configured. Configuration by environment:
#   Certificate file:  TUXOTACHO_SIGN_PFX=/path/cert.pfx  TUXOTACHO_SIGN_PASS=password
#   Smartcard/cloud key (e.g. Certum SimplySign) via PKCS#11:
#                      TUXOTACHO_SIGN_PKCS11_MODULE=/path/module.so
#                      TUXOTACHO_SIGN_KEY='pkcs11:...'   TUXOTACHO_SIGN_CERT=/path/cert.pem
#                      TUXOTACHO_SIGN_PASS=PIN (optional)
#   TUXOTACHO_SIGN_TS  timestamp server (default http://time.certum.pl, "none" = no timestamp)
set -eu
f="$1"
[ -n "${TUXOTACHO_SIGN_PFX:-}${TUXOTACHO_SIGN_PKCS11_MODULE:-}" ] || exit 0
ts="${TUXOTACHO_SIGN_TS:-http://time.certum.pl}"
set -- -h sha256 -n "TuxoTacho" -i "https://codeberg.org/holzdieb/tuxotacho"
[ "$ts" = none ] || set -- "$@" -t "$ts"
if [ -n "${TUXOTACHO_SIGN_PFX:-}" ]; then
    set -- "$@" -pkcs12 "$TUXOTACHO_SIGN_PFX"
    [ -z "${TUXOTACHO_SIGN_PASS:-}" ] || set -- "$@" -pass "$TUXOTACHO_SIGN_PASS"
else
    set -- "$@" -pkcs11module "$TUXOTACHO_SIGN_PKCS11_MODULE" -key "$TUXOTACHO_SIGN_KEY" \
        -certs "$TUXOTACHO_SIGN_CERT"
    [ -z "${TUXOTACHO_SIGN_PASS:-}" ] || set -- "$@" -pass "$TUXOTACHO_SIGN_PASS"
fi
osslsigncode sign "$@" -in "$f" -out "$f.signed"
mv "$f.signed" "$f"
echo "signiert: $f"
