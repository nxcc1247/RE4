[CmdletBinding()]
param(
    [ValidateSet('Install','Rollback','Status')][string]$Action='Status',
    [switch]$ValidateOnly,
    [string]$ManifestPath='',
    [string]$ExpectedBaselineReceipt='',
    [string]$RecordRoot='D:\RE4\work\codex\crm-p3-r6\deployments'
)
$ErrorActionPreference='Stop'
if (-not $ManifestPath) { $ManifestPath=Join-Path $PSScriptRoot 'manifest.json' }
$ids=[ordered]@{
    main='82C2A04A21D3E0B850F273D4149C900300000000000000000000000000000000'
    sdk='F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C000000000000000000000000'
    subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000'
    rtld='E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000'
}
$folderName='RE4-CRM-P3R6'
$activationOrder=@('rtld','sdk','subsdk0','main')
$disableOrder=@('main','subsdk0','sdk','rtld')
# Reviewed hashes are module-specific. A manifest cannot authorize an unknown
# installed patch. P2 is the verified fallback; never restore old main alongside it.
$known=@{
 'main/46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e'='CRM-P2'
 'main/6fb8ebf8594cbfe678e4660c22f4a0c62e63cee10cee3429cfc04cfd9c5b60b4'='gyro-main-IPS32'
 'main/717a18039a2285929bfdedc15f3be38bbd4ae9ae51c7120848ffe187991ef1d3'='gyro-main-IPS'
 'sdk/c2f3f0ba8802c27212e79cb7837766dc36a5c4a17d907ae576d910b093279e0f'='gyro-sdk'
 'subsdk0/f2079c296e420baf2ee7cb141b471f18304cadbc3f32a8e1235ef79de82fd85c'='gyro-subsdk0'
}
$oldHelperHashes=@{
 sdk='c2f3f0ba8802c27212e79cb7837766dc36a5c4a17d907ae576d910b093279e0f'
 subsdk0='f2079c296e420baf2ee7cb141b471f18304cadbc3f32a8e1235ef79de82fd85c'
}
function Assert-AllowedMultiplicity($Entries) {
    foreach($name in $ids.Keys) {
        $group=@($Entries | Where-Object {$_.Module -ceq $name})
        if($group.Count -le 1){continue}
        # Folder names such as _off_re4motion do not disable an IPS. Identical
        # reviewed legacy helper copies are safe to capture/disable/restore as
        # exact individual baseline entries. Main and new/old mixtures are not.
        if($name -cnotin @('sdk','subsdk0') -or @($group | Where-Object {$_.SHA256 -cne $oldHelperHashes[$name]}).Count){throw 'Multiple active patches for one module; only identical reviewed old helper copies are allowed'}
    }
}
function Get-ModuleName([string]$ActualName) {
    if ([IO.Path]::GetExtension($ActualName) -cne '.ips') { return $null }
    $stem=[IO.Path]::GetFileNameWithoutExtension($ActualName)
    if ($stem -notmatch '^[0-9a-fA-F]{2,64}$' -or $stem.Length%2) { return $null }
    foreach($name in $ids.Keys) { if ($stem.PadRight(64,'0') -ieq $ids[$name]) { return $name } }
    return $null
}
function Assert-Leaf([string]$Name) {
    if (-not $Name -or $Name -in @('.','..') -or $Name -match '[\\/:]' -or [IO.Path]::GetFileName($Name) -cne $Name) { throw 'Unsafe filename or folder in manifest/receipt' }
}
$ManifestPath=[IO.Path]::GetFullPath($ManifestPath)
$bundle=Split-Path $ManifestPath
$manifest=Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$manifestHash=(Get-FileHash -LiteralPath $ManifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($manifest.schema_version -ne 1 -or $manifest.id -cne $folderName -or $manifest.title_id -cne '010099A00BC1E000' -or $manifest.offline_verified -ne $true) { throw 'Manifest is not offline-verified for RE4 CRM P3' }
$modules=@($manifest.modules)
if ($modules.Count -ne 4) { throw 'Manifest requires exactly main, sdk, subsdk0 and rtld modules' }
$payloads=@{}
foreach($m in $modules) {
    if ($m.name -cnotin @('main','sdk','subsdk0','rtld') -or $payloads.ContainsKey($m.name) -or $m.module_id -cne $ids[$m.name]) { throw 'Manifest has duplicate or wrong module identity' }
    Assert-Leaf $m.patch_file
    if ((Get-ModuleName $m.patch_file) -cne $m.name -or $m.patch_sha256 -cnotmatch '^[0-9a-f]{64}$' -or $m.patch_size -lt 8) { throw 'Manifest patch filename/hash/size is invalid' }
    $path=Join-Path $bundle $m.patch_file
    $file=Get-Item -LiteralPath $path
    if ($file.PSIsContainer -or $file.Length -ne $m.patch_size -or (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $m.patch_sha256) { throw "Local payload identity mismatch: $($m.name)" }
    $bytes=[IO.File]::ReadAllBytes($path)
    $magic=[Text.Encoding]::ASCII.GetString($bytes,0,5)
    if ($magic -cne 'IPS32' -or [Text.Encoding]::ASCII.GetString($bytes,$bytes.Length-4,4) -cne 'EEOF') { throw "R6 payload is not complete IPS32" }
    $payloads[$m.name]=[pscustomobject]@{Name=$m.name;ModuleId=$m.module_id;File=$m.patch_file;Path=$path;SHA256=$m.patch_sha256;Bytes=[long]$m.patch_size}
    $known[$m.name+'/'+$m.patch_sha256]='CRM-P3R6'
}
if ($ValidateOnly) {
    [pscustomobject]@{Validated=$true;Manifest=$ManifestPath;ManifestSHA256=$manifestHash;Modules=@($payloads.Values);InventoryModuleIds=$ids;TransportOpened=$false} | ConvertTo-Json -Depth 6
    return
}
$recordBase=[IO.Path]::GetFullPath($RecordRoot)
New-Item -ItemType Directory -Path $recordBase -Force | Out-Null
$shellMtp=New-Object -ComObject Shell.Application
$devices=@($shellMtp.Namespace(17).Items() | Where-Object {$_.Name -eq 'Switch'})
if ($devices.Count -ne 1) { throw 'Connect Switch DBI > Run MTP responder. No device files changed.' }
$cards=@($devices[0].GetFolder.Items() | Where-Object {$_.Name -like '*SD Card*' -and $_.Name -notlike '*install*'})
if ($cards.Count -ne 1) { throw 'Expected exactly one Switch SD Card' }
function Get-Folder([string[]]$Parts) {
    $folder=$cards[0].GetFolder
    foreach($part in $Parts) {
        for($i=0;$i -lt 40;$i++) {
            $matches=@($folder.Items() | Where-Object {$_.IsFolder -and $_.Name -eq $part})
            if($matches.Count){break}; Start-Sleep -Milliseconds 250
        }
        if($matches.Count -ne 1){throw "Missing or ambiguous SD folder: $part"}
        $folder=$matches[0].GetFolder
    }
    return $folder
}
$patchRoot=Get-Folder @('atmosphere','exefs_patches')
$runDir=Join-Path $recordBase ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $runDir | Out-Null
function Read-Back($Item,[string]$ExpectedHash='') {
    $dest=Join-Path $runDir ('readback-'+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $dest | Out-Null
    $shellMtp.Namespace($dest).CopyHere($Item,0x414)
    $previous=''
    for($i=0;$i -lt 40;$i++) {
        Start-Sleep -Milliseconds 250
        $files=@(Get-ChildItem -LiteralPath $dest -File)
        if($files.Count -ne 1 -or $files[0].Length -le 0){continue}
        try{$hash=(Get-FileHash -LiteralPath $files[0].FullName -Algorithm SHA256).Hash.ToLowerInvariant()}catch{continue}
        if(($ExpectedHash -and $hash -ceq $ExpectedHash) -or (-not $ExpectedHash -and $hash -ceq $previous)) {
            return [pscustomobject]@{Name=$files[0].Name;BaseName=$files[0].BaseName;SHA256=$hash;Bytes=$files[0].Length;Backup=$files[0].FullName}
        }
        $previous=$hash
    }
    throw 'MTP readback did not reach expected hash or stable content'
}
function Matches-Name($Folder,[string]$ActualName) {
    $names=@($ActualName)
    if($ActualName.EndsWith('.ips',[StringComparison]::Ordinal)){ $names += $ActualName.Substring(0,$ActualName.Length-4) }
    # FAT/MTP names may collide without regard to case, even when Atmosphere
    # ignores uppercase .IPS. Never treat a case variant as a free target.
    return @($Folder.Items() | Where-Object {-not $_.IsFolder -and $_.Name -in $names})
}
function Find-Item($Folder,[string]$ActualName) {
    for($i=0;$i -lt 40;$i++) { $items=@(Matches-Name $Folder $ActualName); if($items.Count){break};Start-Sleep -Milliseconds 250 }
    if($items.Count -ne 1){throw "Missing or ambiguous patch item: $ActualName"}
    return $items[0]
}
function Rename-Verified($Item,[string]$FolderName,[string]$SourceActual,[string]$TargetActual,[string]$Hash) {
    $folder=Get-Folder @('atmosphere','exefs_patches',$FolderName)
    if(@(Matches-Name $folder $TargetActual).Count){throw 'Rename target already exists; overwrite prohibited'}
    $copy=Read-Back $Item $Hash
    if($copy.Name -cne $SourceActual){throw 'Source actual filename changed before rename'}
    if($Item.Name -ceq $copy.Name){$target=$TargetActual}
    elseif($Item.Name -ceq $copy.BaseName){$target=[IO.Path]::GetFileNameWithoutExtension($TargetActual)}
    else{throw 'Cannot determine MTP hidden-extension behavior safely'}
    $Item.Name=$target
    $after=Read-Back (Find-Item (Get-Folder @('atmosphere','exefs_patches',$FolderName)) $TargetActual) $Hash
    if($after.Name -cne $TargetActual){throw 'Renamed actual filename mismatch'}
    return $after
}
function Inventory {
    $result=@()
    foreach($folder in @($patchRoot.Items() | Where-Object {$_.IsFolder})) {
        foreach($item in @($folder.GetFolder.Items() | Where-Object {-not $_.IsFolder})) {
            # A live alias must match with an exposed or a hidden final extension.
            # Rename/restore still explicitly read their own physical backup files.
            $shown=[string]$item.Name
            if (-not ((Get-ModuleName $shown) -or (Get-ModuleName ($shown+'.ips')))) {continue}
            $copy=Read-Back $item
            $name=Get-ModuleName $copy.Name
            $kind=if($name){$known[$name+'/'+$copy.SHA256]}else{$null}
            if(-not $kind){$kind='unknown'}
            $result += [pscustomobject]@{Module=$name;Folder=$folder.Name;DisplayName=$item.Name;ActualName=$copy.Name;SHA256=$copy.SHA256;Bytes=$copy.Bytes;Kind=$kind;Active=[bool]$name;Backup=$copy.Backup}
        }
    }
    return $result
}
function Write-Atomic([string]$Path,[string]$Content) {
    $temp=$Path+'.tmp-'+[guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($temp,$Content,[Text.UTF8Encoding]::new($false))
    if(Test-Path -LiteralPath $Path){[IO.File]::Replace($temp,$Path,[NullString]::Value)}else{[IO.File]::Move($temp,$Path)}
}
function Write-Receipt {Write-Atomic $script:receiptPath ($script:receipt | ConvertTo-Json -Depth 12)}
$latestPath=Join-Path $recordBase 'latest-receipt.txt'
function Load-Receipt {
    $script:receiptPath=[IO.Path]::GetFullPath((Get-Content -LiteralPath $latestPath -Raw).Trim())
    if(-not $script:receiptPath.StartsWith($recordBase.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Receipt path outside record directory'}
    $script:receipt=Get-Content -LiteralPath $script:receiptPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if($script:receipt.SchemaVersion -ne 1 -or $script:receipt.Id -cnotmatch '^[0-9a-f]{32}$' -or $script:receipt.Bundle -cne $folderName){throw 'Receipt identity mismatch'}
    foreach($e in @($script:receipt.Baseline)) {
        Assert-Leaf $e.Folder;Assert-Leaf $e.ActualName;Assert-Leaf $e.DisabledName
        if((Get-ModuleName $e.ActualName) -cne $e.Module -or -not $known[$e.Module+'/'+$e.SHA256] -or $known[$e.Module+'/'+$e.SHA256] -eq 'CRM-P3R6'){throw 'Receipt baseline is not reviewed'}
    }
    foreach($e in @($script:receipt.Modules)) {
        Assert-Leaf $e.File;Assert-Leaf $e.StageName;Assert-Leaf $e.OffName
        if(-not $payloads.ContainsKey($e.Name) -or $e.ModuleId -cne $ids[$e.Name] -or $e.SHA256 -cne $payloads[$e.Name].SHA256 -or $e.File -cne $payloads[$e.Name].File){throw 'Receipt payload differs from this verified bundle'}
    }
    if(@($script:receipt.Modules).Count -ne $payloads.Count){throw 'Receipt payload module count mismatch'}
    foreach($name in $payloads.Keys){if(@($script:receipt.Modules | Where-Object {$_.Name -ceq $name}).Count -ne 1){throw 'Receipt has duplicate or missing payload modules'}}
    Assert-AllowedMultiplicity @($script:receipt.Baseline)
    foreach($e in @($script:receipt.Baseline)){
        if(@($script:receipt.Baseline | Where-Object {$_.Module -ceq $e.Module -and $_.Folder -ieq $e.Folder -and $_.ActualName -ieq $e.ActualName}).Count -ne 1){throw 'Duplicate physical baseline entry in receipt'}
    }
}
function Entry-Is($Current,$Entry) {return ($Current.Module -ceq $Entry.Module -and $Current.Folder -ceq $Entry.Folder -and $Current.ActualName -ceq $Entry.ActualName -and $Current.SHA256 -ceq $Entry.SHA256)}
function Own-Is($Current,$Entry) {return ($Current.Module -ceq $Entry.Name -and $Current.Folder -ieq $folderName -and $Current.ActualName -ceq $Entry.File -and $Current.SHA256 -ceq $Entry.SHA256)}
function Assert-TransactionActive($Active) {
    foreach($c in @($Active)) {
        $matches=@($script:receipt.Baseline | Where-Object {Entry-Is $c $_})
        $matches+=@($script:receipt.Modules | Where-Object {Own-Is $c $_})
        if($matches.Count -ne 1){throw 'Unexpected active patch remains; restoration blocked to avoid overlap'}
    }
    Assert-AllowedMultiplicity @($Active)
}
function Disable-Baseline($Entry) {
    $folder=Get-Folder @('atmosphere','exefs_patches',$Entry.Folder)
    $on=@(Matches-Name $folder $Entry.ActualName);$off=@(Matches-Name $folder $Entry.DisabledName)
    if($on.Count -eq 1 -and $off.Count -eq 0){$null=Rename-Verified $on[0] $Entry.Folder $Entry.ActualName $Entry.DisabledName $Entry.SHA256}
    elseif($on.Count -eq 0 -and $off.Count -eq 1){$copy=Read-Back $off[0] $Entry.SHA256;if($copy.Name -cne $Entry.DisabledName){throw 'Disabled baseline filename mismatch'}}
    else{throw 'Baseline original/disabled conflict'}
    $Entry.Confirmed=$true;Write-Receipt
}
function Disable-OwnModule($Module) {
    $folders=@($patchRoot.Items() | Where-Object {$_.IsFolder -and $_.Name -ieq $folderName})
    if($folders.Count -eq 0){return};if($folders.Count -ne 1){throw 'Ambiguous P3 folder'}
    $folder=$folders[0].GetFolder
    $on=@(Matches-Name $folder $Module.File);$off=@(Matches-Name $folder $Module.OffName)
    if($on.Count -gt 1 -or $off.Count -gt 1 -or ($on.Count -and $off.Count)){throw 'Own active/disabled filename collision'}
    if($on.Count){
        $c=Read-Back $on[0]
        # An unrelated inactive .IPS case variant can have blocked installation.
        # Leave it untouched while recovering the still-original baseline.
        if($c.Name -cne $Module.File -and -not (Get-ModuleName $c.Name)){return}
        if($c.Name -cne $Module.File -or $c.SHA256 -cne $Module.SHA256){throw 'Own active patch filename/content changed; automatic rollback blocked'}
        $null=Rename-Verified $on[0] $folderName $Module.File $Module.OffName $Module.SHA256
    }
    elseif($off.Count){$c=Read-Back $off[0] $Module.SHA256;if($c.Name -cne $Module.OffName){throw 'Own disabled filename mismatch'}}
    # A staged or never-uploaded module is already inactive. Do not invent a
    # deletion or overwrite to recover it; final Inventory checks the active set.
}
function Restore-BaselineEntry($Entry) {
    $folder=Get-Folder @('atmosphere','exefs_patches',$Entry.Folder)
    $on=@(Matches-Name $folder $Entry.ActualName);$off=@(Matches-Name $folder $Entry.DisabledName)
    if($on.Count -eq 1 -and $off.Count -eq 0){$c=Read-Back $on[0] $Entry.SHA256;if($c.Name -cne $Entry.ActualName){throw 'Restored actual filename mismatch'};return}
    if($on.Count -ne 0 -or $off.Count -ne 1){throw 'Restore source missing or target collision'}
    $same=@(Inventory | Where-Object {$_.Active -and $_.Module -ceq $Entry.Module})
    foreach($c in $same){
        if($Entry.Module -ceq 'main' -or $Entry.SHA256 -cne $oldHelperHashes[$Entry.Module] -or $c.SHA256 -cne $Entry.SHA256 -or @($script:receipt.Baseline | Where-Object {Entry-Is $c $_}).Count -ne 1){throw 'Module still active; baseline restore blocked'}
    }
    $null=Rename-Verified $off[0] $Entry.Folder $Entry.DisabledName $Entry.ActualName $Entry.SHA256
}
function Assert-BaselineSet($Active) {
    Assert-TransactionActive $Active
    if(@($Active).Count -ne @($script:receipt.Baseline).Count){throw 'Restored active count differs from original transaction'}
    foreach($e in @($script:receipt.Baseline)){if(@($Active | Where-Object {Entry-Is $_ $e}).Count -ne 1){throw 'Original active patch not restored exactly'}}
}
function Restore-Baseline {
    $a=@(Inventory | Where-Object {$_.Active});Assert-TransactionActive $a
    # Main must be off before removing helpers. Restoration uses the inverse
    # order: original helpers first, original main last. Every rename is verified.
    foreach($name in $disableOrder) {
        foreach($m in @($script:receipt.Modules | Where-Object {$_.Name -ceq $name})){Disable-OwnModule $m}
        $a=@(Inventory | Where-Object {$_.Active});Assert-TransactionActive $a
        if($name -ceq 'main' -and @($a | Where-Object {$_.Kind -ceq 'CRM-P3R6' -and $_.Module -ceq 'main'}).Count){throw 'P3 main still active; helpers must remain available'}
    }
    foreach($name in $activationOrder) {
        foreach($e in @($script:receipt.Baseline | Where-Object {$_.Module -ceq $name})){
            $a=@(Inventory | Where-Object {$_.Active});Assert-TransactionActive $a
            if($name -ceq 'main') {
                foreach($helper in @('sdk','subsdk0','rtld')) {
                    $expected=@($script:receipt.Baseline | Where-Object {$_.Module -ceq $helper})
                    $actual=@($a | Where-Object {$_.Module -ceq $helper})
                    if($actual.Count -ne $expected.Count){throw 'Original helper set incomplete; main restore blocked'}
                    foreach($original in $expected){if(@($actual | Where-Object {Entry-Is $_ $original}).Count -ne 1){throw 'Original helper identity mismatch; main restore blocked'}}
                }
            }
            Restore-BaselineEntry $e
        }
    }
    Assert-BaselineSet @(Inventory | Where-Object {$_.Active})
    $script:receipt.State='baseline-restored';$script:receipt.RestoredAt=(Get-Date).ToString('o');Write-Receipt
}
function Assert-NewSet($Active) {
    if(@($Active).Count -ne $payloads.Count){throw 'Final active patch count mismatch across four module identities'}
    foreach($m in @($script:receipt.Modules)){if(@($Active | Where-Object {Own-Is $_ $m}).Count -ne 1){throw 'Final sole-module payload mismatch'}}
}
$inventory=@(Inventory)
$inventory | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $runDir 'inventory.json') -Encoding UTF8
if($Action -eq 'Status'){$inventory | ConvertTo-Json -Depth 6;return}
if($Action -eq 'Rollback') {
    if(-not(Test-Path -LiteralPath $latestPath)){throw 'No receipt; refusing to guess rollback plan'}
    Load-Receipt;Restore-Baseline
    [pscustomobject]@{Status='Exact transaction baseline restored and read back';Receipt=$script:receiptPath} | ConvertTo-Json
    return
}
$active=@($inventory | Where-Object {$_.Active})
if(@($active | Where-Object {$_.Kind -ceq 'unknown'}).Count){throw 'Unreviewed active RE4 module patch; no device changes made'}
Assert-AllowedMultiplicity $active
if(Test-Path -LiteralPath $latestPath) {
    Load-Receipt
    if($script:receipt.State -ne 'baseline-restored') {
        if($script:receipt.State -eq 'installed-and-readback-verified') {
            Assert-NewSet $active
            [pscustomobject]@{Status='Already installed and readback verified';Receipt=$script:receiptPath} | ConvertTo-Json
            return
        }
        throw 'Previous transaction is not restored; run Rollback with its verified bundle first'
    }
}
if(@($active | Where-Object {$_.Kind -ceq 'CRM-P3R6'}).Count){throw 'P3 active without matching receipt; refusing to lose its rollback plan'}
# Check the original five before accepting them into a new upgrade receipt.
# Re-running an already installed transaction returns above this point.
if ($ExpectedBaselineReceipt) {
    $expected=Get-Content -LiteralPath $ExpectedBaselineReceipt -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($expected.Bundle -cne 'RE4-CRM-P3R5' -or $expected.Id -cne '83e088d3c04543108a859cb696b1b772' -or
        $expected.ManifestSHA256 -cne '9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb' -or
        @($expected.Baseline).Count -ne 5 -or @($active).Count -ne 5) {throw 'R6 upgrade requires the exact installed R5 five-file baseline'}
    foreach ($entry in @($expected.Baseline)) {
        if (@($active | Where-Object {(Entry-Is $_ $entry) -and $_.Bytes -eq $entry.Bytes}).Count -ne 1) {
            throw 'R5 baseline changed before staging R6'
        }
    }
}
$id=[guid]::NewGuid().ToString('N')
$script:receiptPath=Join-Path $runDir 'receipt.json'
$script:receipt=[ordered]@{SchemaVersion=1;Id=$id;Bundle=$folderName;ManifestSHA256=$manifestHash;State='prepared';CreatedAt=(Get-Date).ToString('o');InstalledAt=$null;RestoredAt=$null;Baseline=@();Modules=@()}
foreach($e in $active){$script:receipt.Baseline += [pscustomobject]@{Module=$e.Module;Folder=$e.Folder;ActualName=$e.ActualName;SHA256=$e.SHA256;Bytes=$e.Bytes;Kind=$e.Kind;Backup=$e.Backup;DisabledName=('_disabled_CRM3R6_'+$id+'_'+$e.Module+'_'+$e.ActualName);Confirmed=$false}}
foreach($name in $activationOrder){if($payloads.ContainsKey($name)){$m=$payloads[$name];$script:receipt.Modules += [pscustomobject]@{Name=$name;ModuleId=$m.ModuleId;File=$m.File;SHA256=$m.SHA256;Bytes=$m.Bytes;StageName=('_staged_CRM3R6_'+$id+'_'+$m.File);OffName=('_disabled_CRM3R6_'+$id+'_new_'+$m.File);Staged=$false;Activated=$false}}}
Write-Receipt;Write-Atomic $latestPath $script:receiptPath
try {
    $folders=@($patchRoot.Items() | Where-Object {$_.IsFolder -and $_.Name -ieq $folderName})
    if($folders.Count -gt 1){throw 'Ambiguous P3 folder'}
    if(-not $folders.Count){$patchRoot.NewFolder($folderName);Start-Sleep -Milliseconds 700}
    $destination=Get-Folder @('atmosphere','exefs_patches',$folderName)
    $stageDir=Join-Path $runDir 'staging';New-Item -ItemType Directory -Path $stageDir | Out-Null
    # All payloads are uploaded under invalid nonhex names and verified before
    # the first active file is renamed. Never CopyHere directly to an active name.
    foreach($m in @($script:receipt.Modules)) {
        if(@(Matches-Name $destination $m.StageName).Count -or @(Matches-Name $destination $m.File).Count){throw 'Staging/active destination collision'}
        Copy-Item -LiteralPath $payloads[$m.Name].Path -Destination (Join-Path $stageDir $m.StageName)
        $destination.CopyHere($shellMtp.Namespace($stageDir).ParseName($m.StageName),0x414)
        $copy=Read-Back (Find-Item (Get-Folder @('atmosphere','exefs_patches',$folderName)) $m.StageName) $m.SHA256
        if($copy.Name -cne $m.StageName){throw 'Staged filename mismatch'}
        $m.Staged=$true;Write-Receipt
    }
    $script:receipt.State='staged-and-verified';Write-Receipt
    $now=@(Inventory | Where-Object {$_.Active});Assert-BaselineSet $now
    foreach($name in $disableOrder){foreach($e in @($script:receipt.Baseline | Where-Object {$_.Module -ceq $name})){Disable-Baseline $e}}
    if(@(Inventory | Where-Object {$_.Active}).Count){throw 'A relevant module patch remains active; refusing activation'}
    $script:receipt.State='conflicts-disabled';Write-Receipt
    foreach($name in $activationOrder) {
        foreach($m in @($script:receipt.Modules | Where-Object {$_.Name -ceq $name})) {
            $current=@(Inventory | Where-Object {$_.Active})
            $expected=@($script:receipt.Modules | Where-Object {$_.Activated})
            if($current.Count -ne $expected.Count){throw 'Previously activated helper disappeared; refusing dependent activation'}
            foreach($c in $current){if(@($script:receipt.Modules | Where-Object {$_.Activated -and (Own-Is $c $_)}).Count -ne 1){throw 'Concurrent active patch appeared during activation'}}
            $destination=Get-Folder @('atmosphere','exefs_patches',$folderName)
            $null=Rename-Verified (Find-Item $destination $m.StageName) $folderName $m.StageName $m.File $m.SHA256
            $m.Activated=$true;$script:receipt.State='activating';Write-Receipt
        }
    }
    Assert-NewSet @(Inventory | Where-Object {$_.Active})
    $script:receipt.State='installed-and-readback-verified';$script:receipt.InstalledAt=(Get-Date).ToString('o');Write-Receipt
    [pscustomobject]@{Status='All modules installed and sole-active readback verified';Modules=$script:receipt.Modules;Receipt=$script:receiptPath;HardwareTest='pending'} | ConvertTo-Json -Depth 6
} catch {
    $failure=$_.Exception.Message
    try{Restore-Baseline}catch{throw ('Install failed: '+$failure+'. Recovery blocked/failed: '+$_.Exception.Message+'. Do not start RE4; inspect '+$script:receiptPath)}
    throw ('Install failed; exact baseline recovery verified: '+$failure)
}
