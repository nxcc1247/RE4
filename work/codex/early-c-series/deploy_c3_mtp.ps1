$ErrorActionPreference = 'Stop'
$root = 'D:\RE4\work\codex\mtp-c3-20261105'
$buildId = '82C2A04A21D3E0B850F273D4149C9003'
$patchName = $buildId + '.ips'
$patchDirName = 'RE4-C3-CameraHorizontalSign'
$localFile = 'D:\RE4\mods\c3-camera-horizontal-sign\82C2A04A21D3E0B850F273D4149C9003.ips'
$expectedHash = '9714B89256DEA533EB5570495FB90226D5BA562222CA97795D0B16C1AAE6A2BB'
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

New-Item -ItemType Directory -Path $root -Force | Out-Null
$inventory = @()
foreach ($existingFolder in @($ep.Items() | Where-Object {$_.IsFolder})) {
    foreach ($candidate in @($existingFolder.GetFolder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -like ($buildId+'*')})) {
        $backupDir = Join-Path $root ('preflight-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $backupDir | Out-Null
        $s.Namespace($backupDir).CopyHere($candidate, 0x414)
        $backupFiles = @()
        for ($poll=0; $poll -lt 40; $poll++) {
            Start-Sleep -Milliseconds 250
            $backupFiles = @(Get-ChildItem -LiteralPath $backupDir -File)
            if ($backupFiles.Count -eq 1 -and $backupFiles[0].Length -gt 0) { break }
        }
        if ($backupFiles.Count -ne 1 -or $backupFiles[0].Length -le 0) { throw 'Existing patch readback failed' }
        $f = $backupFiles[0]
        $existingHash = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
        $validName = ($f.Extension -ieq '.ips' -and $f.BaseName -match '^[0-9a-fA-F]+$')
        if ($validName -and $existingHash -ne '6FB8EBF8594CBFE678E4660C22F4A0C62E63CEE10CEE3429CFC04CFD9C5B60B4') {
            throw ('Unreviewed active patch: ' + $existingFolder.Name + '/' + $f.Name)
        }
        $inventory += [pscustomobject]@{Folder=$existingFolder.Name;ActualName=$f.Name;SHA256=$existingHash;ValidBuildName=$validName;Readback=$f.FullName}
    }
}
$inventory | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'preflight.json') -Encoding utf8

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
    if ($files.Count -eq 1 -and $files[0].Length -eq 16) { break }
}
if ($files.Count -ne 1 -or $files[0].Name -ne $patchName) { throw 'Readback missing or actual filename incorrect' }
$hash = (Get-FileHash -LiteralPath $files[0].FullName -Algorithm SHA256).Hash
if ($hash -ne $expectedHash) { throw 'READBACK HASH MISMATCH; do not launch game' }
$result = [pscustomobject]@{
    DeployedAt=(Get-Date).ToString('o'); RemotePath="SD:/atmosphere/exefs_patches/$patchDirName/$patchName"
    LocalFile=$localFile; ReadbackFile=$files[0].FullName; Bytes=$files[0].Length
    SHA256=$hash; HashVerified=$true; ExistingPatchesChanged=$false
    HardwareTest='pending'; Rollback='Rename only the C3 IPS to a filename ending in .bak; leave re4motion unchanged'
}
$result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'deployment.json') -Encoding utf8
$result | ConvertTo-Json -Depth 4
