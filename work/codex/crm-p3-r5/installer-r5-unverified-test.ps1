[CmdletBinding()]
param([string]$ManifestPath='D:\RE4\mods\crm-p3-r5\manifest.json')
$ErrorActionPreference='Stop'
$installer=Join-Path $PSScriptRoot 'installer-r5-manage-candidate.ps1'
$calls=0
function New-Object { param([string]$ComObject) $script:calls++;throw 'Transport was reached unexpectedly' }
$hash=(Get-FileHash -LiteralPath $ManifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
$m=Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if($m.offline_verified -eq $true){throw 'This check needs the unchanged unverified source manifest'}
$errors=@()
foreach($validate in @($true,$false)){
 $err=$null
 try{& $installer -Action Install -ValidateOnly:$validate -ManifestPath $ManifestPath | Out-Null}catch{$err=$_.Exception.Message}
 if($err -cne 'Manifest is not offline-verified for RE4 CRM P3' -or $calls -ne 0){throw 'Unverified source manifest did not reject before transport'}
 $errors += [pscustomobject]@{ValidateOnly=$validate;RejectedBeforeTransport=$true;Message=$err}
}
if((Get-FileHash -LiteralPath $ManifestPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $hash){throw 'Source manifest changed'}
$report=[ordered]@{Passed=$true;ManifestSHA256=$hash;InstallerSHA256=(Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant();PowerShellVersion=$PSVersionTable.PSVersion.ToString();TransportCalls=$calls;RealDeviceAccess=$false;Cases=$errors}
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-r5-unverified-results.json') -Encoding UTF8
$report | ConvertTo-Json -Depth 8
