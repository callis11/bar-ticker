# Karaoke PC (Windows 10 Pro) one-time setup. Run ONCE after the factory reset and after installing PiKaraoke.
# Open Start > type PowerShell > right-click "Run as administrator", then paste:
#   Set-ExecutionPolicy -Scope Process Bypass -Force; irm https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/setup-windows.ps1 | iex
# Not yet tested on the Z83-V. Read the messages as it runs.
$ErrorActionPreference = "Continue"
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host "Run this in a PowerShell window opened with 'Run as administrator'." -ForegroundColor Red; return }

Write-Host "1/8 Network profile Private + the karaoke player allowed through the firewall"
Get-NetConnectionProfile | ForEach-Object { Set-NetConnectionProfile -InterfaceIndex $_.InterfaceIndex -NetworkCategory Private }
if (-not (Get-NetFirewallRule -DisplayName "PiKaraoke" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName "PiKaraoke" -Direction Inbound -Protocol TCP -LocalPort 5555 -Action Allow -Profile Any -RemoteAddress LocalSubnet | Out-Null }

Write-Host "2/8 Remote Desktop (control this PC from your phone or another computer)"
Set-ItemProperty "HKLM:\System\CurrentControlSet\Control\Terminal Server" -Name fDenyTSConnections -Value 0
Enable-NetFirewallRule -DisplayGroup "Remote Desktop" -ErrorAction SilentlyContinue

Write-Host "3/8 SSH server (type PowerShell commands from your phone with no keyboard on the PC)"
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
Set-Service sshd -StartupType Automatic
Start-Service sshd
if (-not (Get-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -DisplayName "OpenSSH Server" -Direction Inbound -Protocol TCP -LocalPort 22 -Action Allow -Profile Private | Out-Null }

Write-Host "4/8 Never sleep, no hibernate"
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
powercfg /change disk-timeout-ac 0
powercfg /hibernate off

Write-Host "5/8 Windows Update: never restart on its own while someone is logged in; active hours 10am to 2am"
$au = "HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU"
New-Item -Path $au -Force | Out-Null
Set-ItemProperty $au -Name NoAutoRebootWithLoggedOnUsers -Value 1 -Type DWord
$ux = "HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings"
Set-ItemProperty $ux -Name ActiveHoursStart -Value 10 -Type DWord -ErrorAction SilentlyContinue
Set-ItemProperty $ux -Name ActiveHoursEnd -Value 2 -Type DWord -ErrorAction SilentlyContinue

Write-Host "6/8 Weekly update (Sundays 5am, when the bar is closed)"
$cmd = 'irm https://raw.githubusercontent.com/vicwomg/pikaraoke/master/build_scripts/install/install.ps1 | iex'
$act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -Command `"$cmd`""
$trg = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 5am
Register-ScheduledTask -TaskName "PiKaraoke weekly update" -Action $act -Trigger $trg -RunLevel Highest -Force | Out-Null

Write-Host "7/8 Auto-sync from GitHub every 15 minutes (changes I push to karaoke-pc/ reach this PC by themselves)"
$sd = "C:\ProgramData\karaoke"; New-Item -ItemType Directory -Force $sd | Out-Null
Invoke-WebRequest "https://raw.githubusercontent.com/callis11/bar-ticker/main/karaoke-pc/sync.ps1" -OutFile "$sd\sync.ps1" -UseBasicParsing
$sact = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$sd\sync.ps1`""
$strg = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 9999)
$sprn = New-ScheduledTaskPrincipal -UserId "SYSTEM" -RunLevel Highest
Register-ScheduledTask -TaskName "Karaoke PC sync" -Action $sact -Trigger $strg -Principal $sprn -Force | Out-Null

Write-Host "8/8 Name the PC 'karaoke' (restart needed)"
if ($env:COMPUTERNAME -ne "KARAOKE") { Rename-Computer -NewName karaoke -Force }
# Windows 11 hides netplwiz's "Users must enter a user name and password" box until this is off (needed for auto-login)
New-Item -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device" -Force | Out-Null
Set-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device" -Name DevicePasswordLessBuildVersion -Value 0 -Type DWord

Write-Host ""
Write-Host "Done. Restart now:  Restart-Computer" -ForegroundColor Green
Write-Host "Then from your phone or another PC: Remote Desktop to 'karaoke', or  ssh <your-windows-username>@karaoke"
Write-Host "Still do by hand once: auto-login (Win+R, netplwiz). The Bar Karaoke player installs itself in about 15 minutes."
