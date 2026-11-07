[CmdletBinding()]
param([ValidateSet('Preflight','RollbackR2','InstallR3','VerifyR3')][string]$Stage='Preflight')
$ErrorActionPreference='Stop'
$root='D:\RE4\work\codex\crm-p3-r3'
$oldBundle='D:\RE4\mods\crm-p3-r2'
$newBundle='D:\RE4\mods\crm-p3-r3'
$oldReceipt='D:\RE4\work\codex\crm-p3-r2\deployments\20261105-233505-85d61583\receipt.json'
$oldRecord='D:\RE4\work\codex\crm-p3-r2\deployments'
function Assert($Value,[string]$Message){if(-not $Value){throw $Message}}
function Hash([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json}
function WriteJson([string]$Path,$Value){$Value | ConvertTo-Json -Depth 25 | Set-Content -LiteralPath $Path -Encoding UTF8}
Assert ((Hash "$oldBundle\manifest.json") -ceq '773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6') 'R2 manifest changed'
Assert ((Hash "$oldBundle\manage-crm-p3.ps1") -ceq 'f8c41d02238b9ed786945ef8e65bbf36a15f896b934df882164387ff3900c2bf') 'R2 installer changed'
Assert ((Hash "$newBundle\manifest.json") -ceq '8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544') 'R3 manifest changed'
Assert ((Hash "$newBundle\manage-crm-p3.ps1") -ceq '42a82287466c5cd09ff1bcdc1d4d453bf3d9d8ece0b276807e7925e7bc4284e1') 'R3 installer changed'
$previous=ReadJson $oldReceipt
Assert ($previous.Id -ceq 'e11a065d656044a3924e478eaeb35306') 'R2 transaction changed'
Assert ((Get-Content -LiteralPath "$oldRecord\latest-receipt.txt" -Raw).Trim() -ieq $oldReceipt) 'R2 latest receipt changed'
$pointer=Join-Path $root 'current-upgrade.txt'
if($Stage -ceq 'Preflight') {
 Assert (-not (Test-Path -LiteralPath $pointer)) 'An R3 upgrade session already exists; inspect it before starting another'
 $session=Join-Path "$root\upgrades" ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
 New-Item -ItemType Directory -Path $session | Out-Null
 Set-Content -LiteralPath $pointer -Value $session -Encoding UTF8
 Copy-Item -LiteralPath $oldReceipt -Destination "$session\r2-receipt-before.json"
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
 Assert ($active.Count -eq @($Manifest.modules).Count) 'Active set must match the exact manifest module count'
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
   Assert ($previous.State -ceq 'installed-and-readback-verified') 'R2 not in installed state'
   $frozen=ReadJson "$newBundle\FROZEN.json"
   foreach($item in $frozen.files.PSObject.Properties){Assert ((Hash (Join-Path $newBundle $item.Name)) -ceq $item.Value) ('Frozen bundle differs: '+$item.Name)}
   $validated=Invoke-Manager $newBundle Status 'r3-validate-only.json' -Validate
   Assert ($validated.Validated -and -not $validated.TransportOpened) 'R3 payload validation failed'
   $inventory=Invoke-Manager $newBundle Status 'r2-before-status.json'
   $active=Assert-Installed $inventory (ReadJson "$oldBundle\manifest.json") 'RE4-CRM-P3R2'
   $meta.State='preflight-verified'
 }
 'RollbackR2' {
   Assert ($meta.State -ceq 'preflight-verified') 'Run verified preflight before rollback'
   $result=Invoke-Manager $oldBundle Rollback 'r2-rollback-result.json'
   Assert ((ReadJson $oldReceipt).State -ceq 'baseline-restored') 'R2 did not restore baseline'
   $inventory=Invoke-Manager $newBundle Status 'baseline-status.json'
   $active=Assert-Baseline $inventory (ReadJson "$session\r2-receipt-before.json")
   $meta.State='baseline-restored-and-independently-readback-verified'
 }
 'InstallR3' {
   Assert ($meta.State -ceq 'baseline-restored-and-independently-readback-verified') 'Baseline must be restored and verified before R3'
   $result=Invoke-Manager $newBundle Install 'r3-install-result.json'
   $meta.NextReceipt=$result.Receipt
   $receipt=ReadJson $result.Receipt
   Assert ($receipt.State -ceq 'installed-and-readback-verified') 'R3 not installed and verified'
   $null=Assert-Baseline (@($receipt.Baseline | ForEach-Object {[pscustomobject]@{Active=$true;Module=$_.Module;Folder=$_.Folder;ActualName=$_.ActualName;SHA256=$_.SHA256;Bytes=$_.Bytes}})) (ReadJson "$session\r2-receipt-before.json")
   $meta.State='r3-installer-readback-verified'
 }
 'VerifyR3' {
   Assert ($meta.State -ceq 'r3-installer-readback-verified') 'R3 installation not finished'
   $inventory=Invoke-Manager $newBundle Status 'r3-post-install-status.json'
   $active=Assert-Installed $inventory (ReadJson "$newBundle\manifest.json") 'RE4-CRM-P3R3'
   $receipt=ReadJson $meta.NextReceipt
   $receiptDir=Split-Path $meta.NextReceipt
   Copy-Item -LiteralPath "$newBundle\manifest.json" -Destination "$receiptDir\frozen-manifest.json"
   Copy-Item -LiteralPath "$newBundle\manage-crm-p3.ps1" -Destination "$receiptDir\frozen-manage-crm-p3.ps1"
   Copy-Item -LiteralPath "$session\r3-post-install-status.json" -Destination "$receiptDir\post-install-status.json"
   Copy-Item -LiteralPath $meta.NextReceipt -Destination "$session\r3-receipt-verified.json"
   $meta.State='r3-installed-and-independently-readback-verified'
 }
}
WriteJson "$session\session.json" $meta
[pscustomobject]@{Stage=$Stage;State=$meta.State;Session=$session;NextReceipt=$meta.NextReceipt;Active=$active} | ConvertTo-Json -Depth 8
