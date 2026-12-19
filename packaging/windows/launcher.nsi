; SPDX-FileCopyrightText: 2026 Christian Rumpf
; SPDX-License-Identifier: GPL-3.0-or-later
; TuxoTacho.exe: starts the bundled Python with the program, passes files given on the command line.
Unicode true
!include FileFunc.nsh
Name "TuxoTacho"
OutFile "${OUT}"
Icon "${ICON}"
RequestExecutionLevel user
SilentInstall silent
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "TuxoTacho"
VIAddVersionKey "FileDescription" "TuxoTacho"
VIAddVersionKey "LegalCopyright" "© 2026 Christian Rumpf"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"

Section
  ${GetParameters} $0
  Exec '"$EXEDIR\python\pythonw.exe" -m tuxotacho $0'
SectionEnd
