# Explorer's "Send to > Compressed (zipped) folder" (zipfldr.dll), like winbuiltin.ps1 explorer-zip,
# with a longer limit (large collections take hours at Explorer's speed).
# powershell -NoProfile -ExecutionPolicy Bypass -File explorer_zip.ps1 <source> <target> [hours]
# Prints "SECONDS <n>" (time inside this script, without PowerShell start-up).
param([string]$Source, [string]$Target, [double]$Hours = 12)
$ErrorActionPreference = 'Stop'
$sw = [Diagnostics.Stopwatch]::StartNew()
[IO.File]::WriteAllBytes($Target, [byte[]](80, 75, 5, 6 + (,0 * 18)))
$shell = New-Object -ComObject Shell.Application
$zip = $shell.NameSpace($Target)
$zip.CopyHere($Source, 4 + 16 + 1024)   # no progress UI, yes to all, no error UI
# CopyHere returns at once; the copy runs on its own thread. Wait for the entry, then until the
# ZIP can be opened exclusively (zipfldr keeps it open while writing).
$deadline = (Get-Date).AddHours($Hours)
# zipfldr compresses inside this process. If it uses no CPU for 3 minutes it is stuck (usually on an
# error popup it shows despite "no error UI"), so stop and report a failure instead of hanging.
$me = Get-Process -Id $PID
$lastCpu = $me.TotalProcessorTime; $lastBusy = Get-Date
while ($zip.Items().Count -lt 1) {
    if ((Get-Date) -gt $deadline) { throw "explorer-zip: no entry after $Hours hours" }
    $me.Refresh()
    if ($me.TotalProcessorTime - $lastCpu -gt [TimeSpan]::FromMilliseconds(500)) { $lastCpu = $me.TotalProcessorTime; $lastBusy = Get-Date }
    elseif (((Get-Date) - $lastBusy).TotalMinutes -ge 3) { throw 'explorer-zip: no CPU use for 3 minutes (stuck, likely an error popup)' }
    Start-Sleep -Milliseconds 200
}
while ($true) {
    try { $f = [IO.File]::Open($Target, 'Open', 'ReadWrite', 'None'); $f.Close(); break }
    catch { if ((Get-Date) -gt $deadline) { throw "explorer-zip: still writing after $Hours hours" }; Start-Sleep -Milliseconds 50 }
}
"SECONDS {0:N3}" -f $sw.Elapsed.TotalSeconds -replace ',', ''
