# Register / remove the "revit-mcp" server in Claude Desktop. Other servers are kept as they are.
param([string]$Node = '', [string]$Index = '', [switch]$Remove, [string]$ClaudeDir = '')
$ErrorActionPreference = 'Stop'
if ($ClaudeDir) { $configs = @(Join-Path $ClaudeDir 'claude_desktop_config.json') } else {
  $configs = @(Join-Path $env:APPDATA 'Claude\claude_desktop_config.json')
  $configs += Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Packages') -Directory -Filter 'Claude_*' -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName 'LocalCache\Roaming\Claude\claude_desktop_config.json' }
}
$bad = 0
foreach ($cfg in $configs) {
  try {
    if (-not (Test-Path (Split-Path $cfg))) { continue }
    $obj = New-Object PSObject
    if (Test-Path $cfg) {
      $t = Get-Content $cfg -Raw -Encoding UTF8
      if ($t -and $t.Trim()) { $obj = $t | ConvertFrom-Json }
      Copy-Item $cfg "$cfg.bak" -Force
    } elseif ($Remove) { continue }
    if ($Remove) {
      if (-not ($obj.mcpServers -and $obj.mcpServers.PSObject.Properties['revit-mcp'])) { continue }
      $obj.mcpServers.PSObject.Properties.Remove('revit-mcp')
    } else {
      if (-not $obj.PSObject.Properties['mcpServers']) { $obj | Add-Member mcpServers (New-Object PSObject) }
      $obj.mcpServers | Add-Member 'revit-mcp' ([PSCustomObject]@{ command = $Node; args = @($Index) }) -Force
    }
    [IO.File]::WriteAllText($cfg, ($obj | ConvertTo-Json -Depth 32), (New-Object Text.UTF8Encoding $false))
  } catch { $bad++ }
}
exit $bad
