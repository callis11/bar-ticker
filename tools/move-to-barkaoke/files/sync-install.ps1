Write-Host "apply: the 15-minute update check (sync.ps1) is this home's (home: callis11/barkaoke)"
# apply.ps1 never used to touch sync.ps1. It does now, so the check can be moved or improved from here. The new
# file is only put in place when it can be read, names this home and has no mistake PowerShell can see; the one
# that was there on the day of the move is kept as sync-before-move.ps1.
try {
  $newSync = "$(Invoke-RestMethod "https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/sync.ps1?t=$(Get-Date -Format yyyyMMddHHmm)" -UseBasicParsing -TimeoutSec 30)"
  $syncMistakes = $null
  $syncTokens = $null
  [void][System.Management.Automation.Language.Parser]::ParseInput($newSync, [ref]$syncTokens, [ref]$syncMistakes)
  if ($newSync.Length -lt 800 -or $newSync -notmatch "callis11/barkaoke/main/karaoke-pc" -or ($syncMistakes -and $syncMistakes.Count -gt 0)) {
    Write-Host "  sync.ps1 from the home doesn't look right ($($newSync.Length) characters): left as it was"
    Add-Content "$K\update.log" "$(Get-Date -Format s)   sync.ps1 from callis11/barkaoke doesn't look right ($($newSync.Length) characters): left as it was"
  } else {
    $curSync = if (Test-Path "$K\sync.ps1") { "$(Get-Content "$K\sync.ps1" -Raw)" } else { "" }
    if (($curSync -replace "\s", "") -eq ($newSync -replace "\s", "")) {
      Write-Host "  sync.ps1 is already this one"
    } else {
      if ($curSync -and -not (Test-Path "$K\sync-before-move.ps1")) { Copy-Item "$K\sync.ps1" "$K\sync-before-move.ps1" -Force }
      Set-Content "$K\sync.ps1" $newSync -Encoding ASCII
      Write-Host "  sync.ps1 replaced: this PC now checks github.com/callis11/barkaoke for updates"
      Add-Content "$K\update.log" "$(Get-Date -Format s)   sync.ps1 replaced: this PC now checks github.com/callis11/barkaoke for updates (the old one is kept as sync-before-move.ps1)"
    }
  }
} catch {
  Write-Host "  sync.ps1 left as it was: $($_.Exception.Message)"
  try { Add-Content "$K\update.log" "$(Get-Date -Format s)   sync.ps1 left as it was: $($_.Exception.Message)" } catch { }
}

