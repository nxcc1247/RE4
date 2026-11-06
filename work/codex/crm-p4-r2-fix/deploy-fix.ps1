[CmdletBinding()]
param([ValidateSet('Prepare','Install','Rollback')][string]$Action='Prepare')
$ErrorActionPreference='Stop'
$root=Split-Path (Split-Path (Split-Path $PSScriptRoot))
$manifest=Join-Path $root 'mods\crm-p4-r2-fix\manifest.json'
$previous=Join-Path $root 'mods\crm-p4-r2-test\manifest.json'
$manager=Join-Path $PSScriptRoot 'manage-fix.ps1'
$records=Join-Path $PSScriptRoot 'deployments'
$baseDir=Join-Path $root 'work\codex\crm-p4-r2-test\deployments'
$baseline=Join-Path $baseDir '20261107-011925-b81678b4\receipt.json'
function SHA([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding UTF8|ConvertFrom-Json}
function Require($Value,[string]$Message){if (-not $Value){throw $Message}}
Require ((SHA $previous) -ceq '0aa90e0035516bd03e4d79f4d9e96b2f60ba0b645f76c8080beb9af92bbdc1ba') 'P4R2-Test manifest changed'
Require ((SHA $baseline) -ceq 'dadf4580c673d8e0f6285007403f192d98a33b728a7bfa1646ac17a4e51abb6e') 'P4R2-Test installation receipt changed'
Require ((SHA $manifest) -ceq 'aa1a89e05c74bfac3cb0c8893990442a0dc0846fc3c6996eb48d16aeab183eff') 'Test manifest changed'
$verified=ReadJson (Join-Path $PSScriptRoot 'release.json')
Require ((SHA $manager) -ceq $verified.manager_sha256 -and $verified.manifest_sha256 -ceq (SHA $manifest)) 'Unexpected test manager'
$base=ReadJson $baseline
Require ($base.State -ceq 'installed-and-readback-verified' -and $base.Id -ceq '5bb255ba12ab4846bf117001c2958167' -and $base.Bundle -ceq 'RE4-CRM-P4R2-Test' -and $base.ManifestSHA256 -ceq (SHA $previous)) 'P4R2-Test baseline identity changed'
$activePointer=(Get-Content -LiteralPath (Join-Path $baseDir 'latest-receipt.txt') -Raw -Encoding UTF8).Trim()
Require ([IO.Path]::GetFullPath($activePointer) -ieq [IO.Path]::GetFullPath($baseline)) 'P4R2-Test transaction has changed'
$common=@{ManifestPath=$manifest;RecordRoot=$records}
$check=(& $manager @common -ValidateOnly | Out-String) | ConvertFrom-Json
Require ($check.Validated -eq $true -and $check.TransportOpened -eq $false -and @($check.Modules).Count -eq 4) 'Local payload validation failed'
if ($Action -ceq 'Prepare') {
    [pscustomobject]@{Ready=$true;Bundle='RE4-CRM-P4R2-Fix';Modules=4;Rollback='RE4-CRM-P4R2-Test';TransportOpened=$false}|ConvertTo-Json
    return
}
$lock=[Threading.Mutex]::new($false,'Local\RE4-R6-Upgrade')
$held=$false
try {
    try {$held=$lock.WaitOne(0)} catch [Threading.AbandonedMutexException] {$held=$true}
    Require $held 'Another RE4 installation is active'
    $result=(& $manager -Action $Action @common -ExpectedBaselineReceipt $baseline | Out-String) | ConvertFrom-Json
    $record=ReadJson $result.Receipt
    Require ($record.ManifestSHA256 -ceq (SHA $manifest) -and @($record.Modules).Count -eq 4) 'Wrong transaction receipt'
    $prior=ReadJson $previous
    foreach($m in $prior.modules){
        $match=@($record.Baseline|Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $prior.id -and $_.ActualName -ceq $m.patch_file -and $_.SHA256 -ceq $m.patch_sha256 -and $_.Bytes -eq $m.patch_size})
        Require ($match.Count -eq 1 -and (SHA $match[0].Backup) -ceq $m.patch_sha256) ('Cannot confirm rollback backup for '+$m.name)
    }
    if ($Action -ceq 'Install'){
        Require ($record.State -ceq 'installed-and-readback-verified') 'Installation did not commit'
        $target=ReadJson $manifest
        $postPath=Join-Path (Split-Path -Parent $result.Receipt) 'post-install-status.json'
        $active=@(ReadJson $postPath|Where-Object {$_.Active})
        Require ($active.Count -eq 4) 'Final active inventory differs'
        foreach($m in $target.modules){
            $n=@($active|Where-Object {$_.Folder -ceq $target.id -and $_.Module -ceq $m.name -and $_.ActualName -ceq $m.patch_file -and $_.Bytes -eq $m.patch_size -and $_.SHA256 -ceq $m.patch_sha256})
            Require ($n.Count -eq 1) ('Final readback differs for '+$m.name)
        }
    } else {Require ($record.State -ceq 'baseline-restored') 'Rollback did not commit'}
    [pscustomobject]@{Receipt=$result.Receipt;State=$record.State;BaselineBackups=4;Transaction=$record.Id}|ConvertTo-Json
} finally {if($held){$lock.ReleaseMutex()};$lock.Dispose()}
