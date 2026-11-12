[CmdletBinding()]
param(
    [ValidateSet('Prepare','Install','Rollback')][string]$Action='Prepare',
    [string]$PlanPath=''
)
$ErrorActionPreference='Stop'
if (-not $PlanPath) {$PlanPath=Join-Path $PSScriptRoot 'deployment-plan.json'}

function Read-Json([string]$Path) { Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json }
function Hash([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Require($Condition,[string]$Message) { if (-not $Condition) {throw $Message} }
function Write-Record([string]$Path,$Value) {
    $temp=$Path+'.tmp-'+[guid]::NewGuid().ToString('N')
    $json=ConvertTo-Json -InputObject $Value -Depth 30
    [IO.File]::WriteAllText($temp,$json,[Text.UTF8Encoding]::new($false))
    if (Test-Path -LiteralPath $Path) { [IO.File]::Replace($temp,$Path,[NullString]::Value) }
    else { [IO.File]::Move($temp,$Path) }
}
function Within([string]$Root,[string]$Path) {
    $prefix=[IO.Path]::GetFullPath($Root).TrimEnd('\')+'\'
    [IO.Path]::GetFullPath($Path).StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)
}
function Stage([string]$Name) {
    $script:journal.State=$Name
    $script:journal.UpdatedAt=(Get-Date).ToString('o')
    Write-Record $journalPath $script:journal
}
function Match-Baseline($Entries,$Original) {
    $rows=@($Entries); $expected=@($Original.Baseline)
    Require ($rows.Count -eq 5 -and $expected.Count -eq 5) 'Expected the five original R5 baseline files'
    foreach ($e in $expected) {
        $found=@($rows | Where-Object {$_.Module -ceq $e.Module -and $_.Folder -ceq $e.Folder -and $_.ActualName -ceq $e.ActualName -and $_.SHA256 -ceq $e.SHA256 -and $_.Bytes -eq $e.Bytes})
        Require ($found.Count -eq 1) ('Baseline entry changed: '+$e.Folder+'/'+$e.ActualName)
    }
}
function Check-Version($Inventory,$Manifest) {
    $active=@($Inventory | Where-Object {$_.Active})
    Require ($active.Count -eq 4) 'Expected exactly four enabled modules for this title'
    foreach ($m in $Manifest.modules) {
        $entry=@($active | Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $Manifest.id -and $_.ActualName -ceq $m.patch_file -and $_.SHA256 -ceq $m.patch_sha256 -and $_.Bytes -eq $m.patch_size})
        Require ($entry.Count -eq 1) ('Active module differs: '+$m.name)
    }
}
function Invoke-Manager([string]$Version,[string]$Task,[string]$Report) {
    if ($Version -ceq 'R5') { $path=$previousManager; $argsToUse=@{ManifestPath=$previousManifestPath;RecordRoot=$previousRecords} }
    else {
        $path=$manager; $argsToUse=@{ManifestPath=$manifestPath;RecordRoot=$nextRecords}
        if ($Task -ceq 'Install') { $argsToUse.ExpectedBaselineReceipt=$beforePath }
    }
    $output=& $path -Action $Task @argsToUse | Out-String
    $result=$output | ConvertFrom-Json
    Write-Record (Join-Path $session $Report) $result
    return $result
}
function Current-R6 {
    $pointer=Join-Path $nextRecords 'latest-receipt.txt'
    if (-not (Test-Path -LiteralPath $pointer)) {return $null}
    $path=[IO.Path]::GetFullPath((Get-Content -LiteralPath $pointer -Raw -Encoding UTF8).Trim())
    Require (Within $nextRecords $path) 'R6 latest receipt path is outside its records directory'
    $r=Read-Json $path
    Require ($r.SchemaVersion -eq 1 -and $r.Bundle -ceq 'RE4-CRM-P3R6' -and $r.Id -cmatch '^[a-f0-9]{32}$' -and $r.ManifestSHA256 -ceq $plan.manifest_sha256 -and @($r.Modules).Count -eq 4) 'R6 receipt identity differs'
    Match-Baseline $r.Baseline $original
    [pscustomobject]@{Path=$path;Data=$r}
}
function Verify-Baseline {
    $inventory=Invoke-Manager R6 Status 'baseline-status.json'
    Match-Baseline @($inventory | Where-Object {$_.Active}) $original
    Stage 'baseline-verified'
}
function Verify-Installed($Latest) {
    Require ($Latest -and $Latest.Data.State -ceq 'installed-and-readback-verified') 'R6 install did not commit'
    $inventory=Invoke-Manager R6 Status 'r6-post-install-status.json'
    Check-Version $inventory $manifest
    $receiptDir=Split-Path -Parent $Latest.Path
    Copy-Item -LiteralPath $manifestPath -Destination (Join-Path $receiptDir 'frozen-manifest.json') -Force
    Copy-Item -LiteralPath $manager -Destination (Join-Path $receiptDir 'frozen-manage-crm-p3.ps1') -Force
    Copy-Item -LiteralPath (Join-Path $session 'r6-post-install-status.json') -Destination (Join-Path $receiptDir 'post-install-status.json') -Force
    $script:journal.NextReceipt=$Latest.Path
    Stage 'r6-installed-and-independently-readback-verified'
}

$plan=Read-Json $PlanPath
$work=Split-Path -Parent ([IO.Path]::GetFullPath($PlanPath))
$nextRecords=Join-Path $work 'deployments'
$session=Join-Path $work 'upgrades\from-r5'
$journalPath=Join-Path $session 'session.json'
$beforePath=Join-Path $session 'r5-original-receipt.json'
$bundle=$plan.bundle
$manifestPath=Join-Path $bundle 'manifest.json'
$manager=Join-Path $bundle 'manage-crm-p3.ps1'
$previousManager=$plan.previous_active_manager
$previousManifestPath=$plan.previous_manifest
$previousReceiptPath=$plan.previous_receipt
$previousRecords=$plan.previous_records
Require ($plan.version -ceq 'RE4-CRM-P3R6' -and $plan.previous_transaction -ceq '83e088d3c04543108a859cb696b1b772') 'Unexpected upgrade plan'
Require ((Hash $PSCommandPath) -ceq $plan.operator_sha256 -and (Hash $manifestPath) -ceq $plan.manifest_sha256 -and (Hash $manager) -ceq $plan.installer_sha256) 'R6 package/operator identity differs from its plan'
Require ((Hash $previousManager) -ceq 'c1e40aa5af085125592f10e89f5ddb59ee6d28b22c09e0d925ec97e621419134' -and (Hash $previousManifestPath) -ceq '9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb') 'Frozen R5 reference differs'
$manifest=Read-Json $manifestPath
$previousManifest=Read-Json $previousManifestPath
Require ($manifest.id -ceq $plan.version -and $manifest.offline_verified -eq $true -and -not $manifest.test_fixture_only -and $manifest.installer_sha256 -ceq $plan.installer_sha256) 'Expected a frozen, verified R6 manifest'
$frozenPath=Join-Path $bundle 'FROZEN.json'
Require ((Hash $frozenPath) -ceq $plan.frozen_sha256) 'R6 frozen index differs'
$frozen=Read-Json $frozenPath
Require ($frozen.manifest_sha256 -ceq $plan.manifest_sha256) 'R6 frozen manifest differs'
if ($Action -ceq 'Prepare') {
    foreach ($file in $frozen.files.PSObject.Properties) {
        $path=Join-Path $bundle $file.Name
        Require ((Within $bundle $path) -and (Hash $path) -ceq $file.Value) ('R6 frozen file differs: '+$file.Name)
    }
}
$validation=(& $manager -ValidateOnly -ManifestPath $manifestPath | Out-String) | ConvertFrom-Json
Require ($validation.Validated -and -not $validation.TransportOpened -and @($validation.Modules).Count -eq 4) 'R6 local preflight failed'
$currentPrevious=(Get-Content -LiteralPath (Join-Path $previousRecords 'latest-receipt.txt') -Encoding UTF8 -Raw).Trim()
Require ((Within $previousRecords $previousReceiptPath) -and [IO.Path]::GetFullPath($currentPrevious) -ieq [IO.Path]::GetFullPath($previousReceiptPath)) 'R5 latest receipt no longer matches'

$mutex=[Threading.Mutex]::new($false,'Local\RE4-R6-Upgrade')
$held=$false
try {
    try { $held=$mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] {$held=$true}
    Require $held 'Another R6 operator is running; inspect the existing session'
    $null=New-Item -ItemType Directory -Force -Path $session
    if (-not (Test-Path -LiteralPath $beforePath)) {
        Require ((Hash $previousReceiptPath) -ceq $plan.previous_receipt_sha256) 'R5 receipt changed before preserving the original transaction'
        Copy-Item -LiteralPath $previousReceiptPath -Destination $beforePath
    }
    Require ((Hash $beforePath) -ceq $plan.previous_receipt_sha256) 'Preserved R5 receipt differs'
    $original=Read-Json $beforePath
    $old=Read-Json $previousReceiptPath
    Require ($original.State -ceq 'installed-and-readback-verified' -and $original.Id -ceq $plan.previous_transaction -and $original.ManifestSHA256 -ceq (Hash $previousManifestPath) -and $old.Id -ceq $original.Id -and $old.ManifestSHA256 -ceq $original.ManifestSHA256 -and $old.Bundle -ceq 'RE4-CRM-P3R5') 'Unexpected installed R5 transaction'
    Match-Baseline $old.Baseline $original
    if (Test-Path -LiteralPath $journalPath) {
        $script:journal=Read-Json $journalPath
        Require ($script:journal.ManifestSHA256 -ceq $plan.manifest_sha256 -and $script:journal.PreviousReceiptSHA256 -ceq $plan.previous_receipt_sha256) 'Another release owns this upgrade session'
    } else {
        $script:journal=[pscustomobject]@{ManifestSHA256=$plan.manifest_sha256;PreviousReceiptSHA256=$plan.previous_receipt_sha256;State='prepared';UpdatedAt=(Get-Date).ToString('o');NextReceipt=$null}
        Stage 'prepared'
    }
    if ($Action -ceq 'Prepare') {
        [pscustomobject]@{State=$script:journal.State;PackageValidated=$true;TransportOpened=$false;Session=$session} | ConvertTo-Json -Compress
        return
    }
    $latest=Current-R6
    if ($Action -ceq 'Rollback') {
        Require ($latest -and $old.State -ceq 'baseline-restored') 'No R6 transaction to roll back'
        if ($latest.Data.State -cne 'baseline-restored') {
            Stage 'r6-rollback-started'
            $null=Invoke-Manager R6 Rollback 'r6-rollback-result.json'
            Require ((Current-R6).Data.State -ceq 'baseline-restored') 'R6 rollback did not commit'
        }
        Verify-Baseline
        Stage 'r6-rolled-back-and-independently-readback-verified'
    } elseif ($latest -and $latest.Data.State -ceq 'installed-and-readback-verified') {
        Require ($old.State -ceq 'baseline-restored') 'R6 and R5 receipts conflict'
        Verify-Installed $latest
    } else {
        if ($old.State -ceq 'installed-and-readback-verified') {
            Require (-not $latest) 'Unexpected R6 receipt while R5 remains installed'
            if ($script:journal.State -cne 'r5-rollback-started') {
                Check-Version (Invoke-Manager R5 Status 'r5-before-status.json') $previousManifest
                Stage 'r5-rollback-started'
            }
            $null=Invoke-Manager R5 Rollback 'r5-rollback-result.json'
            $old=Read-Json $previousReceiptPath
        }
        Require ($old.State -ceq 'baseline-restored') 'R5 rollback did not commit'
        if ($latest -and $latest.Data.State -cne 'baseline-restored') {
            Stage 'r6-recovering-interrupted-install'
            $null=Invoke-Manager R6 Rollback 'r6-interrupted-recovery.json'
            Require ((Current-R6).Data.State -ceq 'baseline-restored') 'R6 partial install could not be recovered'
        }
        Verify-Baseline
        Stage 'r6-install-started'
        $null=Invoke-Manager R6 Install 'r6-install-result.json'
        Verify-Installed (Current-R6)
    }
    [pscustomobject]@{State=$script:journal.State;Receipt=$script:journal.NextReceipt;Session=$session} | ConvertTo-Json -Compress
} finally {
    if ($held) {$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
