# MOVED: the karaoke system lives in github.com/callis11/barkaoke now (since Dec 12, 2026).
# This old address still works: it runs the same script from the new home.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Invoke-RestMethod "https://raw.githubusercontent.com/callis11/barkaoke/main/karaoke-pc/fix-pikaraoke-deps.ps1?t=$(Get-Date -Format yyyyMMddHHmm)" -UseBasicParsing | Invoke-Expression
