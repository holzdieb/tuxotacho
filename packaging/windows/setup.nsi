; SPDX-FileCopyrightText: 2026 Christian Rumpf
; SPDX-License-Identifier: GPL-3.0-or-later
; Windows setup for TuxoTacho. Installs per user (no administrator rights needed), so the
; built-in update can run it silently:  TuxoTacho-x.y.z-setup.exe /S /UPDATE
Unicode true
!include MUI2.nsh
!include LogicLib.nsh
!include FileFunc.nsh

Name "TuxoTacho ${VERSION}"
!ifdef SIGN
  ; the uninstaller is written into the setup, so it is signed while the setup is built
  !uninstfinalize '"${SIGN}" "%1"'
!endif
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\TuxoTacho"
RequestExecutionLevel user
SetCompressor /SOLID lzma
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "TuxoTacho"
VIAddVersionKey "FileDescription" "TuxoTacho Setup"
VIAddVersionKey "LegalCopyright" "© 2026 Christian Rumpf"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_FINISHPAGE_RUN "$INSTDIR\TuxoTacho.exe"
!insertmacro MUI_PAGE_LICENSE "${SRC}\LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "German"
!insertmacro MUI_LANGUAGE "English"

Var Update

Function .onInit
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${IfNot} ${Errors}
    StrCpy $Update 1
    ; the running program closes itself right after starting this setup
    Sleep 3000
  ${EndIf}
FunctionEnd

Section "TuxoTacho"
  SetOutPath "$INSTDIR"
  ; old program files go, settings and archive (in the user profile) stay
  RMDir /r "$INSTDIR\python"
  File /r "${BUILD}\*.*"
  WriteUninstaller "$INSTDIR\Deinstallieren.exe"
  CreateDirectory "$SMPROGRAMS\TuxoTacho"
  CreateShortcut "$SMPROGRAMS\TuxoTacho\TuxoTacho.lnk" "$INSTDIR\TuxoTacho.exe" "" "$INSTDIR\tuxotacho.ico"
  CreateShortcut "$SMPROGRAMS\TuxoTacho\TuxoTacho deinstallieren.lnk" "$INSTDIR\Deinstallieren.exe"
  ${If} $Update != 1
    CreateShortcut "$DESKTOP\TuxoTacho.lnk" "$INSTDIR\TuxoTacho.exe" "" "$INSTDIR\tuxotacho.ico"
  ${EndIf}
  !define UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\TuxoTacho"
  WriteRegStr HKCU "${UNINST}" "DisplayName" "TuxoTacho"
  WriteRegStr HKCU "${UNINST}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST}" "Publisher" "Christian Rumpf"
  WriteRegStr HKCU "${UNINST}" "DisplayIcon" "$INSTDIR\tuxotacho.ico"
  WriteRegStr HKCU "${UNINST}" "UninstallString" '"$INSTDIR\Deinstallieren.exe"'
  WriteRegDWORD HKCU "${UNINST}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST}" "NoRepair" 1
  ; .ddd files open with TuxoTacho
  WriteRegStr HKCU "Software\Classes\.ddd" "" "TuxoTacho.ddd"
  WriteRegStr HKCU "Software\Classes\TuxoTacho.ddd" "" "Tachograph-Datei"
  WriteRegStr HKCU "Software\Classes\TuxoTacho.ddd\DefaultIcon" "" "$INSTDIR\tuxotacho.ico"
  WriteRegStr HKCU "Software\Classes\TuxoTacho.ddd\shell\open\command" "" '"$INSTDIR\TuxoTacho.exe" "%1"'
  ${If} $Update == 1
    Exec '"$INSTDIR\TuxoTacho.exe"'
  ${EndIf}
SectionEnd

Section "Uninstall"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\TuxoTacho.exe"
  Delete "$INSTDIR\tuxotacho.ico"
  Delete "$INSTDIR\Deinstallieren.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\TuxoTacho.lnk"
  RMDir /r "$SMPROGRAMS\TuxoTacho"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\TuxoTacho"
  DeleteRegKey HKCU "Software\Classes\TuxoTacho.ddd"
  ReadRegStr $0 HKCU "Software\Classes\.ddd" ""
  ${If} $0 == "TuxoTacho.ddd"
    DeleteRegKey HKCU "Software\Classes\.ddd"
  ${EndIf}
SectionEnd
