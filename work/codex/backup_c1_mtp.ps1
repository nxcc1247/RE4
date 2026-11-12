$ErrorActionPreference = 'Stop'
$root = 'D:\RE4\work\codex\mtp-c1-20261105'
if (Test-Path -LiteralPath (Join-Path $root 'inventory.json')) { throw 'Inventory already exists; inspect before repeating.' }
New-Item -ItemType Directory -Path $root -Force | Out-Null
$s = New-Object -ComObject Shell.Application
$sw = @($s.Namespace(17).Items() | Where-Object { $_.Name -eq 'Switch' })
if ($sw.Count -ne 1) { throw 'Expected exactly one connected Switch' }
$sd = @($sw[0].GetFolder.Items() | Where-Object { $_.Name -like '*SD Card*' -and $_.Name -notlike '*install*' })
if ($sd.Count -ne 1) { throw 'Expected exactly one SD Card' }
function Folder([string[]]$parts) {
    $f = $sd[0].GetFolder
    foreach ($part in $parts) {
        $x = @($f.Items() | Where-Object { $_.Name -eq $part -and $_.IsFolder })
        if ($x.Count -ne 1) { throw "Missing or ambiguous folder: $part" }
        $f = $x[0].GetFolder
    }
    return $f
}
$ep = Folder @('atmosphere','exefs_patches')
$rows = @()
foreach ($dir in @($ep.Items() | Where-Object {$_.IsFolder})) {
    foreach ($item in @($dir.GetFolder.Items())) {
        if ($item.IsFolder -or $item.Name -notmatch '^82C2A04A21D3E0B850F273D4149C9003') { continue }
        $sub = Join-Path $root ('backup-' + $rows.Count)
        New-Item -ItemType Directory -Path $sub | Out-Null
        $s.Namespace($sub).CopyHere($item, 0x414)
        $got = @()
        for ($attempt=0; $attempt -lt 40; $attempt++) {
            Start-Sleep -Milliseconds 250
            $got = @(Get-ChildItem -LiteralPath $sub -File)
            if ($got.Count -eq 1 -and $got[0].Length -gt 0) { break }
        }
        if ($got.Count -ne 1 -or $got[0].Length -le 0) { throw "Readback failed for $($dir.Name)/$($item.Name)" }
        Start-Sleep -Milliseconds 400
        $rows += [pscustomobject]@{
            RemoteDirectory=$dir.Name; DisplayName=$item.Name
            ReportedExtension=$item.ExtendedProperty('System.FileExtension')
            ActualFileName=$got[0].Name; BackupPath=$got[0].FullName
            Size=$got[0].Length; SHA256=(Get-FileHash -LiteralPath $got[0].FullName -Algorithm SHA256).Hash
        }
    }
}
$rows | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'inventory.json') -Encoding utf8
$rows | ConvertTo-Json -Depth 4
