[CmdletBinding()]
param(
    [ValidateSet('Status','Install','Rollback')][string]$Action='Status',
    [switch]$ValidateOnly,
    [string]$ManifestPath='D:\RE4\mods\crm-p3-r5\manifest.json',
    [string]$RecordRoot='D:\RE4\work\codex\crm-p3-r5\deployments'
)
$ErrorActionPreference='Stop'
$manager='D:\RE4\mods\crm-p3-r5\manage-crm-p3.ps1'
if ((Get-FileHash -LiteralPath $manager -Algorithm SHA256).Hash -ine 'a40dda056a050747ff854f4309b1b497296996693d21e7c0715fa6906adcc0f9') {throw 'Unexpected frozen R5 installer'}
$body=[IO.File]::ReadAllText($manager)
$anchor='            $candidate=$false'
if ($body.IndexOf($anchor) -lt 0 -or $body.IndexOf($anchor) -ne $body.LastIndexOf($anchor)) {throw 'Inventory anchor differs'}
$filter=@'
            # MTP displays the actual name or hides its final extension. A live
            # patch must match the frozen parser in at least one of these forms.
            # Staged files, renamed backups and live payloads are still read back
            # directly by the unchanged Copy / Rename / Restore operations.
            $shown=[string]$item.Name
            if (-not ((Get-ModuleName $shown) -or (Get-ModuleName ($shown+'.ips')))) {continue}
'@
$activeManager=[scriptblock]::Create($body.Replace($anchor,$filter+[Environment]::NewLine+$anchor))
& $activeManager -Action $Action -ValidateOnly:$ValidateOnly -ManifestPath $ManifestPath -RecordRoot $RecordRoot
