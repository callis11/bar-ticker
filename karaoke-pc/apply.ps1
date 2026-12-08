# Changes the karaoke PC picks up automatically (runs once each time pc-version.txt changes). Keep every step safe to repeat.
Write-Host "apply: re-asserting basics"
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
if (-not (Get-NetFirewallRule -DisplayName "PiKaraoke" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName "PiKaraoke" -Direction Inbound -Protocol TCP -LocalPort 5555 -Action Allow -Profile Private,Domain | Out-Null }
Write-Host "apply: ok"
