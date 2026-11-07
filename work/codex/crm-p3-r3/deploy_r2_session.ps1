[CmdletBinding()]
param([ValidateSet('Preflight','RollbackR1','InstallR2','VerifyR2')][string]$Stage='Preflight')
$ErrorActionPreference='Stop'
$root='D:\RE4\work\codex\crm-p3-r2'
$oldBundle='D:\RE4\mods\crm-p3-r1'
$newBundle='D:\RE4\mods\crm-p3-r2'
$oldReceipt='D:\RE4\work\codex\crm-p3-r1\deployments\20261105-221455-1c23f400\receipt.json'
$oldRecord='D:\RE4\work\codex\crm-p3-r1\deployments'
function Assert($Value,[string]$Message){if(-not $Value){throw $Message}}
function Hash([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json}
function WriteJson([string]$Path,$Value){$Value | ConvertTo-Json -Depth 25 | Set-Content -LiteralPath $Path -Encoding UTF8}
Assert ((Hash "$oldBundle\manifest.json") -ceq '39a20e3e318f44558cfe70a99801e467aa20624aeadb0afd23896a940da1a6b7') 'R1 manifest changed'
Assert ((Hash "$oldBundle\manage-crm-p3.ps1") -ceq 'df3f3ae1086855cf2187c653bab2bfe6d42b133628967295179cbde1bbe78f13') 'R1 installer changed'
Assert ((Hash "$newBundle\manifest.json") -ceq '773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6') 'R2 manifest changed'
Assert ((Hash "$newBundle\manage-crm-p3.ps1") -ceq 'f8c41d02238b9ed786945ef8e65bbf36a15f896b934df882164387ff3900c2bf') 'R2 installer changed'
$previous=ReadJson $oldReceipt
Assert ($previous.Id -ceq '573b200f42954232bafaad7cc2ce0053') 'R1 transaction changed'
Assert ((Get-Content -LiteralPath "$oldRecord\latest-receipt.txt" -Raw).Trim() -ieq $oldReceipt) 'R1 latest receipt changed'
$pointer=Join-Path $root 'current-upgrade.txt'
if($Stage -ceq 'Preflight') {
 Assert (-not (Test-Path -LiteralPath $pointer)) 'An R2 upgrade session already exists; inspect it before starting another'
 $session=Join-Path "$root\upgrades" ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
 New-Item -ItemType Directory -Path $session | Out-Null
 Set-Content -LiteralPath $pointer -Value $session -Encoding UTF8
 Copy-Item -LiteralPath $oldReceipt -Destination "$session\r1-receipt-before.json"
 $meta=[pscustomobject]@{CreatedAt=(Get-Date).ToString('o');State='preflight-started';PreviousReceipt=$oldReceipt;NextReceipt=$null;Session=$session}
 WriteJson "$session\session.json" $meta
} else {
 $session=(Get-Content -LiteralPath $pointer -Raw).Trim()
 Assert ($session.StartsWith("$root\upgrades\",[StringComparison]::OrdinalIgnoreCase)) 'Session path outside upgrade directory'
 $meta=ReadJson "$session\session.json"
}
function Invoke-Manager([string]$Bundle,[string]$Action,[string]$File,[switch]$Validate) {
 $p=@{ManifestPath="$Bundle\manifest.json"}
 if($Validate){$p.ValidateOnly=$true}else{$p.Action=$Action}
 $output=& "$Bundle\manage-crm-p3.ps1" @p | Out-String
 $parsed=$output | ConvertFrom-Json
 WriteJson "$session\$File" $parsed
 return $parsed
}
function Assert-Installed($Inventory,$Manifest,[string]$Folder) {
 $active=@($Inventory | Where-Object {$_.Active})
 Assert ($active.Count -eq 3) 'Active set must contain exactly three modules'
 foreach($m in $Manifest.modules) {
   $match=@($active | Where-Object {$_.Module -ceq $m.name -and $_.Folder -ceq $Folder -and $_.ActualName -ceq $m.patch_file -and $_.SHA256 -ceq $m.patch_sha256 -and $_.Bytes -eq $m.patch_size})
   Assert ($match.Count -eq 1) ('Installed module differs: '+$m.name)
 }
 return $active
}
function Assert-Baseline($Inventory,$Receipt) {
 $active=@($Inventory | Where-Object {$_.Active})
 Assert ($active.Count -eq 5 -and @($Receipt.Baseline).Count -eq 5) 'Expected exact five-entry baseline'
 foreach($e in $Receipt.Baseline) {
   Assert (@($active | Where-Object {$_.Module -ceq $e.Module -and $_.Folder -ceq $e.Folder -and $_.ActualName -ceq $e.ActualName -and $_.SHA256 -ceq $e.SHA256 -and $_.Bytes -eq $e.Bytes}).Count -eq 1) 'Baseline path/name/hash differs'
 }
 return $active
}
switch($Stage) {
 'Preflight' {
   Assert ($previous.State -ceq 'installed-and-readback-verified') 'R1 not in installed state'
   $frozen=ReadJson "$newBundle\FROZEN.json"
   foreach($item in $frozen.files.PSObject.Properties){Assert ((Hash (Join-Path $newBundle $item.Name)) -ceq $item.Value) ('Frozen bundle differs: '+$item.Name)}
   $validated=Invoke-Manager $newBundle Status 'r2-validate-only.json' -Validate
   Assert ($validated.Validated -and -not $validated.TransportOpened) 'R2 payload validation failed'
   $inventory=Invoke-Manager $oldBundle Status 'r1-before-status.json'
   $active=Assert-Installed $inventory (ReadJson "$oldBundle\manifest.json") 'RE4-CRM-P3R1'
   $meta.State='preflight-verified'
 }
 'RollbackR1' {
   Assert ($meta.State -ceq 'preflight-verified') 'Run verified preflight before rollback'
   $result=Invoke-Manager $oldBundle Rollback 'r1-rollback-result.json'
   Assert ((ReadJson $oldReceipt).State -ceq 'baseline-restored') 'R1 did not restore baseline'
   $inventory=Invoke-Manager $oldBundle Status 'baseline-status.json'
   $active=Assert-Baseline $inventory (ReadJson "$session\r1-receipt-before.json")
   $meta.State='baseline-restored-and-independently-readback-verified'
 }
 'InstallR2' {
   Assert ($meta.State -ceq 'baseline-restored-and-independently-readback-verified') 'Baseline must be restored and verified before R2'
   $result=Invoke-Manager $newBundle Install 'r2-install-result.json'
   $meta.NextReceipt=$result.Receipt
   $receipt=ReadJson $result.Receipt
   Assert ($receipt.State -ceq 'installed-and-readback-verified') 'R2 not installed and verified'
   $null=Assert-Baseline (@($receipt.Baseline | ForEach-Object {[pscustomobject]@{Active=$true;Module=$_.Module;Folder=$_.Folder;ActualName=$_.ActualName;SHA256=$_.SHA256;Bytes=$_.Bytes}})) (ReadJson "$session\r1-receipt-before.json")
   $meta.State='r2-installer-readback-verified'
 }
 'VerifyR2' {
   Assert ($meta.State -ceq 'r2-installer-readback-verified') 'R2 installation not finished'
   $inventory=Invoke-Manager $newBundle Status 'r2-post-install-status.json'
   $active=Assert-Installed $inventory (ReadJson "$newBundle\manifest.json") 'RE4-CRM-P3R2'
   $receipt=ReadJson $meta.NextReceipt
   $receiptDir=Split-Path $meta.NextReceipt
   Copy-Item -LiteralPath "$newBundle\manifest.json" -Destination "$receiptDir\frozen-manifest.json"
   Copy-Item -LiteralPath "$newBundle\manage-crm-p3.ps1" -Destination "$receiptDir\frozen-manage-crm-p3.ps1"
   Copy-Item -LiteralPath "$session\r2-post-install-status.json" -Destination "$receiptDir\post-install-status.json"
   Copy-Item -LiteralPath $meta.NextReceipt -Destination "$session\r2-receipt-verified.json"
   $meta.State='r2-installed-and-independently-readback-verified'
 }
}
WriteJson "$session\session.json" $meta
[pscustomobject]@{Stage=$Stage;State=$meta.State;Session=$session;NextReceipt=$meta.NextReceipt;Active=$active} | ConvertTo-Json -Depth 8
