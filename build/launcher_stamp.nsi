Unicode true
SilentInstall silent
RequestExecutionLevel user
Name "Tiktin Auto Stamp"
OutFile "${ROOT}/out/TiktinStamp.exe"
Icon "${ROOT}/out/tiktin_stamp.ico"
VIProductVersion "${VNUM}.0"
VIAddVersionKey "ProductName" "Tiktin PDF"
VIAddVersionKey "FileDescription" "Tiktin Auto Stamp"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "CompanyName" "Tiktin"
VIAddVersionKey "LegalCopyright" "Tiktin"
!include "FileFunc.nsh"
Section
  ${GetParameters} $0
  Exec '"$EXEDIR\runtime\pythonw.exe" "$EXEDIR\runtime\app\tiktin_stamp.pyc" $0'
SectionEnd
