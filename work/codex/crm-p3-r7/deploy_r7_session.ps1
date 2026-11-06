[CmdletBinding()]
param([ValidateSet('Prepare','Install','Rollback','Original','RestoreR6')][string]$Action='Prepare',[string]$PlanPath='')
$ErrorActionPreference='Stop'
if (-not $PlanPath) {$PlanPath=Join-Path $PSScriptRoot 'deployment-plan.json'}
function Read-Json([string]$Path) {Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json}
function Hash([string]$Path) {(Get-FileHash -LiteralPath $Path).Hash.ToLowerInvariant()}
function Require($Condition,[string]$Message) {if (-not $Condition) {throw $Message}}
function Within([string]$Root,[string]$Path) {[IO.Path]::GetFullPath($Path).StartsWith([IO.Path]::GetFullPath($Root).TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)}
function Write-Record([string]$Path,$Value) {
    $temp=$Path+'.tmp-'+[guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($temp,(ConvertTo-Json -InputObject $Value -Depth 30),[Text.UTF8Encoding]::new($false))
    if (Test-Path -LiteralPath $Path) {[IO.File]::Replace($temp,$Path,[NullString]::Value)} else {[IO.File]::Move($temp,$Path)}
}
function Stage([string]$Name) {$script:journal.State=$Name;$script:journal.UpdatedAt=(Get-Date).ToString('o');Write-Record $journalPath $script:journal}
function Assert-Five($Rows) {
    $list=@($Rows);Require ($list.Count -eq 5 -and @($original.Baseline).Count -eq 5) 'Expected the original five physical files'
    foreach ($e in $original.Baseline) {
        $hit=@($list | Where-Object {$_.Module -ceq $e.Module -and $_.Folder -ceq $e.Folder -and $_.ActualName -ceq $e.ActualName -and $_.Bytes -eq $e.Bytes -and $_.SHA256 -ceq $e.SHA256})
        Require ($hit.Count -eq 1) ('Original file differs: '+$e.Folder+'/'+$e.ActualName)
    }
}
function Assert-Four($Rows,$Manifest) {
    $list=@($Rows);Require ($list.Count -eq 4) ('Expected four active files of '+$Manifest.id)
    foreach ($m in $Manifest.modules) {
        $hit=@($list | Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $Manifest.id -and $_.ActualName -ceq $m.patch_file -and $_.SHA256 -ceq $m.patch_sha256 -and $_.Bytes -eq $m.patch_size})
        Require ($hit.Count -eq 1) ('Active file differs: '+$Manifest.id+'/'+$m.patch_file)
    }
}
function Invoke-Manager([string]$Version,[string]$Operation,[string]$Label) {
    if ($Version -ceq 'R6') {
        $scriptFile=$previousManager;$argsToUse=@{ManifestPath=$previousManifestPath;RecordRoot=$previousRecords}
        if ($Operation -ceq 'Install') {$argsToUse.ExpectedBaselineReceipt=$plan.five_baseline_receipt}
    } else {
        $scriptFile=$manager;$argsToUse=@{ManifestPath=$manifestPath;RecordRoot=$records}
        if ($Operation -ceq 'Install') {$argsToUse.ExpectedBaselineReceipt=$beforePath}
    }
    $text=& $scriptFile -Action $Operation @argsToUse | Out-String
    $result=$text | ConvertFrom-Json
    Write-Record (Join-Path $session ($Label+'.json')) $result
    return $result
}
function Latest([string]$Version) {
    $previous=$Version -ceq 'R6';$recordDir=if ($previous) {$previousRecords} else {$records}
    $pointer=Join-Path $recordDir 'latest-receipt.txt'
    if (-not (Test-Path -LiteralPath $pointer)) {Require (-not $previous) 'R6 receipt index missing';return $null}
    $path=[IO.Path]::GetFullPath((Get-Content -LiteralPath $pointer -Raw -Encoding UTF8).Trim())
    Require (Within $recordDir $path) 'Receipt escaped the expected records directory'
    $r=Read-Json $path
    $identity=if ($previous) {$plan.previous_manifest_sha256} else {$plan.manifest_sha256}
    Require ($r.SchemaVersion -eq 1 -and $r.Id -cmatch '^[0-9a-f]{32}$' -and $r.Bundle -ceq ('RE4-CRM-P3'+$Version) -and $r.ManifestSHA256 -ceq $identity -and @($r.Modules).Count -eq 4) ('Unexpected '+$Version+' receipt')
    if ($previous) {
        Assert-Five $r.Baseline
        Require ($r.Id -ceq $journal.R6Id -or $journal.State -ceq 'r6-reinstall-started') 'Unexpected newer R6 transaction'
    } else {Assert-Four $r.Baseline $previousManifest}
    return [pscustomobject]@{Path=$path;Data=$r}
}
function Active([string]$Version,[string]$Label) {return @(Invoke-Manager $Version 'Status' $Label | Where-Object {$_.Active})}
function Verify-R6($Receipt) {
    Require ($Receipt -and $Receipt.Data.State -ceq 'installed-and-readback-verified') 'R6 install has not committed'
    Assert-Four @(Active 'R6' 'r6-status') $previousManifest
    $script:journal.R6Id=$Receipt.Data.Id;Stage 'r6-active-and-independently-verified'
}
function Verify-R7($Receipt) {
    Require ($Receipt -and $Receipt.Data.State -ceq 'installed-and-readback-verified') 'R7 install has not committed'
    Assert-Four @(Active 'R7' 'r7-post-install-status') $manifest
    $dir=Split-Path -Parent $Receipt.Path
    Copy-Item -LiteralPath $manifestPath -Destination (Join-Path $dir 'frozen-manifest.json') -Force
    Copy-Item -LiteralPath $manager -Destination (Join-Path $dir 'frozen-manage-crm-p3.ps1') -Force
    Copy-Item -LiteralPath (Join-Path $session 'r7-post-install-status.json') -Destination (Join-Path $dir 'post-install-status.json') -Force
    $script:journal.R7Receipt=$Receipt.Path;Stage 'r7-active-and-independently-verified'
}
function Verify-Five {Assert-Five @(Active 'R6' 'original-five-status')}
function Restore-Previous {
    $prior=Latest 'R6';$next=Latest 'R7'
    if ($next -and $next.Data.State -cne 'baseline-restored') {
        Require ($prior.Data.State -ceq 'installed-and-readback-verified') 'R6 and R7 receipts disagree'
        Stage 'r7-return-to-r6-started';$null=Invoke-Manager 'R7' 'Rollback' 'r7-rollback'
        Require ((Latest 'R7').Data.State -ceq 'baseline-restored') 'R7 rollback has not committed'
    }
    if ($journal.State -ceq 'original-rollback-started' -and $prior.Data.State -cne 'baseline-restored') {
        $null=Invoke-Manager 'R6' 'Rollback' 'original-interrupted-recovery';$prior=Latest 'R6'
        Require ($prior.Data.State -ceq 'baseline-restored') 'Interrupted R6 rollback has not committed'
    }
    if ($prior.Data.State -cne 'installed-and-readback-verified') {
        if ($prior.Data.State -cne 'baseline-restored') {
            Require ($journal.State -ceq 'r6-reinstall-started') 'Unexpected incomplete R6 receipt'
            $null=Invoke-Manager 'R6' 'Rollback' 'r6-reinstall-recovery'
            Require ((Latest 'R6').Data.State -ceq 'baseline-restored') 'R6 reinstallation recovery has not committed'
        }
        Verify-Five;Stage 'r6-reinstall-started';$null=Invoke-Manager 'R6' 'Install' 'r6-reinstall';$prior=Latest 'R6'
    }
    Verify-R6 $prior
}
function Validate-Bundle([string]$Bundle,$Manifest,[string]$ManifestSHA,[string]$ManagerSHA,[string]$FrozenSHA,[bool]$AllFiles) {
    $path=Join-Path $Bundle 'manifest.json';$installer=Join-Path $Bundle 'manage-crm-p3.ps1';$fp=Join-Path $Bundle 'FROZEN.json'
    Require ((Hash $path) -ceq $ManifestSHA -and (Hash $installer) -ceq $ManagerSHA -and $Manifest.installer_sha256 -ceq $ManagerSHA -and (Hash $fp) -ceq $FrozenSHA) 'Package file identity differs from the plan'
    Require ($Manifest.offline_verified -eq $true -and -not $Manifest.test_fixture_only) 'Only an offline-verified production bundle is accepted'
    $index=Read-Json $fp;Require ($index.manifest_sha256 -ceq $ManifestSHA) 'Frozen manifest identity differs'
    foreach ($name in @('manifest.json','manage-crm-p3.ps1')+@($Manifest.modules|ForEach-Object {$_.patch_file})) {
        $file=Join-Path $Bundle $name;Require ((Within $Bundle $file) -and (Hash $file) -ceq $index.files.$name) ('Frozen required file differs: '+$name)
    }
    if ($AllFiles) {foreach ($row in $index.files.PSObject.Properties) {
        $file=Join-Path $Bundle $row.Name;Require ((Within $Bundle $file) -and (Hash $file) -ceq $row.Value) ('Frozen file differs: '+$row.Name)
    }}
    $check=(& $installer -ValidateOnly -ManifestPath $path |Out-String) | ConvertFrom-Json
    Require ($check.Validated -and -not $check.TransportOpened -and @($check.Modules).Count -eq 4) 'Local validation failed'
}

$plan=Read-Json $PlanPath;$work=Split-Path -Parent ([IO.Path]::GetFullPath($PlanPath))
$records=Join-Path $work 'deployments';$session=Join-Path $work 'upgrades\from-r6'
$journalPath=Join-Path $session 'session.json';$beforePath=Join-Path $session 'r6-original-receipt.json'
$manifestPath=Join-Path $plan.bundle 'manifest.json';$manager=Join-Path $plan.bundle 'manage-crm-p3.ps1'
$previousManifestPath=Join-Path $plan.previous_bundle 'manifest.json';$previousManager=Join-Path $plan.previous_bundle 'manage-crm-p3.ps1';$previousRecords=$plan.previous_records
Require ($plan.version -ceq 'RE4-CRM-P3R7' -and $plan.previous_transaction -ceq '352405ead43542b1965e39a708dfd8a2' -and $plan.previous_receipt_sha256 -ceq 'dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287') 'Wrong R6 source transaction'
Require ($plan.installer_sha256 -ceq '406429fc07d2d6633c1edd4787cac10efa0f687ce469a8f37069605c59dc19d1') 'Wrong R7 manager identity'
Require ($plan.previous_manifest_sha256 -ceq '7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d' -and $plan.previous_installer_sha256 -ceq '92d8c3a20edc4dc96738fc2a3e09499c4f973bfa7fe108a7e9a0f1416c023a89' -and $plan.previous_frozen_sha256 -ceq '6fdb73fcaef766f262e251d525b51efbdfe5f87fe96356e5561eeef3bb53ec59') 'Wrong frozen R6 release'
Require ((Hash $PSCommandPath) -ceq $plan.operator_sha256 -and (Hash $plan.five_baseline_receipt) -ceq 'af5b333fc9e6e45f7b98ac658316d763c33e02e5f031c27992f075e496ab7f38' -and (Within $previousRecords $plan.previous_receipt)) 'Wrong operator or underlying receipt'
$manifest=Read-Json $manifestPath;$previousManifest=Read-Json $previousManifestPath
Require ($manifest.id -ceq $plan.version -and $previousManifest.id -ceq 'RE4-CRM-P3R6') 'Unexpected bundle ID'
Validate-Bundle $plan.bundle $manifest $plan.manifest_sha256 $plan.installer_sha256 $plan.frozen_sha256 ($Action -ceq 'Prepare')
Validate-Bundle $plan.previous_bundle $previousManifest $plan.previous_manifest_sha256 $plan.previous_installer_sha256 $plan.previous_frozen_sha256 ($Action -ceq 'Prepare')
$leases=[Collections.Generic.List[object]]::new()
try {
    foreach ($name in @('Local\RE4-R6-Upgrade','Local\RE4-R7-Upgrade')) {
        $lock=[Threading.Mutex]::new($false,$name)
        try {$held=$lock.WaitOne(0)} catch [Threading.AbandonedMutexException] {$held=$true}
        if (-not $held) {$lock.Dispose();throw 'Another R6 or R7 operator is running'}
        $leases.Add($lock)
    }
    $null=New-Item -ItemType Directory -Path $session -Force
    if (-not (Test-Path -LiteralPath $beforePath)) {
        $pointer=(Get-Content -LiteralPath (Join-Path $previousRecords 'latest-receipt.txt') -Raw -Encoding UTF8).Trim()
        Require ([IO.Path]::GetFullPath($pointer) -ieq [IO.Path]::GetFullPath($plan.previous_receipt) -and (Hash $plan.previous_receipt) -ceq $plan.previous_receipt_sha256) 'Installed R6 receipt changed before snapshot'
        $temp=$beforePath+'.tmp-'+[guid]::NewGuid().ToString('N');Copy-Item -LiteralPath $plan.previous_receipt -Destination $temp
        Require ((Hash $temp) -ceq $plan.previous_receipt_sha256) 'R6 receipt changed during snapshot';[IO.File]::Move($temp,$beforePath)
    }
    Require ((Hash $beforePath) -ceq $plan.previous_receipt_sha256) 'Preserved R6 source differs'
    $original=Read-Json $beforePath;Require ($original.State -ceq 'installed-and-readback-verified' -and $original.Id -ceq $plan.previous_transaction) 'Initial R6 receipt state differs'
    $r5=Read-Json $plan.five_baseline_receipt;Assert-Five $r5.Baseline
    if (Test-Path -LiteralPath $journalPath) {
        $script:journal=Read-Json $journalPath;Require ($journal.ManifestSHA256 -ceq $plan.manifest_sha256 -and $journal.PreviousReceiptSHA256 -ceq $plan.previous_receipt_sha256) 'Another release owns this journal'
    } else {
        $script:journal=[pscustomobject]@{ManifestSHA256=$plan.manifest_sha256;PreviousReceiptSHA256=$plan.previous_receipt_sha256;R6Id=$original.Id;R7Receipt=$null;State='prepared';UpdatedAt=''};Stage 'prepared'
    }
    $prior=Latest 'R6';$latest=Latest 'R7'
    if ($Action -ceq 'Prepare') {
        [pscustomobject]@{State=$journal.State;PackageValidated=$true;TransportOpened=$false;Session=$session}|ConvertTo-Json -Compress;return
    }
    if ($Action -ceq 'Original') {
        if ($prior.Data.State -ceq 'baseline-restored' -and (-not $latest -or $latest.Data.State -ceq 'baseline-restored')) {
            if ($journal.State -ceq 'r6-reinstall-started') {$script:journal.R6Id=$prior.Data.Id}
        } else {
            if ($journal.State -cne 'original-rollback-started') {Restore-Previous;Stage 'original-rollback-started'}
            $nextBeforeOriginal=Latest 'R7'
            Require (-not $nextBeforeOriginal -or $nextBeforeOriginal.Data.State -ceq 'baseline-restored') 'R7 still owns its live modules'
            $null=Invoke-Manager 'R6' 'Rollback' 'original-rollback'
            Require ((Latest 'R6').Data.State -ceq 'baseline-restored') 'Original rollback has not committed'
        }
        Verify-Five;Stage 'original-five-independently-verified'
    } elseif ($Action -cne 'Install') {Restore-Previous}
    elseif ($latest -and $latest.Data.State -ceq 'installed-and-readback-verified' -and $journal.State -cne 'r7-return-to-r6-started') {
        Require ($prior.Data.State -ceq 'installed-and-readback-verified') 'R6 transaction is inconsistent with installed R7';Verify-R7 $latest
    } else {
        Restore-Previous;Stage 'r7-install-started';$null=Invoke-Manager 'R7' 'Install' 'r7-install';Verify-R7 (Latest 'R7')
    }
    [pscustomobject]@{State=$journal.State;R6Transaction=$journal.R6Id;R7Receipt=$journal.R7Receipt;Session=$session}|ConvertTo-Json -Compress
} finally {for ($i=$leases.Count-1;$i -ge 0;$i--) {$leases[$i].ReleaseMutex();$leases[$i].Dispose()}}
