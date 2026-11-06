[CmdletBinding()]
param([ValidateSet('Prepare','Install','Rollback')][string]$Action='Prepare',[string]$ProjectRoot='D:\RE4')
$ErrorActionPreference='Stop'
function SHA([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding UTF8|ConvertFrom-Json}
function Require($Value,[string]$Why){if(-not $Value){throw $Why}}
function Confirm-Active($Rows,$Manifest){
    $active=@($Rows|Where-Object {$_.Active})
    Require ($active.Count -eq 4) 'Expected exactly four active modules'
    foreach($m in $Manifest.modules){
        $hits=@($active|Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $Manifest.id -and $_.ActualName -ceq $m.patch_file -and $_.Bytes -eq $m.patch_size -and $_.SHA256 -ceq $m.patch_sha256})
        Require ($hits.Count -eq 1) ('Unexpected active payload: '+$m.name)
    }
}
function Confirm-ReceiptModules($Rows,$Manifest){
    Require (@($Rows).Count -eq 4) 'Receipt has wrong module count'
    foreach($m in $Manifest.modules){
        $hit=@($Rows|Where-Object {$_.Name -ceq $m.name -and $_.ModuleId -ceq $m.module_id -and $_.File -ceq $m.patch_file -and $_.Bytes -eq $m.patch_size -and $_.SHA256 -ceq $m.patch_sha256})
        Require ($hit.Count -eq 1) ('Unexpected source receipt module: '+$m.name)
    }
}
$root=[IO.Path]::GetFullPath($ProjectRoot);$packRoot=(Split-Path (Split-Path (Split-Path $PSScriptRoot)))
$bundle=Join-Path $packRoot 'mods\crm-p4-r2-fix2'
$manifestPath=Join-Path $bundle 'manifest.json';$manager=Join-Path $PSScriptRoot 'manage-fix2.ps1'
$records=Join-Path $PSScriptRoot 'deployments'
$previousFolder=Join-Path $root 'mods\crm-p4-r2-fix';$previousManifest=Join-Path $previousFolder 'manifest.json'
$sourceRecords=Join-Path $root 'work\codex\crm-p4-r2-fix\deployments'
$source=Join-Path $sourceRecords '20261107-015348-73162666\receipt.json'
$sourcePost=Join-Path (Split-Path -Parent $source) 'post-install-status.json'
$sourceLatest=(Get-Content -LiteralPath (Join-Path $sourceRecords 'latest-receipt.txt') -Raw -Encoding UTF8).Trim()
Require ([IO.Path]::GetFullPath($sourceLatest) -ieq [IO.Path]::GetFullPath($source)) 'Installed Fix transaction pointer differs'
Require ((SHA $source) -ceq '@@SOURCE_RECEIPT@@' -and (SHA $sourcePost) -ceq '@@SOURCE_POST@@' -and (SHA $previousManifest) -ceq '@@SOURCE_MANIFEST@@') 'Installed Fix receipt, final readback or manifest changed'
$old=ReadJson $previousManifest;$base=ReadJson $source
Require ($old.id -ceq 'RE4-CRM-P4R2-Fix' -and $base.State -ceq 'installed-and-readback-verified' -and $base.Id -ceq '00de117714fb4ec494959b1c8e4ff9ca' -and $base.Bundle -ceq $old.id -and $base.ManifestSHA256 -ceq (SHA $previousManifest)) 'Unexpected installed Fix identity'
Confirm-ReceiptModules $base.Modules $old
foreach($m in $old.modules){Require ((SHA (Join-Path $previousFolder $m.patch_file)) -ceq $m.patch_sha256) ('Local Fix backup source changed: '+$m.name)}
Confirm-Active (ReadJson $sourcePost) $old
$manifest=ReadJson $manifestPath;$release=ReadJson (Join-Path $PSScriptRoot 'release.json')
$acceptPath=Join-Path $PSScriptRoot 'acceptance.json';$accept=ReadJson $acceptPath
Require ((SHA $manifestPath) -ceq '@@MANIFEST@@' -and (SHA $manager) -ceq '@@MANAGER@@' -and (SHA $acceptPath) -ceq '@@ACCEPTANCE@@') 'Fix2 manager, candidate manifest or acceptance record differs'
Require ($release.id -ceq $manifest.id -and $manifest.id -ceq 'RE4-CRM-P4R2-Fix2' -and $release.baseline -ceq $old.id -and (SHA $PSCommandPath) -ceq $release.operator_sha256 -and $release.manifest_sha256 -ceq (SHA $manifestPath) -and $release.manager_sha256 -ceq (SHA $manager) -and $release.acceptance_sha256 -ceq (SHA $acceptPath)) 'Fix2 release metadata differs'
Require ($accept.passed -eq $true -and $accept.manifest_sha256 -ceq (SHA $manifestPath) -and @($accept.modules.psobject.Properties).Count -eq 4) 'Acceptance belongs to another candidate'
foreach($m in $manifest.modules){
    $entry=$accept.modules.psobject.Properties[$m.name]
    Require ($entry -and $entry.Value -ceq $m.patch_sha256) ('Acceptance module hash differs: '+$m.name)
}
$zipPath=Join-Path $packRoot 'outputs\RE4-CRM-P4R2-Fix2-SD.zip'
Require ((SHA $zipPath) -ceq '@@ZIP@@' -and $release.sd_sha256 -ceq (SHA $zipPath)) 'Frozen local SD ZIP changed'
$common=@{ManifestPath=$manifestPath;RecordRoot=$records}
$check=(& $manager @common -ValidateOnly|Out-String)|ConvertFrom-Json
Require ($check.Validated -eq $true -and $check.TransportOpened -eq $false -and @($check.Modules).Count -eq 4) 'Local Fix2 validation failed'
if($Action -ceq 'Prepare'){
    [pscustomobject]@{Ready=$true;Bundle=$manifest.id;Modules=4;Rollback=$old.id;TransportOpened=$false;Acceptance=$acceptPath}|ConvertTo-Json
    return
}
$lock=[Threading.Mutex]::new($false,'Local\RE4-R6-Upgrade');$held=$false
try{
    try{$held=$lock.WaitOne(0)}catch [Threading.AbandonedMutexException]{$held=$true}
    Require $held 'Another RE4 operator is active'
    Require ((Get-Content -LiteralPath (Join-Path $sourceRecords 'latest-receipt.txt') -Raw -Encoding UTF8).Trim() -ieq $sourceLatest -and (SHA $source) -ceq '@@SOURCE_RECEIPT@@') 'Source transaction changed during preflight'
    $result=(& $manager -Action $Action @common -ExpectedBaselineReceipt $source|Out-String)|ConvertFrom-Json
    $record=ReadJson $result.Receipt
    Require ($record.ManifestSHA256 -ceq (SHA $manifestPath) -and $record.Bundle -ceq $manifest.id -and @($record.Baseline).Count -eq 4) 'Fix2 receipt identity mismatch'
    Confirm-ReceiptModules $record.Modules $manifest
    foreach($m in $old.modules){
        $hit=@($record.Baseline|Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $old.id -and $_.ActualName -ceq $m.patch_file -and $_.SHA256 -ceq $m.patch_sha256 -and $_.Bytes -eq $m.patch_size})
        Require ($hit.Count -eq 1 -and (SHA $hit[0].Backup) -ceq $m.patch_sha256) ('Rollback backup does not match Fix: '+$m.name)
    }
    if($Action -ceq 'Install'){
        Require ($record.State -ceq 'installed-and-readback-verified') 'Installation did not commit'
        Confirm-Active (ReadJson (Join-Path (Split-Path -Parent $result.Receipt) 'post-install-status.json')) $manifest
    }else{
        Require ($record.State -ceq 'baseline-restored') 'Rollback did not commit'
        Confirm-Active (ReadJson (Join-Path (Split-Path -Parent $result.Receipt) 'post-rollback-status.json')) $old
    }
    [pscustomobject]@{Receipt=$result.Receipt;State=$record.State;BaselineBackups=4;Transaction=$record.Id}|ConvertTo-Json
}finally{if($held){$lock.ReleaseMutex()};$lock.Dispose()}

