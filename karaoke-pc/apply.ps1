# Changes the karaoke PC picks up automatically (runs once each time pc-version.txt changes, as SYSTEM).
# Every step is safe to repeat. Log: C:\ProgramData\karaoke\update.log
$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$K = "C:\ProgramData\karaoke"
New-Item -ItemType Directory -Force $K | Out-Null
function Get-File($url, $out) { Write-Host "download $url"; Invoke-WebRequest $url -OutFile $out -UseBasicParsing }

Write-Host "apply: basics"
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
foreach ($r in @(@{n="PiKaraoke"; p=5555}, @{n="Karaoke word finder"; p=5556}, @{n="Karaoke Spotify words"; p=5557})) {
  if (-not (Get-NetFirewallRule -DisplayName $r.n -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $r.n -Direction Inbound -Protocol TCP -LocalPort $r.p -Action Allow -Profile Private,Domain | Out-Null } }

Write-Host "apply: Python"
$py = "C:\Program Files\Python312\python.exe"
if (-not (Test-Path $py)) {
  Get-File "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe" "$K\python-setup.exe"
  Start-Process "$K\python-setup.exe" -ArgumentList "/quiet InstallAllUsers=1 PrependPath=1 Include_test=0" -Wait
}
& $py -m pip install --quiet --upgrade pillow vosk 2>&1 | Out-String | Write-Host

Write-Host "apply: Tesseract (reads the words off the video)"
$tess = "C:\Program Files\Tesseract-OCR\tesseract.exe"
if (-not (Test-Path $tess)) {
  Get-File "https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe" "$K\tesseract-setup.exe"
  Start-Process "$K\tesseract-setup.exe" -ArgumentList "/S" -Wait
}

Write-Host "apply: ffmpeg"
$ff = Get-ChildItem "$K\ffmpeg\*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $ff) {
  Get-File "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" "$K\ffmpeg.zip"
  Expand-Archive "$K\ffmpeg.zip" -DestinationPath "$K\ffmpeg" -Force
  $ff = Get-ChildItem "$K\ffmpeg\*\bin\ffmpeg.exe" | Select-Object -First 1
}

Write-Host "apply: word finder"
Get-File "https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/wordfinder.py?t=$(Get-Date -Format yyyyMMddHHmm)" "$K\wordfinder.py"
@{ ffmpeg = "$($ff.FullName)"; tesseract = $tess } | ConvertTo-Json | Set-Content "$K\wordfinder.json" -Encoding ASCII
$arg = '/c ""' + $py + '" "' + "$K\wordfinder.py" + '" >> "' + "$K\wordfinder.log" + '" 2>&1"'
$act = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $arg -WorkingDirectory $K
$trg = New-ScheduledTaskTrigger -AtStartup
$prn = New-ScheduledTaskPrincipal -UserId "SYSTEM" -RunLevel Highest
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Karaoke word finder" -Action $act -Trigger $trg -Principal $prn -Settings $set -Force | Out-Null
Stop-ScheduledTask -TaskName "Karaoke word finder" -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*wordfinder.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-ScheduledTask -TaskName "Karaoke word finder"
Write-Host "apply: Spotify words engine (hears the TV through the U-Phono)"
$E = "$K\engine"
New-Item -ItemType Directory -Force $E | Out-Null
icacls "$E" /grant "*S-1-5-32-545:(OI)(CI)M" /T /Q | Out-Null           # the engine (runs as you) saves what it learns here
foreach ($f in @("ticker.py", "pictures.py")) {
  Get-File "https://raw.githubusercontent.com/callis11/bar-ticker/main/$($f)?t=$(Get-Date -Format yyyyMMddHHmm)" "$E\$f" }
$launcher = @"
import sys, runpy
log = open(r'$E\engine.log', 'a', buffering=1)
sys.stdout = sys.stderr = log
sys.argv = ['ticker.py', '--engine', '--ffmpeg', r'$($ff.FullName)']
runpy.run_path(r'$E\ticker.py', run_name='__main__')
"@
Set-Content "$E\engine_start.py" $launcher -Encoding ASCII
$pyw = "C:\Program Files\Python312\pythonw.exe"
$user = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" -ErrorAction SilentlyContinue).DefaultUserName
if (-not $user) { $user = "karaoke" }
$eact = New-ScheduledTaskAction -Execute $pyw -Argument "`"$E\engine_start.py`"" -WorkingDirectory $E
$etrg = New-ScheduledTaskTrigger -AtLogOn -User $user
$eprn = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "Karaoke Spotify words" -Action $eact -Trigger $etrg -Principal $eprn -Settings $set -Force | Out-Null
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like "*engine_start.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-ScheduledTask -TaskName "Karaoke Spotify words"
Write-Host "apply: ok (word finder: http://localhost:5556/status, Spotify words: http://localhost:5557/engine/state)"
