[CmdletBinding()]
param([ValidateSet('Prepare','Install','Rollback')][string]$Action='Prepare',[string]$PlanPath='')
$ErrorActionPreference='Stop'
if (-not $PlanPath) {$PlanPath=Join-Path $PSScriptRoot 'deployment-plan.json'}
function Read-Json([string]$Path) {Get-Content -LiteralPath $Path -Raw -Encoding UTF8|ConvertFrom-Json}
function Hash([string]$Path) {(Get-FileHash -LiteralPath $Path).Hash.ToLowerInvariant()}
function Require($Ok,[string]$Message) {if (-not $Ok) {throw $Message}}
function Within([string]$Root,[string]$Path) {[IO.Path]::GetFullPath($Path).StartsWith([IO.Path]::GetFullPath($Root).TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)}
function Write-Record([string]$Path,$Value) {
    $temp=$Path+'.tmp-'+[guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($temp,(ConvertTo-Json -InputObject $Value -Depth 30),[Text.UTF8Encoding]::new($false))
    if (Test-Path -LiteralPath $Path) {[IO.File]::Replace($temp,$Path,[NullString]::Value)} else {[IO.File]::Move($temp,$Path)}
}
function Stage([string]$Name) {$script:journal.State=$Name;$script:journal.UpdatedAt=(Get-Date).ToString('o');Write-Record $journalPath $journal}
function Assert-Four($Rows,$Manifest) {
    $list=@($Rows);Require ($list.Count -eq 4) ('Expected four active files of '+$Manifest.id)
    foreach($m in $Manifest.modules) {
        $hits=@($list|Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $Manifest.id -and $_.ActualName -ceq $m.patch_file -and $_.Bytes -eq $m.patch_size -and $_.SHA256 -ceq $m.patch_sha256})
        Require ($hits.Count -eq 1) ('Active file differs: '+$Manifest.id+'/'+$m.patch_file)
    }
}
function Validate-Bundle([string]$Bundle,$Manifest,[string]$ManifestSHA,[string]$ManagerSHA,[string]$FrozenSHA) {
    $mp=Join-Path $Bundle 'manifest.json';$gp=Join-Path $Bundle 'manage-crm-p3.ps1';$fp=Join-Path $Bundle 'FROZEN.json'
    Require ((Hash $mp) -ceq $ManifestSHA -and (Hash $gp) -ceq $ManagerSHA -and $Manifest.installer_sha256 -ceq $ManagerSHA -and (Hash $fp) -ceq $FrozenSHA) 'Package or manager identity differs'
    Require ($Manifest.offline_verified -eq $true -and -not $Manifest.test_fixture_only) 'Only an offline-verified production bundle is accepted'
    $index=Read-Json $fp;Require ($index.manifest_sha256 -ceq $ManifestSHA) 'Frozen manifest differs'
    foreach($name in @('manifest.json','manage-crm-p3.ps1')+@($Manifest.modules|ForEach-Object {$_.patch_file})) {
        $p=Join-Path $Bundle $name;Require ((Within $Bundle $p) -and (Hash $p) -ceq $index.files.$name) ('Frozen required file differs: '+$name)
    }
    if ($Action -ceq 'Prepare') {foreach($e in $index.files.PSObject.Properties) {
        $p=Join-Path $Bundle $e.Name;Require ((Within $Bundle $p) -and (Hash $p) -ceq $e.Value) ('Frozen file differs: '+$e.Name)
    }}
    $v=(& $gp -ValidateOnly -ManifestPath $mp|Out-String)|ConvertFrom-Json
    Require ($v.Validated -and -not $v.TransportOpened -and @($v.Modules).Count -eq 4) 'Offline module validation failed'
}
function Invoke-Manager([string]$Operation,[string]$Evidence) {
    $argsToUse=@{ManifestPath=$manifestPath;RecordRoot=$records}
    if ($Operation -ceq 'Install') {$argsToUse.ExpectedBaselineReceipt=$sourcePath}
    $text=& $manager -Action $Operation @argsToUse|Out-String
    $result=$text|ConvertFrom-Json;Write-Record (Join-Path $session ($Evidence+'.json')) $result;return $result
}
function Read-LatestR9 {
    $ptr=Join-Path $records 'latest-receipt.txt'
    if (-not (Test-Path -LiteralPath $ptr)) {return $null}
    $path=[IO.Path]::GetFullPath((Get-Content -LiteralPath $ptr -Raw -Encoding UTF8).Trim())
    Require (Within $records $path) 'Receipt index escaped R9 records'
    $data=Read-Json $path
    Require ($data.SchemaVersion -eq 1 -and $data.Bundle -ceq 'RE4-CRM-P3R9' -and $data.Id -cmatch '^[a-f0-9]{32}$' -and $data.ManifestSHA256 -ceq $plan.manifest_sha256 -and @($data.Modules).Count -eq 4) 'R9 receipt identity differs'
    Assert-Four @($data.Baseline) $previous
    return [pscustomobject]@{Path=$path;Data=$data}
}
function Confirm-Active($Manifest,[string]$Evidence) {
    $inventory=Invoke-Manager 'Status' $Evidence;Assert-Four @($inventory|Where-Object {$_.Active}) $Manifest
}
function Restore-R8 {
    $current=Read-LatestR9
    if ($current -and $current.Data.State -cne 'baseline-restored') {
        Stage 'return-to-r8-started';$null=Invoke-Manager 'Rollback' 'r9-return-to-r8'
        Require ((Read-LatestR9).Data.State -ceq 'baseline-restored') 'Restoration of R8 did not commit'
    }
    Confirm-Active $previous 'r8-active-status';Stage 'r8-four-original-modules-verified'
}
function Confirm-R9 {
    $current=Read-LatestR9;Require ($current -and $current.Data.State -ceq 'installed-and-readback-verified') 'R9 install has not committed'
    Confirm-Active $manifest 'r9-post-install-status'
    $dir=Split-Path -Parent $current.Path
    Copy-Item -LiteralPath $manifestPath -Destination (Join-Path $dir 'frozen-manifest.json') -Force
    Copy-Item -LiteralPath $manager -Destination (Join-Path $dir 'frozen-manage-crm-p3.ps1') -Force
    Copy-Item -LiteralPath (Join-Path $session 'r9-post-install-status.json') -Destination (Join-Path $dir 'post-install-status.json') -Force
    $script:journal.R9Receipt=$current.Path;Stage 'r9-active-and-independently-verified'
}

$plan=Read-Json $PlanPath;$work=Split-Path -Parent ([IO.Path]::GetFullPath($PlanPath));$records=Join-Path $work 'deployments'
$session=Join-Path $work 'upgrades\from-r8';$journalPath=Join-Path $session 'session.json';$sourcePath=Join-Path $session 'r8-original-receipt.json'
$manifestPath=Join-Path $plan.bundle 'manifest.json';$manager=Join-Path $plan.bundle 'manage-crm-p3.ps1'
$manifest=Read-Json $manifestPath;$previous=Read-Json (Join-Path $plan.previous_bundle 'manifest.json')
Require ($plan.version -ceq 'RE4-CRM-P3R9' -and $manifest.id -ceq $plan.version -and $previous.id -ceq 'RE4-CRM-P3R8') 'Wrong R9 plan'
Require ((Hash $PSCommandPath) -ceq $plan.operator_sha256 -and $plan.installer_sha256 -ceq '909cea8af72741a3bfd079a24295d040588caaae8584beb40627033ef0c90e21') 'Wrong R9 operator/manager identity'
Require ($plan.previous_manifest_sha256 -ceq 'd9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b' -and $plan.previous_frozen_sha256 -ceq 'c3e1ea18c6c6530e21c3adf6be575166547ba32ee3c3884088abc793b49d3518' -and $plan.previous_installer_sha256 -ceq '6e700d57e0f17829c3f25c0f6d0a19348f0abce536d50e94182bfb300a859376') 'Wrong frozen R8 reference'
Require ($plan.previous_transaction -ceq 'f14598bd08c6454faae99177566eabbe' -and $plan.previous_receipt_sha256 -ceq '445c90a8186cd170c5f453fe5480b5804f15e058954cb270c309dfe609b655f0' -and (Within $plan.previous_records $plan.previous_receipt)) 'Wrong R8 source receipt'
Validate-Bundle $plan.bundle $manifest $plan.manifest_sha256 $plan.installer_sha256 $plan.frozen_sha256
Validate-Bundle $plan.previous_bundle $previous $plan.previous_manifest_sha256 $plan.previous_installer_sha256 $plan.previous_frozen_sha256
$leases=[Collections.Generic.List[object]]::new()
try {
    foreach($name in @('Local\RE4-R6-Upgrade','Local\RE4-R9-Upgrade')) {
        $m=[Threading.Mutex]::new($false,$name);try {$held=$m.WaitOne(0)} catch [Threading.AbandonedMutexException] {$held=$true}
        if (-not $held) {$m.Dispose();throw 'Another operator is running'};$leases.Add($m)
    }
    $ptr=(Get-Content -LiteralPath (Join-Path $plan.previous_records 'latest-receipt.txt') -Raw -Encoding UTF8).Trim()
    Require ([IO.Path]::GetFullPath($ptr) -ieq [IO.Path]::GetFullPath($plan.previous_receipt) -and (Hash $plan.previous_receipt) -ceq $plan.previous_receipt_sha256) 'Installed R8 transaction changed; this R9 plan cannot modify it'
    $null=New-Item -ItemType Directory -Path $session -Force
    if (-not (Test-Path -LiteralPath $sourcePath)) {
        $temp=$sourcePath+'.tmp-'+[guid]::NewGuid().ToString('N');Copy-Item -LiteralPath $plan.previous_receipt -Destination $temp
        Require ((Hash $temp) -ceq $plan.previous_receipt_sha256) 'R8 receipt changed during snapshot';[IO.File]::Move($temp,$sourcePath)
    }
    Require ((Hash $sourcePath) -ceq $plan.previous_receipt_sha256) 'Saved R8 receipt differs'
    $source=Read-Json $sourcePath;Require ($source.Bundle -ceq $previous.id -and $source.Id -ceq $plan.previous_transaction -and $source.State -ceq 'installed-and-readback-verified' -and $source.ManifestSHA256 -ceq $plan.previous_manifest_sha256) 'Installed R8 receipt identity differs'
    if (Test-Path -LiteralPath $journalPath) {
        $script:journal=Read-Json $journalPath;Require ($journal.ManifestSHA256 -ceq $plan.manifest_sha256 -and $journal.PreviousReceiptSHA256 -ceq $plan.previous_receipt_sha256) 'Another release owns this journal'
    } else {
        $script:journal=[pscustomobject]@{State='prepared';ManifestSHA256=$plan.manifest_sha256;PreviousReceiptSHA256=$plan.previous_receipt_sha256;R9Receipt=$null;UpdatedAt=''};Stage 'prepared'
    }
    $current=Read-LatestR9
    if ($Action -ceq 'Prepare') {[pscustomobject]@{PackageValidated=$true;TransportOpened=$false;State=$journal.State;Session=$session}|ConvertTo-Json -Compress;return}
    if ($Action -ceq 'Rollback') {Restore-R8}
    elseif ($current -and $current.Data.State -ceq 'installed-and-readback-verified' -and $journal.State -cne 'return-to-r8-started') {Confirm-R9}
    else {
        # A clean install opens just the manager and the independent final
        # inventory. The manager itself requires all four exact R8 originals
        # before staging and checks them again immediately before disabling.
        if ($current -and $current.Data.State -cne 'baseline-restored') {Restore-R8}
        Stage 'r9-install-started';$null=Invoke-Manager 'Install' 'r9-install';Confirm-R9
    }
    [pscustomobject]@{State=$journal.State;R8Transaction=$source.Id;R9Receipt=$journal.R9Receipt;Session=$session}|ConvertTo-Json -Compress
} finally {for($i=$leases.Count-1;$i -ge 0;$i--) {$leases[$i].ReleaseMutex();$leases[$i].Dispose()}}
