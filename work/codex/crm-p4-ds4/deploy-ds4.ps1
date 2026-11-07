[CmdletBinding()]
param([ValidateSet('Prepare','Install','Rollback')][string]$Action='Prepare', [string]$RecordRoot='')
$ErrorActionPreference='Stop'
function Hash($path){(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson($path){Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json}
function Require($value,$message){if(-not $value){throw $message}}
$binding=ReadJson (Join-Path $PSScriptRoot 'deployment-binding.json')
$manager=Join-Path $PSScriptRoot 'manage-ds4.ps1'
$manifest=Join-Path $binding.candidate 'manifest.json'
$acceptance=ReadJson (Join-Path $PSScriptRoot 'acceptance.json')
Require ((Hash $manager) -ceq $binding.manager_sha256) 'Manager changed'
Require ((Hash $manifest) -ceq $binding.manifest_sha256) 'Candidate manifest changed'
Require ($acceptance.passed -eq $true -and $acceptance.manifest_sha256 -ceq $binding.manifest_sha256) 'Acceptance differs from candidate'
foreach($entry in $acceptance.evidence.PSObject.Properties){
    Require ((Hash (Join-Path $PSScriptRoot $entry.Name)) -ceq $entry.Value) ('Evidence changed: '+$entry.Name)
}
Require ((Hash $binding.baseline_receipt) -ceq $binding.baseline_receipt_sha256) 'DS3-HAND installation receipt changed'
$base=ReadJson $binding.baseline_receipt
Require ($base.State -ceq 'installed-and-readback-verified' -and $base.Id -ceq 'a8275b7f7419498389a304e04161aca3') 'DS3-HAND installation not confirmed'
$local=(& $manager -ValidateOnly -ManifestPath $manifest | Out-String) | ConvertFrom-Json
Require ($local.Validated -eq $true -and $local.TransportOpened -eq $false) 'Local validation failed'
if($Action -eq 'Prepare'){
    [pscustomobject]@{Ready=$true;Bundle='RE4-CRM-P4-DS4';Baseline='RE4-CRM-P4-DS3-HAND';TransportOpened=$false}|ConvertTo-Json
    return
}
if(-not $RecordRoot){$RecordRoot=Join-Path $PSScriptRoot 'deployments'}
$result=(& $manager -Action $Action -ManifestPath $manifest -RecordRoot $RecordRoot -ExpectedBaselineReceipt $binding.baseline_receipt | Out-String) | ConvertFrom-Json
$receipt=ReadJson $result.Receipt
Require ($receipt.ManifestSHA256 -ceq $binding.manifest_sha256) 'Unexpected transaction manifest'
if($Action -eq 'Install'){
    Require ($receipt.State -ceq 'installed-and-readback-verified') 'Installation not committed'
    $inventory=ReadJson (Join-Path (Split-Path $result.Receipt) 'post-install-status.json')
    $active=@($inventory | Where-Object {$_.Active})
    Require ($active.Count -eq 4) 'Final inventory differs'
    $target=ReadJson $manifest
    foreach($module in $target.modules){
        $match=@($active | Where-Object {$_.Folder -ceq $target.id -and $_.Module -ceq $module.name -and $_.SHA256 -ceq $module.patch_sha256 -and $_.Bytes -eq $module.patch_size})
        Require ($match.Count -eq 1) ('Final readback differs: '+$module.name)
    }
}else{Require ($receipt.State -ceq 'baseline-restored') 'Rollback not committed'}
[pscustomobject]@{Receipt=$result.Receipt;State=$receipt.State;Transaction=$receipt.Id}|ConvertTo-Json
