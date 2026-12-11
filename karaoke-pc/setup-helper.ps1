# Karaoke HELPER: one-time setup for a faster computer on the home network (the gaming PC with the NVIDIA card).
# It takes over the karaoke PC's heavy "voice timing" work: the karaoke PC sends a song's sound across the home
# network, this computer's graphics card times every word in a few seconds and sends the answer back. When this
# computer is off or asleep the karaoke PC simply does the work itself, as before.
#
# On THIS computer (not the karaoke PC): Start > type PowerShell > right-click > "Run as administrator", then paste:
#   Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup-helper.ps1 | iex
# Safe to run again (it repairs or updates what's there).
#
# What it puts on this computer:
#   - C:\ProgramData\karaoke-helper : its own private Python packages (PyTorch for the graphics card, about 3 GB),
#     the timing program and its models (200 MB), a log. Nothing is added to your PATH or your own Python.
#   - Python 3.12 itself, only if C:\Program Files\Python312 isn't there yet.
#   - a firewall rule "Karaoke helper": port 5560, from the home network only.
#   - a task "Karaoke helper" that starts it with Windows. It updates its one program file from the bar-ticker repo
#     when the karaoke PC gets an update.
# To take it all off again: paste the same line with  $env:KARAOKE_HELPER = "remove";  in front of irm.
# If the karaoke PC isn't found by name, give its address first:  $env:KARAOKE_PC = "192.168.4.100";
$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host "Run this in a PowerShell window opened with 'Run as administrator'." -ForegroundColor Red; return }
$H = "C:\ProgramData\karaoke-helper"
$repo = "https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc"
$port = 5560

if ($env:KARAOKE_HELPER -eq "remove") {
  Write-Host "Removing the karaoke helper from this computer"
  Stop-ScheduledTask -TaskName "Karaoke helper" -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName "Karaoke helper" -Confirm:$false -ErrorAction SilentlyContinue
  Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*karaoke-helper*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Remove-NetFirewallRule -DisplayName "Karaoke helper" -ErrorAction SilentlyContinue
  Start-Sleep 2
  Remove-Item $H -Recurse -Force -ErrorAction SilentlyContinue
  Write-Host "Done. (Python 3.12 itself was left in place.)" -ForegroundColor Green
  return
}

New-Item -ItemType Directory -Force $H | Out-Null

Write-Host "1/7 Which graphics card is here"
$gpu = ""
try { $gpu = "$(& nvidia-smi --query-gpu=name --format=csv,noheader 2>$null | Select-Object -First 1)".Trim() } catch { }
if (-not $gpu) { $gpu = "$((Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA' } | Select-Object -First 1).Name)".Trim() }
if ($gpu -match "RTX\s*50\d\d") { $build = "cu128" }            # the 50 series needs the newer build
elseif ($gpu -match "NVIDIA|GeForce|RTX|GTX|Quadro|TITAN") { $build = "cu126" }
else { $build = "cpu" }
if ($build -eq "cpu") { Write-Host "    No NVIDIA card found: this computer's processor will do the work (still worth it if it's a fast one)." -ForegroundColor Yellow }
else { Write-Host "    $gpu  ->  PyTorch build $build" }

Write-Host "2/7 Python 3.12"
$py = "C:\Program Files\Python312\python.exe"
if (-not (Test-Path $py)) {
  Invoke-WebRequest "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe" -OutFile "$H\python-setup.exe" -UseBasicParsing
  Start-Process "$H\python-setup.exe" -ArgumentList "/quiet InstallAllUsers=1 PrependPath=0 Include_test=0 Include_launcher=0" -Wait
}
if (-not (Test-Path $py)) { Write-Host "Python didn't install. Stop here and tell Claude what this window says." -ForegroundColor Red; return }
$vpy = "$H\venv\Scripts\python.exe"
if (-not (Test-Path $vpy)) { & $py -m venv "$H\venv" }

Write-Host "3/7 PyTorch for this computer (about 3 GB the first time; this is the long step)"
$want = "2.7.1+$build"
$have = "$(& $vpy -c "import torch; print(torch.__version__)" 2>$null)".Trim()
if ($have -ne $want) {
  & $vpy -m pip install --upgrade pip --quiet
  & $vpy -m pip install "torch==2.7.1" --index-url "https://download.pytorch.org/whl/$build"
}
& $vpy -m pip install --quiet numpy cmudict==1.1.3
& $vpy -m pip install --quiet --no-deps g2p_en==2.1.0
$have = "$(& $vpy -c "import torch, numpy, cmudict; print(torch.__version__)" 2>$null)".Trim()
if (-not $have) { Write-Host "PyTorch didn't install. Stop here and tell Claude what this window says." -ForegroundColor Red; return }
Write-Host "    PyTorch $have"

Write-Host "4/7 The timing program and its models (200 MB the first time)"
Invoke-WebRequest "$repo/fastvoice.py?t=$(Get-Date -Format yyyyMMddHHmmss)" -OutFile "$H\fastvoice.py" -UseBasicParsing
& $vpy "$H\fastvoice.py" --fetch "$H\models"

Write-Host "5/7 A test run (a made-up minute of song)"
$test = "$(& $vpy -W ignore "$H\fastvoice.py" --selftest "$H\models" 2>&1 | Select-Object -Last 1)"
Write-Host "    $test"
if ($build -ne "cpu" -and $test -notmatch '"device": "cuda"') {
  Write-Host "    The graphics card was NOT used (see the reason above). The helper will still work on the processor. Tell Claude what this says." -ForegroundColor Yellow }

Write-Host "6/7 Firewall (home network only) and the task that starts it with Windows"
Remove-NetFirewallRule -DisplayName "Karaoke helper" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "Karaoke helper" -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow -Profile Any -RemoteAddress LocalSubnet | Out-Null
$names = "karaoke,karaoke.local"
if ($env:KARAOKE_PC) { $names = "$($env:KARAOKE_PC),$names" }
$run = @"
# Starts the karaoke helper (made by setup-helper.ps1). Fetches the newest timing program first, then serves.
`$H = "$H"
# It runs in a loop: the helper stops itself when the karaoke PC gets an update (to pick up the new program), and
# Windows does not start a task again just because its program ended. Without the loop it stayed off until a reboot
# (Dec 11: it went quiet at 5:53 pm, the minute version 90 came out).
while (`$true) {
  try {
    Invoke-WebRequest "$repo/fastvoice.py?t=`$(Get-Date -Format yyyyMMddHHmmss)" -OutFile "`$H\fastvoice.new" -UseBasicParsing -ErrorAction Stop
    if ((Get-Item "`$H\fastvoice.new").Length -gt 20000) { Move-Item "`$H\fastvoice.new" "`$H\fastvoice.py" -Force }
  } catch { }
  & "`$H\venv\Scripts\python.exe" -W ignore "`$H\fastvoice.py" --serve "`$H\models" --port=$port "--karaoke=$names" "--version=$repo/pc-version.txt" *>> "`$H\helper.log"
  Start-Sleep 10
}
"@
Set-Content "$H\helper-run.ps1" $run -Encoding ASCII
$act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$H\helper-run.ps1`"" -WorkingDirectory $H
$trg = New-ScheduledTaskTrigger -AtStartup
$prn = New-ScheduledTaskPrincipal -UserId "SYSTEM" -RunLevel Highest
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Karaoke helper" -Action $act -Trigger $trg -Principal $prn -Settings $set -Force | Out-Null
Stop-ScheduledTask -TaskName "Karaoke helper" -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*karaoke-helper*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-ScheduledTask -TaskName "Karaoke helper"

Write-Host "7/7 Is it up, and can it see the karaoke PC"
$up = $null
foreach ($i in 1..20) {
  Start-Sleep 3
  try { $up = Invoke-RestMethod "http://127.0.0.1:$port/ping" -TimeoutSec 3; break } catch { }
}
if ($up) { Write-Host "    Helper is running on $($up.name): $($up.device) ($($up.what))" -ForegroundColor Green }
else { Write-Host "    The helper didn't answer. Look at $H\helper.log and tell Claude what it says." -ForegroundColor Red }
$seen = $false
foreach ($n in $names.Split(",")) {
  try { $r = Invoke-RestMethod "http://$($n):5556/helper?port=$port&name=$env:COMPUTERNAME&device=setup" -TimeoutSec 4; if ($r.ok) { $seen = $true; Write-Host "    The karaoke PC answered at '$n'." -ForegroundColor Green; break } } catch { }
}
if (-not $seen) {
  Write-Host "    The karaoke PC did NOT answer by name. Is it on, and on version 87 or later? If it is, run this again with its" -ForegroundColor Yellow
  Write-Host "    address in front, for example:  `$env:KARAOKE_PC = `"192.168.4.100`"; then the same line as before." -ForegroundColor Yellow }

Write-Host ""
Write-Host "Done. Nothing else to do here: leave this computer on (not asleep) on karaoke nights." -ForegroundColor Green
Write-Host "In the bar app: Karaoke report cards > Fast voice timing shows 'Helper on' when the karaoke PC is using it."
