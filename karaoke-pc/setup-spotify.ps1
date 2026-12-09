# Spotify on the karaoke PC, for "Jukebox plays on Karaoke PC": installs it (if needed) and makes it
# open by itself, minimized, every time Windows logs in.
# Run in a NORMAL PowerShell window (not "Run as administrator": Spotify's installer refuses that):
#   irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup-spotify.ps1 | iex
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"

$exe = Join-Path $env:APPDATA "Spotify\Spotify.exe"
if (-not (Test-Path $exe)) {
  Write-Host "1/3 Installing Spotify (a minute or two)..." -ForegroundColor Cyan
  $setup = Join-Path $env:TEMP "SpotifySetup.exe"
  Invoke-WebRequest "https://download.scdn.co/SpotifySetup.exe" -OutFile $setup -UseBasicParsing
  Start-Process $setup -ArgumentList "/silent" -Wait
  $t = 0
  while (-not (Test-Path $exe) -and $t -lt 120) { Start-Sleep 2; $t += 2 }
  if (-not (Test-Path $exe)) { throw "Spotify didn't install. Install it from spotify.com/download, then run this again." }
} else {
  Write-Host "1/3 Spotify is already installed." -ForegroundColor Cyan
}

Write-Host "2/3 Open Spotify at login, minimized" -ForegroundColor Cyan
Set-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "Spotify" -Value "`"$exe`" --autostart --minimized"
# Spotify keeps its own copy of this setting and can rewrite the line above when it starts: make them match
$prefs = Join-Path $env:APPDATA "Spotify\prefs"
if (Test-Path $prefs) {
  $lines = Get-Content $prefs | Where-Object { $_ -notmatch '^app\.autostart-(mode|configured)=' }
  $lines += 'app.autostart-configured=true'
  $lines += 'app.autostart-mode="minimized"'
  Set-Content $prefs $lines -Encoding ASCII
}

Write-Host "3/3 Opening Spotify: sign in with the bar's Spotify account (only the first time)" -ForegroundColor Cyan
Start-Process $exe
Write-Host ""
Write-Host "Done. After you sign in, Spotify opens minimized by itself every time the PC starts." -ForegroundColor Green
Write-Host "Then in the ticker app: Music > Spotify Jukebox > Jukebox plays on: Karaoke PC."
