# THE KARAOKE SYSTEM MOVED to its own repository on Dec 12, 2026: github.com/callis11/barkaoke (folder karaoke-pc).
# This file is the last thing the karaoke PC runs from the old address. It hands over to the new home's apply.ps1,
# which does everything apply.ps1 always did AND replaces this PC's sync.ps1, so the 15-minute check looks at the
# new home from then on.
#
# It refuses to change anything unless the new home's apply.ps1 can be read, is the right file and has no mistake
# PowerShell can see. In that case it stops with an error: the PC's sync.ps1 then does not mark this version as
# done, everything keeps running as it was, and it tries again in 15 minutes.
#
# DO NOT put karaoke changes here any more. The number in pc-version.txt next to this file stays where it is; the
# PC's new sync.ps1 only looks at it as a safety net (it runs this file again if that number ever changes).
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$newHome = "https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc"
$text = "$(Invoke-RestMethod "$newHome/apply.ps1?t=$(Get-Date -Format yyyyMMddHHmm)" -UseBasicParsing -TimeoutSec 30)"
if ($text.Length -lt 5000 -or $text -notmatch "home: callis11/barkaoke") {
  throw "the new home's apply.ps1 doesn't look right ($($text.Length) characters): nothing changed"
}
$mistakes = $null
$tokens = $null
[void][System.Management.Automation.Language.Parser]::ParseInput($text, [ref]$tokens, [ref]$mistakes)
if ($mistakes -and $mistakes.Count -gt 0) {
  throw "the new home's apply.ps1 has a mistake in it ($($mistakes[0].Message)): nothing changed"
}
Write-Host "moved: handing over to the new home, github.com/callis11/barkaoke"
& ([scriptblock]::Create($text))
