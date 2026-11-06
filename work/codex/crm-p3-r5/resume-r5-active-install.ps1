[CmdletBinding()]
param([switch]$BaselineOnly)
$ErrorActionPreference='Stop'
$work=$PSScriptRoot
$plan=Get-Content -LiteralPath (Join-Path $work 'deployment-plan.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$r5ActiveFileManager=Join-Path $work 'manage-r5-active-files.ps1'
$sessionDir=[IO.Path]::GetFullPath((Get-Content -LiteralPath (Join-Path $work 'current-upgrade.txt') -Raw -Encoding UTF8).Trim())
if (-not $sessionDir.StartsWith(([IO.Path]::GetFullPath((Join-Path $work 'upgrades'))+'\'),[StringComparison]::OrdinalIgnoreCase)) {throw 'Unexpected session path'}
function Load-Record([string]$Name) {Get-Content -LiteralPath (Join-Path $sessionDir $Name) -Raw -Encoding UTF8 | ConvertFrom-Json}
$prior=Get-Content -LiteralPath $plan.previous_receipt -Raw -Encoding UTF8 | ConvertFrom-Json
$completedRollback=Load-Record 'r4-rollback-result.json'
if ($prior.Id -cne $plan.current_installed_transaction -or $prior.State -cne 'baseline-restored' -or
    $completedRollback.Status -cne 'Exact transaction baseline restored and read back' -or $completedRollback.Receipt -ine $plan.previous_receipt -or
    (Get-FileHash -LiteralPath (Join-Path $sessionDir 'r4-receipt-before.json')).Hash -ine $plan.previous_receipt_sha256) {throw 'Missing confirmed R4 rollback or original baseline receipt'}
$operator=$plan.script
if ((Get-FileHash -LiteralPath $operator).Hash -ine '2068f7555730181af5a587002f53df77bb3502a374ede4b4ac9ec6790473a685') {throw 'Unexpected R5 deployment operator'}
$body=[IO.File]::ReadAllText($operator)
function Replace-Once([string]$Source,[string]$Old,[string]$New) {
    if ($Source.IndexOf($Old) -lt 0 -or $Source.IndexOf($Old) -ne $Source.LastIndexOf($Old)) {throw 'Unexpected deployment operator instructions'}
    $Source.Replace($Old,$New)
}
# Replay the saved successful rollback result, then perform the original
# independent five-file baseline check. All subsequent state gates, staging,
# receipt updates and final independent four-module verification still run.
$body=Replace-Once $body '$result=Invoke-Manager $oldBundle Rollback ''r4-rollback-result.json''' '$result=ReadJson "$session\r4-rollback-result.json"'
$body=Replace-Once $body '$output=& "$Bundle\manage-crm-p3.ps1" @p | Out-String' '$output=& $r5ActiveFileManager @p | Out-String'
$entry=[scriptblock]::Create($body)
$record=[ordered]@{Started=(Get-Date).ToString('o');Session=$sessionDir;OriginalManager=$plan.installer_sha256;OriginalOperator=$plan.script_sha256;ActiveManagerSHA256=(Get-FileHash -LiteralPath $r5ActiveFileManager).Hash.ToLowerInvariant();RecoveryOperatorSHA256=(Get-FileHash -LiteralPath $PSCommandPath).Hash.ToLowerInvariant();Scope='Inventory only reads potentially active displayed names, with visible and hidden extensions; successful R4 rollback is replayed from its receipt';Stages=@()}
if (Test-Path -LiteralPath (Join-Path $sessionDir 'active-scan-operator.json')) {
    $history=Load-Record 'active-scan-operator.json'
    $record.Started=$history.Started
    $record.Stages=@($history.Stages)
}
$meta=Load-Record 'session.json'
foreach($step in @(
  @{Before='preflight-verified'; Name='RollbackR4'; After='baseline-restored-and-independently-readback-verified'},
  @{Before='baseline-restored-and-independently-readback-verified'; Name='InstallR5'; After='r5-installer-readback-verified'},
  @{Before='r5-installer-readback-verified'; Name='VerifyR5'; After='r5-installed-and-independently-readback-verified'}
)) {
    if ($BaselineOnly -and $step.Name -cne 'RollbackR4') {break}
    if ($meta.State -cne $step.Before) {continue}
    if ($step.Name -ceq 'RollbackR4' -and (Test-Path -LiteralPath (Join-Path $work 'deployments\latest-receipt.txt'))) {throw 'R5 receipt already exists before baseline verification'}
    $stageResult=(& $entry -Stage $step.Name | Out-String | ConvertFrom-Json)
    $meta=Load-Record 'session.json'
    if ($meta.State -cne $step.After -or $stageResult.State -cne $step.After) {throw 'Stage result mismatch'}
    $record.Stages+=@{Name=$step.Name;Completed=(Get-Date).ToString('o');State=$meta.State}
    $record | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $sessionDir 'active-scan-operator.json') -Encoding UTF8
    [pscustomobject]@{Stage=$step.Name;State=$meta.State;Receipt=$meta.NextReceipt} | ConvertTo-Json -Compress
}
if ($BaselineOnly -and $meta.State -in @('baseline-restored-and-independently-readback-verified','r5-installer-readback-verified','r5-installed-and-independently-readback-verified')) {return}
if ($meta.State -cne 'r5-installed-and-independently-readback-verified') {throw 'Unrecognized or incomplete upgrade state'}
