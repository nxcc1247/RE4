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
    $managerName=if ($Manifest.id -ceq 'RE4-CRM-P4R1') {'manage-crm-p4r1.ps1'} else {'manage-crm-p3.ps1'}
    $mp=Join-Path $Bundle 'manifest.json';$gp=Join-Path $Bundle $managerName;$fp=Join-Path $Bundle 'FROZEN.json'
    Require ((Hash $mp) -ceq $ManifestSHA -and (Hash $gp) -ceq $ManagerSHA -and $Manifest.installer_sha256 -ceq $ManagerSHA -and (Hash $fp) -ceq $FrozenSHA) 'Package or manager identity differs'
    Require ($Manifest.offline_verified -eq $true -and -not $Manifest.test_fixture_only) 'Only an offline-verified production bundle is accepted'
    $index=Read-Json $fp;Require ($index.manifest_sha256 -ceq $ManifestSHA) 'Frozen manifest differs'
    foreach($name in @('manifest.json',$managerName)+@($Manifest.modules|ForEach-Object {$_.patch_file})) {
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
function Read-LatestP4R1 {
    $ptr=Join-Path $records 'latest-receipt.txt'
    if (-not (Test-Path -LiteralPath $ptr)) {return $null}
    $path=[IO.Path]::GetFullPath((Get-Content -LiteralPath $ptr -Raw -Encoding UTF8).Trim())
    Require (Within $records $path) 'Receipt index escaped P4R1 records'
    $data=Read-Json $path
    Require ($data.SchemaVersion -eq 1 -and $data.Bundle -ceq 'RE4-CRM-P4R1' -and $data.Id -cmatch '^[a-f0-9]{32}$' -and $data.ManifestSHA256 -ceq $plan.manifest_sha256 -and @($data.Modules).Count -eq 4) 'P4R1 receipt identity differs'
    Assert-Four @($data.Baseline) $previous
    return [pscustomobject]@{Path=$path;Data=$data}
}
function Confirm-Active($Manifest,[string]$Evidence) {
    $inventory=Invoke-Manager 'Status' $Evidence;Assert-Four @($inventory|Where-Object {$_.Active}) $Manifest
}
function Restore-R9 {
    $current=Read-LatestP4R1
    if ($current -and $current.Data.State -cne 'baseline-restored') {
        Stage 'return-to-r9-started';$null=Invoke-Manager 'Rollback' 'p4r1-return-to-r9'
        Require ((Read-LatestP4R1).Data.State -ceq 'baseline-restored') 'Restoration of R9 did not commit'
    }
    Confirm-Active $previous 'r9-active-status';Stage 'r9-four-original-modules-verified'
}
function Confirm-P4R1 {
    $current=Read-LatestP4R1;Require ($current -and $current.Data.State -ceq 'installed-and-readback-verified') 'P4R1 install has not committed'
    Confirm-Active $manifest 'p4r1-post-install-status'
    $dir=Split-Path -Parent $current.Path
    Copy-Item -LiteralPath $manifestPath -Destination (Join-Path $dir 'frozen-manifest.json') -Force
    Copy-Item -LiteralPath $manager -Destination (Join-Path $dir 'frozen-manage-crm-p4r1.ps1') -Force
    Copy-Item -LiteralPath (Join-Path $session 'p4r1-post-install-status.json') -Destination (Join-Path $dir 'post-install-status.json') -Force
    $script:journal.P4R1Receipt=$current.Path;Stage 'p4r1-active-and-independently-verified'
}

$plan=Read-Json $PlanPath;$work=Split-Path -Parent ([IO.Path]::GetFullPath($PlanPath));$records=Join-Path $work 'deployments'
$session=Join-Path $work 'upgrades\from-r9';$journalPath=Join-Path $session 'session.json';$sourcePath=Join-Path $session 'r9-original-receipt.json'
$manifestPath=Join-Path $plan.bundle 'manifest.json';$manager=Join-Path $plan.bundle 'manage-crm-p4r1.ps1'
$manifest=Read-Json $manifestPath;$previous=Read-Json (Join-Path $plan.previous_bundle 'manifest.json')
Require ($plan.version -ceq 'RE4-CRM-P4R1' -and $manifest.id -ceq $plan.version -and $previous.id -ceq 'RE4-CRM-P3R9') 'Wrong P4R1 plan'
Require ((Hash $PSCommandPath) -ceq $plan.operator_sha256 -and $plan.installer_sha256 -ceq '1c06fde49f345dd9685ba6ae0aa85282650f0c58d021690bc2990fda526df288') 'Wrong P4R1 operator/manager identity'
Require ($plan.previous_manifest_sha256 -ceq '81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b' -and $plan.previous_frozen_sha256 -ceq '37c25a3e841ec25300145f4c98f0b1b72762fb934a4e9b890eb729e29651a11c' -and $plan.previous_installer_sha256 -ceq '909cea8af72741a3bfd079a24295d040588caaae8584beb40627033ef0c90e21') 'Wrong frozen R9 reference'
Require ($plan.previous_transaction -ceq '86ae520b91a042cea003b95fbf4551b8' -and $plan.previous_receipt_sha256 -ceq '55b4604bb67f9fec5ec335d72b0e380b15a6ef29360fda98965d557aacaad1b5' -and (Within $plan.previous_records $plan.previous_receipt)) 'Wrong R9 source receipt'
Validate-Bundle $plan.bundle $manifest $plan.manifest_sha256 $plan.installer_sha256 $plan.frozen_sha256
Validate-Bundle $plan.previous_bundle $previous $plan.previous_manifest_sha256 $plan.previous_installer_sha256 $plan.previous_frozen_sha256
$leases=[Collections.Generic.List[object]]::new()
try {
    foreach($name in @('Local\RE4-R6-Upgrade','Local\RE4-P4R1-Upgrade')) {
        $m=[Threading.Mutex]::new($false,$name);try {$held=$m.WaitOne(0)} catch [Threading.AbandonedMutexException] {$held=$true}
        if (-not $held) {$m.Dispose();throw 'Another operator is running'};$leases.Add($m)
    }
    $ptr=(Get-Content -LiteralPath (Join-Path $plan.previous_records 'latest-receipt.txt') -Raw -Encoding UTF8).Trim()
    Require ([IO.Path]::GetFullPath($ptr) -ieq [IO.Path]::GetFullPath($plan.previous_receipt) -and (Hash $plan.previous_receipt) -ceq $plan.previous_receipt_sha256) 'Installed R9 transaction changed; this P4R1 plan cannot modify it'
    $null=New-Item -ItemType Directory -Path $session -Force
    if (-not (Test-Path -LiteralPath $sourcePath)) {
        $temp=$sourcePath+'.tmp-'+[guid]::NewGuid().ToString('N');Copy-Item -LiteralPath $plan.previous_receipt -Destination $temp
        Require ((Hash $temp) -ceq $plan.previous_receipt_sha256) 'R9 receipt changed during snapshot';[IO.File]::Move($temp,$sourcePath)
    }
    Require ((Hash $sourcePath) -ceq $plan.previous_receipt_sha256) 'Saved R9 receipt differs'
    $source=Read-Json $sourcePath;Require ($source.Bundle -ceq $previous.id -and $source.Id -ceq $plan.previous_transaction -and $source.State -ceq 'installed-and-readback-verified' -and $source.ManifestSHA256 -ceq $plan.previous_manifest_sha256) 'Installed R9 receipt identity differs'
    if (Test-Path -LiteralPath $journalPath) {
        $script:journal=Read-Json $journalPath;Require ($journal.ManifestSHA256 -ceq $plan.manifest_sha256 -and $journal.PreviousReceiptSHA256 -ceq $plan.previous_receipt_sha256) 'Another release owns this journal'
    } else {
        $script:journal=[pscustomobject]@{State='prepared';ManifestSHA256=$plan.manifest_sha256;PreviousReceiptSHA256=$plan.previous_receipt_sha256;P4R1Receipt=$null;UpdatedAt=''};Stage 'prepared'
    }
    $current=Read-LatestP4R1
    if ($Action -ceq 'Prepare') {[pscustomobject]@{PackageValidated=$true;TransportOpened=$false;State=$journal.State;Session=$session}|ConvertTo-Json -Compress;return}
    if ($Action -ceq 'Rollback') {Restore-R9}
    elseif ($current -and $current.Data.State -ceq 'installed-and-readback-verified' -and $journal.State -cne 'return-to-r9-started') {Confirm-P4R1}
    else {
        # A clean install opens just the manager and the independent final
        # inventory. The manager itself requires all four exact R9 originals
        # before staging and checks them again immediately before disabling.
        if ($current -and $current.Data.State -cne 'baseline-restored') {Restore-R9}
        Stage 'p4r1-install-started';$null=Invoke-Manager 'Install' 'p4r1-install';Confirm-P4R1
    }
    [pscustomobject]@{State=$journal.State;R9Transaction=$source.Id;P4R1Receipt=$journal.P4R1Receipt;Session=$session}|ConvertTo-Json -Compress
} finally {for($i=$leases.Count-1;$i -ge 0;$i--) {$leases[$i].ReleaseMutex();$leases[$i].Dispose()}}
