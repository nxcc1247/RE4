[CmdletBinding()]
param([ValidateSet('Preflight','RollbackR4','InstallR5','VerifyR5')][string]$Stage='Preflight')
$ErrorActionPreference='Stop'
$root='D:\RE4\work\codex\crm-p3-r5'
$oldBundle='D:\RE4\mods\crm-p3-r4'
$newBundle='D:\RE4\mods\crm-p3-r5'
$oldReceipt='D:\RE4\work\codex\crm-p3-r4\deployments\20261106-034912-5d221730\receipt.json'
$oldRecord='D:\RE4\work\codex\crm-p3-r4\deployments'
function Assert($Value,[string]$Message){if(-not $Value){throw $Message}}
function Hash([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json}
function WriteJson([string]$Path,$Value){$Value | ConvertTo-Json -Depth 25 | Set-Content -LiteralPath $Path -Encoding UTF8}
Assert ((Hash "$oldBundle\manifest.json") -ceq '3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622') 'R4 manifest changed'
Assert ((Hash "$oldBundle\manage-crm-p3.ps1") -ceq 'a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d') 'R4 installer changed'
Assert ((Hash "$newBundle\manifest.json") -ceq '9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb') 'R5 manifest changed'
Assert ((Hash "$newBundle\manage-crm-p3.ps1") -ceq 'a40dda056a050747ff854f4309b1b497296996693d21e7c0715fa6906adcc0f9') 'R5 installer changed'
$previous=ReadJson $oldReceipt
Assert ($previous.Id -ceq 'af4cc0a3a6114a899bf7f1071e759244') 'R4 transaction changed'
Assert ((Get-Content -LiteralPath "$oldRecord\latest-receipt.txt" -Raw).Trim() -ieq $oldReceipt) 'R4 latest receipt changed'
$pointer=Join-Path $root 'current-upgrade.txt'
if($Stage -ceq 'Preflight') {
 Assert (-not (Test-Path -LiteralPath $pointer)) 'An R5 upgrade session already exists; inspect it before starting another'
 $session=Join-Path "$root\upgrades" ((Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8))
 New-Item -ItemType Directory -Path $session | Out-Null
 Set-Content -LiteralPath $pointer -Value $session -Encoding UTF8
 Copy-Item -LiteralPath $oldReceipt -Destination "$session\r4-receipt-before.json"
 $meta=[pscustomobject]@{CreatedAt=(Get-Date).ToString('o');State='preflight-started';PreviousReceipt=$oldReceipt;NextReceipt=$null;Session=$session}
 WriteJson "$session\session.json" $meta
} else {
 $session=(Get-Content -LiteralPath $pointer -Raw).Trim()
 Assert ($session.StartsWith("$root\upgrades\",[StringComparison]::OrdinalIgnoreCase)) 'Session path outside upgrade directory'
 $meta=ReadJson "$session\session.json"
}
function Invoke-Manager([string]$Bundle,[string]$Action,[string]$File,[switch]$Validate) {
 $p=@{ManifestPath="$Bundle\manifest.json"}
 if($Action -in @('Install','Rollback')){$p.RecordRoot=if($Bundle -ceq $oldBundle){$oldRecord}else{"$root\deployments"}}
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
   Assert ($previous.State -ceq 'installed-and-readback-verified') 'R4 not in installed state'
   $frozen=ReadJson "$newBundle\FROZEN.json"
   foreach($item in $frozen.files.PSObject.Properties){Assert ((Hash (Join-Path $newBundle $item.Name)) -ceq $item.Value) ('Frozen bundle differs: '+$item.Name)}
   $validated=Invoke-Manager $newBundle Status 'r5-validate-only.json' -Validate
   Assert ($validated.Validated -and -not $validated.TransportOpened) 'R5 payload validation failed'
   $inventory=Invoke-Manager $newBundle Status 'r4-before-status.json'
   $active=Assert-Installed $inventory (ReadJson "$oldBundle\manifest.json") 'RE4-CRM-P3R4'
   $meta.State='preflight-verified'
 }
 'RollbackR4' {
   Assert ($meta.State -ceq 'preflight-verified') 'Run verified preflight before rollback'
   $result=Invoke-Manager $oldBundle Rollback 'r4-rollback-result.json'
   Assert ((ReadJson $oldReceipt).State -ceq 'baseline-restored') 'R4 did not restore baseline'
   $inventory=Invoke-Manager $newBundle Status 'baseline-status.json'
   $active=Assert-Baseline $inventory (ReadJson "$session\r4-receipt-before.json")
   $meta.State='baseline-restored-and-independently-readback-verified'
 }
 'InstallR5' {
   Assert ($meta.State -ceq 'baseline-restored-and-independently-readback-verified') 'Baseline must be restored and verified before R5'
   $result=Invoke-Manager $newBundle Install 'r5-install-result.json'
   $meta.NextReceipt=$result.Receipt
   $receipt=ReadJson $result.Receipt
   Assert ($receipt.State -ceq 'installed-and-readback-verified') 'R5 not installed and verified'
   $null=Assert-Baseline (@($receipt.Baseline | ForEach-Object {[pscustomobject]@{Active=$true;Module=$_.Module;Folder=$_.Folder;ActualName=$_.ActualName;SHA256=$_.SHA256;Bytes=$_.Bytes}})) (ReadJson "$session\r4-receipt-before.json")
   $meta.State='r5-installer-readback-verified'
 }
 'VerifyR5' {
   Assert ($meta.State -ceq 'r5-installer-readback-verified') 'R5 installation not finished'
   $inventory=Invoke-Manager $newBundle Status 'r5-post-install-status.json'
   $active=Assert-Installed $inventory (ReadJson "$newBundle\manifest.json") 'RE4-CRM-P3R5'
   $receipt=ReadJson $meta.NextReceipt
   $receiptDir=Split-Path $meta.NextReceipt
   Copy-Item -LiteralPath "$newBundle\manifest.json" -Destination "$receiptDir\frozen-manifest.json"
   Copy-Item -LiteralPath "$newBundle\manage-crm-p3.ps1" -Destination "$receiptDir\frozen-manage-crm-p3.ps1"
   Copy-Item -LiteralPath "$session\r5-post-install-status.json" -Destination "$receiptDir\post-install-status.json"
   Copy-Item -LiteralPath $meta.NextReceipt -Destination "$session\r5-receipt-verified.json"
   $meta.State='r5-installed-and-independently-readback-verified'
 }
}
WriteJson "$session\session.json" $meta
[pscustomobject]@{Stage=$Stage;State=$meta.State;Session=$session;NextReceipt=$meta.NextReceipt;Active=$active} | ConvertTo-Json -Depth 8
