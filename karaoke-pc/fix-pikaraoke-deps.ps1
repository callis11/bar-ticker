# Installs what PiKaraoke's installer needs WITHOUT winget (winget is often broken on a fresh Windows 10):
# ffmpeg, the Visual C++ runtime, and Deno. Run in PowerShell as administrator:
#   irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/fix-pikaraoke-deps.ps1 | iex
# Then close PowerShell and run the PiKaraoke setup again.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"            # makes downloads much faster in Windows PowerShell
$K = "C:\ProgramData\karaoke"
New-Item -ItemType Directory -Force $K | Out-Null

Write-Host "1/3 ffmpeg" -ForegroundColor Cyan
$ff = Get-ChildItem "$K\ffmpeg\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $ff) {
  Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile "$K\ffmpeg.zip" -UseBasicParsing
  Expand-Archive "$K\ffmpeg.zip" -DestinationPath "$K\ffmpeg" -Force
  $ff = Get-ChildItem "$K\ffmpeg\*\bin\ffmpeg.exe" | Select-Object -First 1
}
$bin = $ff.DirectoryName
$mp = [Environment]::GetEnvironmentVariable("Path", "Machine")
if ($mp -notlike "*$bin*") { [Environment]::SetEnvironmentVariable("Path", "$mp;$bin", "Machine") }
$env:Path += ";$bin"
& "$bin\ffmpeg.exe" -version | Select-Object -First 1

Write-Host "2/3 Visual C++ runtime" -ForegroundColor Cyan
Invoke-WebRequest "https://aka.ms/vs/17/release/vc_redist.x64.exe" -OutFile "$K\vc_redist.x64.exe" -UseBasicParsing
Start-Process "$K\vc_redist.x64.exe" -ArgumentList "/install /quiet /norestart" -Wait

Write-Host "3/3 Deno" -ForegroundColor Cyan
if (-not (Get-Command deno -ErrorAction SilentlyContinue) -and -not (Test-Path "$env:USERPROFILE\.deno\bin\deno.exe")) {
  $env:DENO_INSTALL = "$env:USERPROFILE\.deno"
  Invoke-RestMethod "https://deno.land/install.ps1" | Invoke-Expression
}
$db = "$env:USERPROFILE\.deno\bin"
$up = [Environment]::GetEnvironmentVariable("Path", "User")
if ($up -notlike "*$db*") { [Environment]::SetEnvironmentVariable("Path", "$up;$db", "User") }

Write-Host ""
Write-Host "Done. Close this window, then run the PiKaraoke setup again." -ForegroundColor Green
