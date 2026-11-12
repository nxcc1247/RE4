# Run only after the C3 game test, with DBI/MTP reconnected.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][switch]$Disable)
$ErrorActionPreference = 'Stop'
if (-not $Disable) { throw 'Pass -Disable to turn off only the known C3 patch' }
$root = 'D:\RE4\work\codex\mtp-c3-20261105'
$buildId = '82C2A04A21D3E0B850F273D4149C9003'
$expectedHash = '9714B89256DEA533EB5570495FB90226D5BA562222CA97795D0B16C1AAE6A2BB'
$s = New-Object -ComObject Shell.Application
$sw = @($s.Namespace(17).Items() | Where-Object {$_.Name -eq 'Switch'})
if ($sw.Count -ne 1) { throw 'Reconnect Switch DBI/MTP first' }
$sd = @($sw[0].GetFolder.Items() | Where-Object {$_.Name -like '*SD Card*' -and $_.Name -notlike '*install*'})
if ($sd.Count -ne 1) { throw 'Expected one SD Card' }
function TargetFolder {
    $f = $sd[0].GetFolder
    foreach ($part in @('atmosphere','exefs_patches','RE4-C3-CameraHorizontalSign')) {
        $x = @($f.Items() | Where-Object {$_.Name -eq $part -and $_.IsFolder})
        if ($x.Count -ne 1) { throw "Missing or ambiguous folder $part" }
        $f = $x[0].GetFolder
    }
    return $f
}
function Readback($item, [string]$label) {
    $path = Join-Path $root ($label + '-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $path | Out-Null
    $s.Namespace($path).CopyHere($item,0x414)
    $files=@()
    for ($i=0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 250
        $files=@(Get-ChildItem -LiteralPath $path -File)
        if ($files.Count -eq 1 -and $files[0].Length -eq 16) { break }
    }
    if ($files.Count -ne 1) { throw 'Readback failed' }
    if ((Get-FileHash -LiteralPath $files[0].FullName -Algorithm SHA256).Hash -ne $expectedHash) { throw 'Unexpected C3 file contents' }
    return $files[0]
}
$dst = TargetFolder
$active=@($dst.Items() | Where-Object {-not $_.IsFolder -and ($_.Name -eq $buildId -or $_.Name -eq ($buildId+'.ips'))})
if ($active.Count -ne 1) { throw 'Expected exactly one active C3 IPS; inspect before changing anything' }
$before = Readback $active[0] 'rollback-before'
if ($before.Name -ne ($buildId+'.ips')) { throw 'Unexpected actual filename' }
# Prefix makes the filename fail the loader hex-build-id check even if MTP preserves/appends .ips.
$disabledName = '_disabled_C3_' + $buildId
if (@($dst.Items() | Where-Object {$_.Name -like ($disabledName+'*')}).Count -gt 0) { throw 'Disabled-name collision' }
$active[0].Name = $disabledName
Start-Sleep -Milliseconds 900
$dst = TargetFolder
if (@($dst.Items() | Where-Object {$_.Name -eq $buildId -or $_.Name -eq ($buildId+'.ips')}).Count -ne 0) { throw 'Active filename still exists' }
$disabled=@($dst.Items() | Where-Object {$_.Name -like ($disabledName+'*') -and -not $_.IsFolder})
if ($disabled.Count -ne 1) { throw 'Disabled patch not found uniquely' }
$after = Readback $disabled[0] 'rollback-after'
if ($after.Name -notlike '_disabled_C3_*') { throw 'Actual disabled name does not have expected prefix' }
$result=[pscustomobject]@{DisabledAt=(Get-Date).ToString('o');ActualFileName=$after.Name;SHA256=$expectedHash;Readback=$after.FullName;ExistingGyroChanged=$false;Status='C3 disabled; restart game for baseline control'}
$result | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'rollback.json') -Encoding utf8
$result | ConvertTo-Json
