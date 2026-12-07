# Windows built-in compressors, driven the way the Windows UI or PowerShell drives them.
# powershell -NoProfile -ExecutionPolicy Bypass -File winbuiltin.ps1 <method> <source> <target>
# Prints "SECONDS <n>" (time inside this script, without PowerShell start-up).
param([string]$Method, [string]$Source, [string]$Target)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$isDir = Test-Path -LiteralPath $Source -PathType Container
$sw = [Diagnostics.Stopwatch]::StartNew()

function ZipDotNet([System.IO.Compression.CompressionLevel]$level) {
    if ($isDir) {
        # includeBaseDirectory = $true, like Explorer's "Send to > Compressed (zipped) folder" on a folder
        [IO.Compression.ZipFile]::CreateFromDirectory($Source, $Target, $level, $true)
    } else {
        $z = [IO.Compression.ZipFile]::Open($Target, 'Create')
        try { [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, $Source, [IO.Path]::GetFileName($Source), $level) }
        finally { $z.Dispose() }
    }
}

switch ($Method) {
    'ps-compress-archive'         { Compress-Archive -LiteralPath $Source -DestinationPath $Target -CompressionLevel Optimal }
    'ps-compress-archive-fastest' { Compress-Archive -LiteralPath $Source -DestinationPath $Target -CompressionLevel Fastest }
    'dotnet-zip-optimal'          { ZipDotNet 'Optimal' }
    'dotnet-zip-fastest'          { ZipDotNet 'Fastest' }
    'explorer-zip' {
        # Explorer's "Send to > Compressed (zipped) folder" (zipfldr.dll): copy into an empty ZIP.
        [IO.File]::WriteAllBytes($Target, [byte[]](80, 75, 5, 6 + (,0 * 18)))
        $shell = New-Object -ComObject Shell.Application
        $zip = $shell.NameSpace($Target)
        $zip.CopyHere($Source, 4 + 16 + 1024)   # no progress UI, yes to all, no error UI
        # CopyHere returns at once; the copy runs on its own thread. Wait for the entry, then
        # until the ZIP can be opened exclusively (zipfldr keeps it open while writing).
        $deadline = (Get-Date).AddHours(3)
        while ($zip.Items().Count -lt 1) {
            if ((Get-Date) -gt $deadline) { throw 'explorer-zip: no entry after 3 hours' }
            Start-Sleep -Milliseconds 50
        }
        while ($true) {
            try { $f = [IO.File]::Open($Target, 'Open', 'ReadWrite', 'None'); $f.Close(); break }
            catch { if ((Get-Date) -gt $deadline) { throw 'explorer-zip: still writing after 3 hours' }; Start-Sleep -Milliseconds 50 }
        }
    }
    'explorer-unzip' {
        # Extract with Explorer (verification of Deflate64 archives, which Python cannot read).
        New-Item -ItemType Directory -Force -Path $Target | Out-Null
        $shell = New-Object -ComObject Shell.Application
        $want = $shell.NameSpace($Source).Items().Count
        $shell.NameSpace($Target).CopyHere($shell.NameSpace($Source).Items(), 4 + 16 + 1024)
        $deadline = (Get-Date).AddHours(3)
        while ((Get-ChildItem -LiteralPath $Target -Force).Count -lt $want) {
            if ((Get-Date) -gt $deadline) { throw 'explorer-unzip: timed out' }; Start-Sleep -Milliseconds 200 }
        foreach ($f in Get-ChildItem -LiteralPath $Target -Recurse -File) {
            while ($true) { try { $h = [IO.File]::Open($f.FullName, 'Open', 'Read', 'None'); $h.Close(); break }
                            catch { if ((Get-Date) -gt $deadline) { throw 'explorer-unzip: timed out' }; Start-Sleep -Milliseconds 200 } }
        }
    }
    default { throw "unknown method $Method" }
}
$sw.Stop()
"SECONDS {0:F3}" -f $sw.Elapsed.TotalSeconds
