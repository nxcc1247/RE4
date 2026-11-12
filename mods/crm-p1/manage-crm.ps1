[CmdletBinding()]
param(
    [ValidateSet('Install','Rollback','Status')][string]$Action = 'Status',
    [switch]$ValidateOnly,
    [string]$RecordRoot = 'D:\RE4\work\codex\crm-batch\deployments'
)
$ErrorActionPreference = 'Stop'
$bundle = $PSScriptRoot
$manifestPath = Join-Path $bundle 'manifest.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$buildId = '82C2A04A21D3E0B850F273D4149C9003'
$folderName = 'RE4-CRM-P1'
$patchName = $buildId + '.ips'
$localPatch = Join-Path $bundle $patchName
if ($manifest.build_id -ne $buildId -or $manifest.offline_verified -ne $true) { throw 'Manifest is not validated for this build' }
$patchHash = (Get-FileHash -LiteralPath $localPatch -Algorithm SHA256).Hash.ToLowerInvariant()
if ($patchHash -ne $manifest.patch_sha256 -or (Get-Item -LiteralPath $localPatch).Length -ne $manifest.patch_size) { throw 'Local patch identity mismatch' }
$known = @{
    '6fb8ebf8594cbfe678e4660c22f4a0c62e63cee10cee3429cfc04cfd9c5b60b4' = 'gyro'
    '46b5d6dad0dd13c296a7577a5c26ed0ae97bde96bcd5be70d0dde3f287dd95c7' = 'C1'
    '46a820ed52e81bf7c4a01176404f06770528e75347b7849fed7e1d216b9e5b5b' = 'C2'
    '9714b89256dea533eb5570495fb90226d5ba562222ca97795d0b16c1aae6a2bb' = 'C3'
}
$known[$patchHash] = 'CRM-P1'
if ($ValidateOnly) {
    [pscustomobject]@{Validated=$true;BuildId=$buildId;SHA256=$patchHash;Bytes=$manifest.patch_size;OfflineTests=$true;HardwareVerified=$manifest.hardware_verified} | ConvertTo-Json
    return
}

$recordBase = [System.IO.Path]::GetFullPath($RecordRoot)
New-Item -ItemType Directory -Path $recordBase -Force | Out-Null
$shellMtp = New-Object -ComObject Shell.Application
$switches = @($shellMtp.Namespace(17).Items() | Where-Object {$_.Name -eq 'Switch'})
if ($switches.Count -ne 1) { throw 'Connect Switch DBI > Run MTP responder first. No device files have changed.' }
$cards = @($switches[0].GetFolder.Items() | Where-Object {$_.Name -like '*SD Card*' -and $_.Name -notlike '*install*'})
if ($cards.Count -ne 1) { throw 'Expected exactly one Switch SD Card' }
function Get-Folder([string[]]$Parts) {
    $folder = $cards[0].GetFolder
    foreach ($part in $Parts) {
        for ($attempt=0; $attempt -lt 40; $attempt++) {
            $matches = @($folder.Items() | Where-Object {$_.Name -eq $part -and $_.IsFolder})
            if ($matches.Count -ne 0) { break }
            Start-Sleep -Milliseconds 250
        }
        if ($matches.Count -ne 1) { throw "Missing or ambiguous SD folder: $part" }
        $folder = $matches[0].GetFolder
    }
    return $folder
}
$patchRoot = Get-Folder @('atmosphere','exefs_patches')
$runDir = Join-Path $recordBase ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $runDir | Out-Null
function Read-Back($Item, [string]$ExpectedHash = '') {
    $destination = Join-Path $runDir ('readback-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $destination | Out-Null
    $shellMtp.Namespace($destination).CopyHere($Item,0x414)
    $previousHash = ''
    for ($attempt=0; $attempt -lt 40; $attempt++) {
        Start-Sleep -Milliseconds 250
        $files = @(Get-ChildItem -LiteralPath $destination -File)
        if ($files.Count -ne 1 -or $files[0].Length -le 0) { continue }
        try { $hash = (Get-FileHash -LiteralPath $files[0].FullName -Algorithm SHA256).Hash.ToLowerInvariant() } catch { continue }
        if (($ExpectedHash -and $hash -eq $ExpectedHash) -or (-not $ExpectedHash -and $hash -eq $previousHash)) {
            return [pscustomobject]@{File=$files[0].FullName;Name=$files[0].Name;BaseName=$files[0].BaseName;Extension=$files[0].Extension;SHA256=$hash;Bytes=$files[0].Length}
        }
        $previousHash = $hash
    }
    throw 'MTP readback did not reach the expected hash or stable content'
}
function Find-Item($Folder, [string]$DisplayName) {
    $names = @($DisplayName)
    if ($DisplayName.EndsWith('.ips',[System.StringComparison]::OrdinalIgnoreCase)) { $names += $DisplayName.Substring(0,$DisplayName.Length-4) }
    else { $names += $DisplayName+'.ips' }
    for ($attempt=0; $attempt -lt 40; $attempt++) {
        $items = @($Folder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -in $names})
        if ($items.Count -ne 0) { break }
        Start-Sleep -Milliseconds 250
    }
    if ($items.Count -ne 1) { throw "Expected one patch item: $DisplayName" }
    return $items[0]
}
function Rename-Verified($Item, [string[]]$FolderParts, [string]$TargetActualName, [string]$ExpectedHash) {
    $before = Read-Back $Item $ExpectedHash
    if ($Item.Name -eq $before.Name) { $renameTo=$TargetActualName }
    elseif ($Item.Name -eq $before.BaseName) { $renameTo=[System.IO.Path]::GetFileNameWithoutExtension($TargetActualName) }
    else { throw 'Cannot safely determine MTP extension display behavior' }
    $Item.Name=$renameTo
    $copy=Read-Back (Find-Item (Get-Folder $FolderParts) $TargetActualName) $ExpectedHash
    if ($copy.Name -cne $TargetActualName) { throw 'Renamed actual filename mismatch' }
    return $copy
}
function Is-ModulePatch($Copy) {
    # Atmosphere patcher_api.cpp: even hex name, at most 32 bytes, padded with
    # trailing zeroes, then exact comparison. Only lowercase .ips is accepted.
    return ($Copy.Extension -ceq '.ips' -and $Copy.BaseName -match '^[0-9a-fA-F]{2,64}$' -and
            $Copy.BaseName.Length % 2 -eq 0 -and $Copy.BaseName.PadRight(64,'0') -ieq $buildId.PadRight(64,'0'))
}
function Inventory {
    $result = @()
    foreach ($folder in @($patchRoot.Items() | Where-Object {$_.IsFolder})) {
        foreach ($item in @($folder.GetFolder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -like ('*'+$buildId+'*')})) {
            $copy = Read-Back $item
            $active = Is-ModulePatch $copy
            $kind = $known[$copy.SHA256]
            if (-not $kind) { $kind = 'unknown' }
            $result += [pscustomobject]@{Folder=$folder.Name;DisplayName=$item.Name;ActualName=$copy.Name;SHA256=$copy.SHA256;Bytes=$copy.Bytes;Kind=$kind;Active=$active;Backup=$copy.File}
        }
    }
    return $result
}

function Write-Atomic([string]$Path,[string]$Content) {
    $temporary=$Path+'.tmp-'+[guid]::NewGuid().ToString('N')
    [System.IO.File]::WriteAllText($temporary,$Content,[System.Text.UTF8Encoding]::new($false))
    if (Test-Path -LiteralPath $Path) { [System.IO.File]::Replace($temporary,$Path,[NullString]::Value) }
    else { [System.IO.File]::Move($temporary,$Path) }
}
function Write-Receipt {
    Write-Atomic $script:receiptPath ($script:receipt | ConvertTo-Json -Depth 10)
}
function Load-LatestReceipt {
    $script:receiptPath = [System.IO.Path]::GetFullPath((Get-Content -LiteralPath $latestPath -Raw).Trim())
    if (-not $script:receiptPath.StartsWith($recordBase.TrimEnd('\')+'\',[System.StringComparison]::OrdinalIgnoreCase)) { throw 'Receipt path is outside the record directory' }
    $script:receipt = Get-Content -LiteralPath $script:receiptPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($script:receipt.BuildId -ne $buildId -or $script:receipt.Id -notmatch '^[0-9a-f]{32}$') { throw 'Receipt identity mismatch' }
}
function Restore-Entry($Entry) {
    $folder = Get-Folder @('atmosphere','exefs_patches',$Entry.Folder)
    $originalBase=[System.IO.Path]::GetFileNameWithoutExtension($Entry.OriginalActualName)
    $already = @($folder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -in @($originalBase,$Entry.OriginalActualName)})
    if ($already.Count -eq 1) {
        $copy = Read-Back $already[0] $Entry.SHA256
        if ($copy.Name -ne $Entry.OriginalActualName) { throw 'Restored filename does not match original' }
        return
    }
    if ($already.Count -ne 0) { throw 'Restore target collision' }
    $item = Find-Item $folder $Entry.DisabledDisplayName
    $null=Rename-Verified $item @('atmosphere','exefs_patches',$Entry.Folder) $Entry.OriginalActualName $Entry.SHA256
}
function Disable-Entry($Entry) {
    $folder=Get-Folder @('atmosphere','exefs_patches',$Entry.Folder)
    $disabledActual=$Entry.DisabledDisplayName+'.ips'
    $off=@($folder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -in @($Entry.DisabledDisplayName,$disabledActual)})
    $originalBase=[System.IO.Path]::GetFileNameWithoutExtension($Entry.OriginalActualName)
    $original=@($folder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -in @($originalBase,$Entry.OriginalActualName)})
    if ($off.Count -eq 1 -and $original.Count -eq 0) {
        $copy=Read-Back $off[0] $Entry.SHA256
        if ($copy.Name -cne $disabledActual) { throw 'Disabled actual filename mismatch' }
    } elseif ($off.Count -eq 0 -and $original.Count -eq 1) {
        $null=Rename-Verified $original[0] @('atmosphere','exefs_patches',$Entry.Folder) $disabledActual $Entry.SHA256
    } else { throw 'Missing or conflicting original/disabled patch during recovery' }
    $Entry.Confirmed=$true
    Write-Receipt
}
function Disable-Own {
    $folderMatches = @($patchRoot.Items() | Where-Object {$_.Name -eq $folderName -and $_.IsFolder})
    if ($folderMatches.Count -eq 0) { return }
    $folder = $folderMatches[0].GetFolder
    $active = @($folder.Items() | Where-Object {-not $_.IsFolder -and ($_.Name -eq $buildId -or $_.Name -eq $patchName)})
    if ($active.Count -gt 1) { throw 'Ambiguous CRM patch during rollback' }
    if ($active.Count -eq 1) {
        $copy = Read-Back $active[0]
        if ($copy.Name -ne $patchName) { throw 'Unexpected CRM actual filename' }
        if ($copy.SHA256 -ne $script:receipt.PatchSHA256) { throw 'CRM content changed since install; refusing automatic rollback' }
        $offName = '_disabled_CRM1_' + $script:receipt.Id.Substring(0,8) + '_' + $buildId
        if (@($folder.Items() | Where-Object {$_.Name -like ($offName+'*')}).Count) { throw 'CRM disabled-name collision' }
        $null=Rename-Verified $active[0] @('atmosphere','exefs_patches',$folderName) ($offName+'.ips') $script:receipt.PatchSHA256
    }
    $folder = Get-Folder @('atmosphere','exefs_patches',$folderName)
    if (@($folder.Items() | Where-Object {$_.Name -eq $buildId -or $_.Name -eq $patchName}).Count) { throw 'CRM is still active; gyro must not be restored' }
}
function Restore-Baseline {
    Disable-Own
    # First refuse external or concurrent changes, including CRM under a second
    # folder. Then finish disabling only diagnostics listed in this receipt.
    foreach ($current in @(Inventory | Where-Object {$_.Active})) {
        $allowed=@($script:receipt.Disabled | Where-Object {
            $_.Folder -eq $current.Folder -and $_.OriginalActualName -eq $current.ActualName -and $_.SHA256 -eq $current.SHA256
        })
        if ($allowed.Count -ne 1) { throw 'Another active patch remains; gyro restore blocked to avoid overlap' }
    }
    foreach ($entry in @($script:receipt.Disabled)) {
        if ($entry.Kind -in @('C1','C2','C3')) { Disable-Entry $entry }
    }
    foreach ($current in @(Inventory | Where-Object {$_.Active})) {
        if ($current.Kind -ne 'gyro') { throw 'A conflicting patch is still active; gyro restore blocked' }
    }
    # Diagnostic reversals intentionally stay disabled. Only restore gyro that
    # this exact transaction disabled, verified against its backed-up content.
    foreach ($entry in @($script:receipt.Disabled)) {
        if ($entry.Kind -eq 'gyro') { Restore-Entry $entry }
    }
    $script:receipt.State = 'baseline-restored'
    $script:receipt.RestoredAt = (Get-Date).ToString('o')
    Write-Receipt
}

$inventory = @(Inventory)
$inventory | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $runDir 'inventory.json') -Encoding UTF8
if ($Action -eq 'Status') { $inventory | Select-Object Folder,ActualName,Kind,Active,SHA256 | ConvertTo-Json -Depth 4; return }
$latestPath = Join-Path $recordBase 'latest-receipt.txt'
if ($Action -eq 'Rollback') {
    if (-not (Test-Path -LiteralPath $latestPath)) { throw 'No installation receipt; refusing to guess a restore plan' }
    Load-LatestReceipt
    Restore-Baseline
    [pscustomobject]@{Status='Baseline restored and read back';Gyro='Restored if originally active';Diagnostics='Remain disabled';Receipt=$script:receiptPath} | ConvertTo-Json
    return
}

$active = @($inventory | Where-Object {$_.Active})
if (@($active | Where-Object {$_.Kind -eq 'unknown'}).Count) { throw 'Unreviewed active RE4 patch. No device changes made; inspect inventory.json.' }
$ownActive = @($active | Where-Object {$_.Kind -eq 'CRM-P1'})
if (Test-Path -LiteralPath $latestPath) {
    Load-LatestReceipt
    if ($script:receipt.State -ne 'baseline-restored') {
        if ($script:receipt.State -eq 'installed-and-readback-verified' -and $script:receipt.PatchSHA256 -eq $patchHash -and
            $ownActive.Count -eq 1 -and $active.Count -eq 1 -and $ownActive[0].Folder -eq $folderName -and $ownActive[0].ActualName -ceq $patchName) {
            [pscustomobject]@{Status='Already installed and readback verified';SHA256=$patchHash;Receipt=$script:receiptPath} | ConvertTo-Json
            return
        }
        throw 'Previous transaction is not restored. Run -Action Rollback first; its receipt has been preserved.'
    }
}
if ($ownActive.Count -eq 1 -and $active.Count -eq 1 -and $ownActive[0].Folder -eq $folderName) {
    throw 'CRM is active without a matching installation receipt; refusing to lose its restoration plan'
}
if ($ownActive.Count) { throw 'CRM is already active alongside another patch; use the saved rollback before reinstalling' }
$id = [guid]::NewGuid().ToString('N')
$script:receiptPath = Join-Path $runDir 'receipt.json'
$script:receipt = [ordered]@{Id=$id;BuildId=$buildId;PatchSHA256=$patchHash;State='prepared';CreatedAt=(Get-Date).ToString('o');Disabled=@();StageName=('_staged_CRM1_'+$id.Substring(0,8)+'_'+$buildId);RestoredAt=$null}
foreach ($entry in $active) {
    $disabled='_disabled_CRM1_'+$id.Substring(0,8)+'_'+$script:receipt.Disabled.Count+'_'+$buildId
    $script:receipt.Disabled += [pscustomobject]@{Folder=$entry.Folder;Kind=$entry.Kind;SHA256=$entry.SHA256;OriginalDisplayName=$entry.DisplayName;OriginalActualName=$entry.ActualName;DisabledDisplayName=$disabled;Backup=$entry.Backup;Confirmed=$false}
}
Write-Receipt
Write-Atomic $latestPath $script:receiptPath
try {
    $folderMatches = @($patchRoot.Items() | Where-Object {$_.Name -eq $folderName -and $_.IsFolder})
    if ($folderMatches.Count -eq 0) { $patchRoot.NewFolder($folderName); Start-Sleep -Milliseconds 700 }
    if ($folderMatches.Count -gt 1) { throw 'Ambiguous CRM folder' }
    $destination = Get-Folder @('atmosphere','exefs_patches',$folderName)
    $stageDir = Join-Path $runDir 'staging'
    New-Item -ItemType Directory -Path $stageDir | Out-Null
    $stageFileName = $script:receipt.StageName+'.ips'
    $stageFile = Join-Path $stageDir $stageFileName
    Copy-Item -LiteralPath $localPatch -Destination $stageFile
    $destination.CopyHere($shellMtp.Namespace($stageDir).ParseName($stageFileName),0x414)
    Start-Sleep -Milliseconds 700
    $stageItem = Find-Item (Get-Folder @('atmosphere','exefs_patches',$folderName)) $script:receipt.StageName
    $stageCopy = Read-Back $stageItem $patchHash
    if ($stageCopy.Name -ne $stageFileName) { throw 'Staging filename changed unexpectedly' }
    $script:receipt.State = 'staged-and-verified'; Write-Receipt

    foreach ($entry in @($script:receipt.Disabled)) { Disable-Entry $entry }
    if (@(Inventory | Where-Object {$_.Active}).Count) { throw 'A patch became active during install; refusing to enable CRM' }
    # All known conflicts are now disabled. Enable only the verified staged IPS.
    $destination = Get-Folder @('atmosphere','exefs_patches',$folderName)
    $stageItem = Find-Item $destination $script:receipt.StageName
    $final=Rename-Verified $stageItem @('atmosphere','exefs_patches',$folderName) $patchName $patchHash
    $finalActive=@(Inventory | Where-Object {$_.Active})
    if ($finalActive.Count -ne 1 -or $finalActive[0].Folder -ne $folderName -or $finalActive[0].SHA256 -ne $patchHash) { throw 'Final active patch set mismatch' }
    $script:receipt.State='installed-and-readback-verified'
    $script:receipt['InstalledAt']=(Get-Date).ToString('o')
    Write-Receipt
    [pscustomobject]@{Status='Installed and readback verified';RemotePath="SD:/atmosphere/exefs_patches/$folderName/$patchName";SHA256=$patchHash;Bytes=$final.Bytes;Receipt=$script:receiptPath;HardwareTest='pending'} | ConvertTo-Json
} catch {
    $failure = $_.Exception.Message
    try {
        Restore-Baseline
        throw ('Install failed; baseline recovery verified: '+$failure)
    } catch {
        if ($_.Exception.Message -like 'Install failed; baseline recovery verified:*') { throw }
        throw ('Install failed: '+$failure+'. Recovery also failed: '+$_.Exception.Message+'. Do not start RE4; inspect '+$script:receiptPath)
    }
}
