Unicode true
!include "MUI2.nsh"
!define APPNAME "תמלול ישיבות טיקטין"
!define EXE "TiktinTranscribe"
!define KEY "TiktinTranscribe"
!define SETUP "TiktinTranscribe-Setup"
!define ICO "tiktin_transcribe"
Name "${APPNAME}"
OutFile "${ROOT}/out/${SETUP}.exe"
InstallDir "$LOCALAPPDATA\Programs\${KEY}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
Icon "${ROOT}/out/${ICO}.ico"
!define MUI_ICON "${ROOT}/out/${ICO}.ico"
!define MUI_UNICON "${ROOT}/out/${ICO}.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}.exe"
!define MUI_FINISHPAGE_RUN_TEXT "הפעלת ${APPNAME}"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Hebrew"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=${LANG_HEBREW} "ProductName" "Tiktin Transcribe"
VIAddVersionKey /LANG=${LANG_HEBREW} "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_HEBREW} "CompanyName" "Tiktin"
VIAddVersionKey /LANG=${LANG_HEBREW} "FileDescription" "Tiktin Transcribe Setup"
VIAddVersionKey /LANG=${LANG_HEBREW} "LegalCopyright" "Tiktin"

Section "install"
  ; סוגר רק את התוכנה הזאת אם היא פתוחה (מזוהה לפי מנוע התמלול), בלי לגעת בתוכנות טיקטין אחרות
  nsExec::Exec 'taskkill /F /IM pythonw.exe /FI "MODULES eq ctranslate2.dll"'
  RMDir /r "$INSTDIR\runtime"
  SetOutPath "$INSTDIR"
  File "${ROOT}/out/${EXE}.exe"
  File "${ROOT}/out/${ICO}.ico"
  SetOutPath "$INSTDIR\runtime"
  File /r "${ROOT}/winpy/*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\${EXE}.exe" "" "$INSTDIR\${ICO}.ico"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${EXE}.exe" "" "$INSTDIR\${ICO}.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}" "Publisher" "Tiktin"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}" "DisplayIcon" "$INSTDIR\${ICO}.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}" "NoModify" 1
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$DESKTOP\${APPNAME}.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${KEY}"
  RMDir /r "$INSTDIR"
  ; מודל התמלול ומילות המפתח נמצאים בתיקיית הנתונים ונמחקים גם הם
  RMDir /r "$LOCALAPPDATA\TiktinTranscribe"
SectionEnd
