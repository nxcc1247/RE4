[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$root='D:\RE4\work\codex\crm-p3-r4'
$bundle='D:\RE4\mods\crm-p3-r4'
$oldReceipt='D:\RE4\work\codex\crm-p3-r3\deployments\20261106-014457-d09cf9ce\receipt.json'
function Assert($Value,[string]$Message){if(-not $Value){throw $Message}}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json}
function WriteJson([string]$Path,$Value){$Value | ConvertTo-Json -Depth 25 | Set-Content -LiteralPath $Path -Encoding UTF8}
$session=(Get-Content -LiteralPath "$root\current-upgrade.txt" -Raw).Trim()
Assert ($session.StartsWith("$root\upgrades\",[StringComparison]::OrdinalIgnoreCase)) 'Unexpected session path'
$meta=ReadJson "$session\session.json"
Assert ($meta.State -ceq 'rollback-r3-in-progress') 'Unexpected continuation stage'
$before=ReadJson "$session\r3-receipt-before.json"
$previous=ReadJson $oldReceipt
Assert ($previous.Id -ceq $before.Id -and $previous.Id -ceq '346ca588b8554bafa1d45dfdd17ac059') 'R3 transaction changed'
Assert ($previous.State -ceq 'baseline-restored') 'R3 rollback has not finished'
Assert ((Get-FileHash -LiteralPath "$bundle\manifest.json" -Algorithm SHA256).Hash.ToLowerInvariant() -ceq '3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622') 'R4 manifest changed'
Assert ((Get-FileHash -LiteralPath "$bundle\manage-crm-p3.ps1" -Algorithm SHA256).Hash.ToLowerInvariant() -ceq 'a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d') 'R4 installer changed'
$output=& "$bundle\manage-crm-p3.ps1" -Action Status -ManifestPath "$bundle\manifest.json" -RecordRoot "$root\deployments" | Out-String
$inventory=$output | ConvertFrom-Json
WriteJson "$session\baseline-status.json" $inventory
$active=@($inventory | Where-Object {$_.Active})
Assert ($active.Count -eq 5 -and @($before.Baseline).Count -eq 5) 'Expected exact five-file baseline'
foreach($e in $before.Baseline){
 $match=@($active | Where-Object {$_.Module -ceq $e.Module -and $_.Folder -ceq $e.Folder -and $_.ActualName -ceq $e.ActualName -and $_.SHA256 -ceq $e.SHA256 -and $_.Bytes -eq $e.Bytes})
 Assert ($match.Count -eq 1) ('Restored baseline differs: '+$e.Folder+'/'+$e.ActualName)
}
$meta.State='baseline-restored-and-independently-readback-verified'
WriteJson "$session\session.json" $meta
[pscustomobject]@{State=$meta.State;Session=$session;ActiveCount=$active.Count} | ConvertTo-Json
