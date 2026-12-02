Unicode true
!define EXE "TiktinTranscribe"
!define ICO "tiktin_transcribe"
SilentInstall silent
RequestExecutionLevel user
Name "Tiktin Transcribe"
OutFile "${ROOT}/out/${EXE}.exe"
Icon "${ROOT}/out/${ICO}.ico"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Tiktin Transcribe"
VIAddVersionKey "FileDescription" "Tiktin Transcribe"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "CompanyName" "Tiktin"
VIAddVersionKey "LegalCopyright" "Tiktin"
Section
  Exec '"$EXEDIR\runtime\pythonw.exe" "$EXEDIR\runtime\app\tiktin_transcribe.py"'
SectionEnd
