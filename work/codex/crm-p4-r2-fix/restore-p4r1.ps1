[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$old=Join-Path (Split-Path -Parent $PSScriptRoot) 'crm-p4-r2-test'
$lock=[Threading.Mutex]::new($false,'Local\RE4-R6-Upgrade')
$held=$false
try {
    try {$held=$lock.WaitOne(0)} catch [Threading.AbandonedMutexException] {$held=$true}
    if(-not $held){throw 'Another RE4 operator is running'}
    # Either step can be retried after a USB interruption. The managers only
    # restore filenames and hashes recorded in their own transaction receipts.
    foreach($entry in @(
        [pscustomobject]@{Root=$PSScriptRoot;Script='deploy-fix.ps1'},
        [pscustomobject]@{Root=$old;Script='deploy-test.ps1'}
    )){
        $recordRoot=Join-Path $entry.Root 'deployments'
        $index=Join-Path $recordRoot 'latest-receipt.txt'
        if(-not (Test-Path -LiteralPath $index)){throw ('No transaction index in '+$entry.Root)}
        $path=[IO.Path]::GetFullPath((Get-Content -LiteralPath $index -Raw -Encoding UTF8).Trim())
        if(-not $path.StartsWith([IO.Path]::GetFullPath($recordRoot).TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Receipt outside transaction directory'}
        $current=Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
        if($current.State -cne 'baseline-restored'){& (Join-Path $entry.Root $entry.Script) -Action Rollback}
    }
} finally {if($held){$lock.ReleaseMutex()};$lock.Dispose()}
