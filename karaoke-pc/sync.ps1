# Karaoke PC sync: runs every 15 minutes (installed by setup-windows.ps1). When pc-version.txt on GitHub changes,
# it downloads and runs apply.ps1 once. Log: C:\ProgramData\karaoke\update.log
$base = "https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc"
$dir  = "C:\ProgramData\karaoke"
New-Item -ItemType Directory -Force $dir | Out-Null
$log  = Join-Path $dir "update.log"
try {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $remote = (Invoke-RestMethod "$base/pc-version.txt?t=$(Get-Date -Format yyyyMMddHHmm)" -UseBasicParsing -TimeoutSec 20).ToString().Trim()
  $vfile  = Join-Path $dir "version.txt"
  $local  = if (Test-Path $vfile) { (Get-Content $vfile -Raw).Trim() } else { "" }
  if ($remote -and $remote -ne $local) {
    $apply = Invoke-RestMethod "$base/apply.ps1?t=$(Get-Date -Format yyyyMMddHHmm)" -UseBasicParsing -TimeoutSec 30
    Add-Content $log "$(Get-Date -Format s) applying version $remote"
    $out = & ([scriptblock]::Create($apply)) 2>&1 | Out-String
    Add-Content $log $out
    Set-Content $vfile $remote
    Add-Content $log "$(Get-Date -Format s) done"
  }
} catch {
  Add-Content $log "$(Get-Date -Format s) error: $_"
}
