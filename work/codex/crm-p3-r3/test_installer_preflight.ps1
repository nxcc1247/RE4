$ErrorActionPreference='Stop'
$bundle='D:\RE4\mods\crm-p3-r2'
$installer=Join-Path $bundle 'manage-crm-p3.ps1'
$manifest=Join-Path $bundle 'manifest.json'
$results=@()
Push-Location 'C:\'
try {
    foreach($explicit in @($false,$true)) {
        $p=@{ValidateOnly=$true}
        if($explicit){$p.ManifestPath=$manifest}
        $r=(& $installer @p | Out-String) | ConvertFrom-Json
        if(-not $r.Validated -or $r.TransportOpened -or $r.Manifest -ine $manifest -or $r.Modules.Count -ne 3){throw 'Preflight result mismatch'}
        $results += [pscustomobject]@{ExplicitManifest=$explicit;Passed=$true;Result=$r}
    }
} finally {Pop-Location}
$report=[ordered]@{Passed=$true;PowerShellVersion=$PSVersionTable.PSVersion.ToString();WorkingDirectory='C:\';InstallerSHA256=(Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant();ManifestSHA256=(Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash.ToLowerInvariant();Cases=$results}
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-r2-preflight-results.json') -Encoding UTF8
[pscustomobject]@{Passed=$true;Cases=2;TransportOpened=$false;PowerShellVersion=$report.PowerShellVersion} | ConvertTo-Json
