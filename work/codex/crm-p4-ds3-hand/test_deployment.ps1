$ErrorActionPreference='Stop'
function Assert($ok,$message){if(-not $ok){throw $message}}
function Hash($path){(Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()}
$donor='D:\RE4\mods\crm-p3-r6\implementation\operator-review\installer-r6-tests.ps1'
Assert ((Hash $donor) -ceq 'cc771fd669d39e6cb0a8e7fe03e93ff91f75ef99b1a89dce8f0c33a386f384bb') 'Changed simulator'
$src=Get-Content -LiteralPath $donor -Raw
$cs=[regex]::Match($src,"(?s)Add-Type -TypeDefinition @'\r?\n(.*?)\r?\n'@").Groups[1].Value
$cs=$cs.Replace('public string PathValue;', 'public long Size {get{return IsFolder?0:new FileInfo(PathValue).Length;}} public object ExtendedProperty(string name){return name=="System.Size"?(object)Size:null;} public string PathValue;')
Add-Type -TypeDefinition $cs
function New-Object {param([string]$ComObject) Assert ($ComObject -ceq 'Shell.Application') 'Unexpected COM';[MtpP3Fixture]::ComCalls++;return [P3FakeShell]::new()}
function Start-Sleep {param([int]$Milliseconds)}
$fixtureParent='D:\CodexWork\RE4DS'
$root=Join-Path $fixtureParent ('fixture-'+[guid]::NewGuid().ToString('N'))
$old=Get-Content 'D:\RE4\mods\crm-p4-ds2\manifest.json' -Raw|ConvertFrom-Json
$new=Get-Content 'D:\CodexWork\RE4DS\candidate-ds3-hand-01\manifest.json' -Raw|ConvertFrom-Json
$results=@()
function Physical($manifest){
    $active=@(Get-ChildItem -LiteralPath $script:patches -Recurse -File | Where-Object {$_.Name -cmatch '^[0-9A-Fa-f]{2,64}\.ips$'})
    Assert ($active.Count -eq 4) 'Active module count'
    foreach($m in $manifest.modules){Assert ((Hash (Join-Path (Join-Path $script:patches $manifest.id) $m.patch_file)) -ceq $m.patch_sha256) 'Active payload mismatch'}
}
try {
    foreach($name in @('visible','hidden','corrupt-upload','failed-upload','failed-rename','after-rename')){
        $case=Join-Path $root $name
        $script:patches=Join-Path $case 'dev\Switch\SD Card\atmosphere\exefs_patches'
        New-Item -ItemType Directory -Force (Join-Path $patches $old.id)|Out-Null
        foreach($m in $old.modules){Copy-Item -LiteralPath (Join-Path 'D:\RE4\mods\crm-p4-ds2' $m.patch_file) -Destination (Join-Path $patches $old.id)}
        [MtpP3Fixture]::Root=Join-Path $case 'dev'
        [MtpP3Fixture]::Hide=$name -ne 'visible'
        [MtpP3Fixture]::Renames=0;[MtpP3Fixture]::Uploads=0;[MtpP3Fixture]::ComCalls=0
        [MtpP3Fixture]::CorruptUpload=0;[MtpP3Fixture]::FailUpload=0;[MtpP3Fixture]::FailRename=0;[MtpP3Fixture]::FailAfterRename=0
        switch($name){'corrupt-upload'{[MtpP3Fixture]::CorruptUpload=2};'failed-upload'{[MtpP3Fixture]::FailUpload=2};'failed-rename'{[MtpP3Fixture]::FailRename=3};'after-rename'{[MtpP3Fixture]::FailAfterRename=3}}
        $common=@{ManifestPath='D:\CodexWork\RE4DS\candidate-ds3-hand-01\manifest.json';RecordRoot=(Join-Path $case 'records');ExpectedBaselineReceipt='D:\RE4\work\codex\crm-p4-ds2\deployments\20261107-150221-2ec10d86\receipt.json'}
        $failed=$false
        try {& (Join-Path $PSScriptRoot 'deploy-ds3-hand.ps1') -RecordRoot $common.RecordRoot -Action Install | Out-Null}catch{$failed=$true;$failure=$_}
        if($name -in @('visible','hidden')){
            if($failed){throw $failure};Physical $new
            $writes=[MtpP3Fixture]::Uploads+[MtpP3Fixture]::Renames
            & (Join-Path $PSScriptRoot 'deploy-ds3-hand.ps1') -RecordRoot $common.RecordRoot -Action Install | Out-Null
            Assert (([MtpP3Fixture]::Uploads+[MtpP3Fixture]::Renames) -eq $writes) 'Repeat install wrote files'
            & (Join-Path $PSScriptRoot 'deploy-ds3-hand.ps1') -RecordRoot $common.RecordRoot -Action Rollback | Out-Null;Physical $old
            $writes=[MtpP3Fixture]::Uploads+[MtpP3Fixture]::Renames
            & (Join-Path $PSScriptRoot 'deploy-ds3-hand.ps1') -RecordRoot $common.RecordRoot -Action Rollback | Out-Null
            Assert (([MtpP3Fixture]::Uploads+[MtpP3Fixture]::Renames) -eq $writes) 'Repeat rollback wrote files'
        }else{Assert $failed 'Injected failure not observed';Physical $old}
        $results+=@{case=$name;passed=$true}
    }
    @{passed=$true;real_device_accessed=$false;manager_sha256=Hash (Join-Path $PSScriptRoot 'manage-ds3-hand.ps1');operator_sha256=Hash (Join-Path $PSScriptRoot 'deploy-ds3-hand.ps1');cases=$results}|ConvertTo-Json -Depth 6|Set-Content -Encoding utf8 (Join-Path $PSScriptRoot 'evidence\installer.json')
    'Passed six isolated installation/rollback scenarios'
}finally{
    $resolved=[IO.Path]::GetFullPath($root)
    Assert ($resolved.StartsWith([IO.Path]::GetFullPath($fixtureParent).TrimEnd('\')+'\') -and [IO.Path]::GetFileName($resolved) -match '^fixture-[0-9a-f]{32}$') 'Unsafe cleanup'
    if(Test-Path -LiteralPath $resolved){Remove-Item -LiteralPath $resolved -Recurse -Force}
}
