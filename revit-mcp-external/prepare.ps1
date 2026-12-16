# מוריד את קובצי התוסף מהמפתח, מאמת טביעת אצבע קבועה ומסדר אותם למתקין
param([string]$Zips = '')
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$ver = (Get-Content "$here\VERSION")[0].Trim()
$out = "$here\out"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory -Force "$out\pkg" | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
foreach ($l in Get-Content "$here\checksums.txt") {
  $y, $sum = $l.Trim() -split '\s+'
  $n = "mcp-servers-for-revit-v$ver-Revit$y.zip"
  if ($Zips) { $z = Join-Path $Zips $n } else {
    $z = "$out\$n"
    Invoke-WebRequest "https://github.com/LuDattilo/revit-mcp-server/releases/download/v$ver/$n" -OutFile $z -UseBasicParsing
  }
  if ((Get-FileHash $z -Algorithm SHA256).Hash -ne $sum) { throw "checksum mismatch: $n" }
  [IO.Compression.ZipFile]::ExtractToDirectory($z, "$out\x$y")
  $srv = "$out\x$y\revit_mcp_plugin\Commands\RevitMCPCommandSet\server"
  # השרת זהה בכל הגרסאות - נשמר פעם אחת; אם אינו זהה עוצרים
  $sig = (Get-ChildItem $srv -Recurse -File | Sort-Object FullName | ForEach-Object { $_.FullName.Substring($srv.Length) + (Get-FileHash $_.FullName).Hash }) -join "`n"
  if (-not (Test-Path "$out\pkg\server")) { $first = $sig; Move-Item $srv "$out\pkg\server" }
  elseif ($sig -ne $first) { throw "server differs in $y" }
  else { Remove-Item $srv -Recurse -Force }
  New-Item -ItemType Directory "$out\pkg\$y" | Out-Null
  Move-Item "$out\x$y\revit_mcp_plugin" "$out\pkg\$y\revit_mcp_plugin"
  Move-Item "$out\x$y\mcp-servers-for-revit.addin" "$out\pkg\$y\"
  Remove-Item "$out\x$y" -Recurse -Force
}
