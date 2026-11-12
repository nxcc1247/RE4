[CmdletBinding()]
param([string]$Bundle='D:\RE4\mods\crm-p3-r4',[switch]$AllowTestFixture)
$ErrorActionPreference='Stop'
$installer=Join-Path $Bundle 'manage-crm-p3.ps1'
$manifest=Join-Path $Bundle 'manifest.json'
$m=Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
if($m.test_fixture_only -and -not $AllowTestFixture){throw 'Test fixture rejected; use actual frozen production manifest'}
$results=@()
Push-Location 'C:\'
try {
 foreach($explicit in @($false,$true)) {
  $cliArgs=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$installer,'-ValidateOnly')
  if($explicit){$cliArgs+=@('-ManifestPath',$manifest)}
  $text=& "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" @cliArgs
  if($LASTEXITCODE -ne 0){throw 'Native Windows PowerShell -File ValidateOnly failed'}
  $r=($text|Out-String)|ConvertFrom-Json
  if(-not $r.Validated -or $r.TransportOpened -or $r.Manifest -ine $manifest -or @($r.Modules).Count -ne 4){throw 'Preflight result mismatch'}
  foreach($name in @('main','sdk','subsdk0','rtld')){if(@($r.Modules|Where-Object {$_.Name -ceq $name}).Count -ne 1){throw 'Missing or duplicate preflight module'}}
  if($r.InventoryModuleIds.rtld -cne 'E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000'){throw 'Wrong RTLD identity in inventory'}
  $results += [pscustomobject]@{ExplicitManifest=$explicit;Passed=$true;Result=$r}
 }
}finally{Pop-Location}
$report=[ordered]@{Passed=$true;ProductionBytesTested=(-not [bool]$m.test_fixture_only);TestFixtureOnly=[bool]$m.test_fixture_only;PowerShellVersion=$PSVersionTable.PSVersion.ToString();NativeCommand='WindowsPowerShell/v1.0/powershell.exe -NoProfile -ExecutionPolicy Bypass -File';WorkingDirectory='C:\';InstallerSHA256=(Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant();ManifestSHA256=(Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash.ToLowerInvariant();ScriptSHA256=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant();Cases=$results}
$report|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-r4-preflight-results.json') -Encoding UTF8
[pscustomobject]@{Passed=$true;Cases=2;TransportOpened=$false;ProductionBytesTested=$report.ProductionBytesTested}|ConvertTo-Json
