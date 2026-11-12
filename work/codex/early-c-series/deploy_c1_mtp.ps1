$ErrorActionPreference = 'Stop'
$root = 'D:\RE4\work\codex\mtp-c1-20261105'
$buildId = '82C2A04A21D3E0B850F273D4149C9003'
$patchName = $buildId + '.ips'
$patchDirName = 'RE4-C1-ForwardTurnSign'
$localFile = 'D:\RE4\mods\c1-forward-turn-sign\82C2A04A21D3E0B850F273D4149C9003.ips'
$expectedHash = '46B5D6DAD0DD13C296A7577A5C26ED0AE97BDE96BCD5BE70D0DDE3F287DD95C7'
if ((Get-FileHash -LiteralPath $localFile -Algorithm SHA256).Hash -ne $expectedHash) { throw 'Local IPS hash mismatch' }
if (Test-Path -LiteralPath (Join-Path $root 'deployment.json')) { throw 'Deployment record exists; inspect instead of repeating' }
$s = New-Object -ComObject Shell.Application
$sw = @($s.Namespace(17).Items() | Where-Object {$_.Name -eq 'Switch'})
if ($sw.Count -ne 1) { throw 'Expected exactly one Switch' }
$sd = @($sw[0].GetFolder.Items() | Where-Object {$_.Name -like '*SD Card*' -and $_.Name -notlike '*install*'})
if ($sd.Count -ne 1) { throw 'Expected exactly one SD Card' }
function Folder([string[]]$parts) {
    $f = $sd[0].GetFolder
    foreach ($part in $parts) {
        $x = @($f.Items() | Where-Object {$_.Name -eq $part -and $_.IsFolder})
        if ($x.Count -ne 1) { throw "Missing or ambiguous folder $part" }
        $f = $x[0].GetFolder
    }
    return $f
}
$ep = Folder @('atmosphere','exefs_patches')
$existingDir = @($ep.Items() | Where-Object {$_.Name -eq $patchDirName})
if ($existingDir.Count -gt 0) { throw 'Target patch directory already exists; inspect contents first' }
$ep.NewFolder($patchDirName)
Start-Sleep -Milliseconds 900
$dst = Folder @('atmosphere','exefs_patches',$patchDirName)
if (@($dst.Items()).Count -ne 0) { throw 'New target directory is not empty' }
$src = $s.Namespace((Split-Path -Parent $localFile)).ParseName($patchName)
if (-not $src) { throw 'Cannot resolve source IPS' }
$dst.CopyHere($src, 0x414)
$remote = @()
for ($i=0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    $dst = Folder @('atmosphere','exefs_patches',$patchDirName)
    $remote = @($dst.Items() | Where-Object { -not $_.IsFolder -and ($_.Name -eq $buildId -or $_.Name -eq $patchName) })
    if ($remote.Count -eq 1) { break }
}
if ($remote.Count -ne 1) { throw 'Uploaded patch not found uniquely' }
$readback = Join-Path $root 'deployed-readback'
if (Test-Path -LiteralPath $readback) { throw 'Readback directory already exists' }
New-Item -ItemType Directory -Path $readback | Out-Null
$s.Namespace($readback).CopyHere($remote[0], 0x414)
$files = @()
for ($i=0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    $files = @(Get-ChildItem -LiteralPath $readback -File)
    if ($files.Count -eq 1 -and $files[0].Length -eq 23) { break }
}
if ($files.Count -ne 1 -or $files[0].Name -ne $patchName) { throw 'Readback missing or actual filename incorrect' }
$hash = (Get-FileHash -LiteralPath $files[0].FullName -Algorithm SHA256).Hash
if ($hash -ne $expectedHash) { throw 'READBACK HASH MISMATCH; do not launch game' }
$result = [pscustomobject]@{
    DeployedAt=(Get-Date).ToString('o'); RemotePath="SD:/atmosphere/exefs_patches/$patchDirName/$patchName"
    LocalFile=$localFile; ReadbackFile=$files[0].FullName; Bytes=$files[0].Length
    SHA256=$hash; HashVerified=$true; ExistingPatchesChanged=$false
    HardwareTest='pending'; Rollback='Rename only the C1 IPS to a filename ending in .bak; leave re4motion unchanged'
}
$result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'deployment.json') -Encoding utf8
$result | ConvertTo-Json -Depth 4
