[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$ReleaseRoot,[string]$ProjectRoot='D:\RE4',[string]$Report='')
$ErrorActionPreference='Stop'
function Assert($ok,[string]$why){if(-not $ok){throw $why}}
function Hash($path){(Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()}
function ReadJson($path){Get-Content -LiteralPath $path -Raw -Encoding UTF8|ConvertFrom-Json}
function WriteJson($path,$obj){[IO.File]::WriteAllText($path,(ConvertTo-Json -InputObject $obj -Depth 12),[Text.UTF8Encoding]::new($false))}
$donor=Join-Path $ProjectRoot 'mods\crm-p3-r6\implementation\operator-review\installer-r6-tests.ps1'
Assert ((Hash $donor) -ceq 'cc771fd669d39e6cb0a8e7fe03e93ff91f75ef99b1a89dce8f0c33a386f384bb') 'Wrong known isolated MTP model'
$src=Get-Content -LiteralPath $donor -Raw -Encoding UTF8
$cs=[regex]::Match($src,"(?s)Add-Type -TypeDefinition @'\r?\n(.*?)\r?\n'@").Groups[1].Value
Assert ($cs.Contains('public class P3FakeShell')) 'Isolated MTP simulator missing'
$cs=$cs.Replace('public string PathValue;', 'public long Size {get{return IsFolder?0:new FileInfo(PathValue).Length;}} public object ExtendedProperty(string name){return name=="System.Size"?(object)Size:null;} public string PathValue;')
Add-Type -TypeDefinition $cs
# This shadows the only real transport constructor before running either manager.
function New-Object {param([string]$ComObject) Assert ($ComObject -ceq 'Shell.Application') 'Unexpected COM call'; [MtpP3Fixture]::ComCalls++;return [P3FakeShell]::new()}
function Start-Sleep {param([int]$Milliseconds)}
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot ('m'+[guid]::NewGuid().ToString('N').Substring(0,7))))
Assert ($root.StartsWith([IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) 'Wrong fixture root'
$null=New-Item -ItemType Directory -Path $root
$bundle='mods\crm-p4-r2-fix2'
$work='work\codex\crm-p4-r2-fix2'
$sd='outputs\RE4-CRM-P4R2-Fix2-SD.zip'
$prod=(Get-Item -LiteralPath $ReleaseRoot).FullName
$oldDir=Join-Path $ProjectRoot 'mods\crm-p4-r2-fix'
$old=ReadJson (Join-Path $oldDir 'manifest.json')
$new=ReadJson (Join-Path $prod ($bundle+'\manifest.json'))
$sourceReceipt=Join-Path $ProjectRoot 'work\codex\crm-p4-r2-fix\deployments\20261107-015348-73162666\receipt.json'
$sourcePost=Join-Path (Split-Path -Parent $sourceReceipt) 'post-install-status.json'
$priorReceipt=Join-Path $ProjectRoot 'work\codex\crm-p4-r2-test\deployments\20261107-011925-b81678b4\receipt.json'
$results=[Collections.Generic.List[object]]::new()
function Physical($manifest){
    $active=@(Get-ChildItem -LiteralPath $script:patches -File -Recurse|Where-Object {$_.Name -cmatch '^[0-9A-Fa-f]{2,64}\.ips$'})
    Assert ($active.Count -eq 4) 'More or fewer than four active modules'
    foreach($m in $manifest.modules){
        $f=Join-Path (Join-Path $script:patches $manifest.id) $m.patch_file
        Assert ((Hash $f) -ceq $m.patch_sha256 -and (Get-Item -LiteralPath $f).Length -eq $m.patch_size) ('Wrong active bytes: '+$m.name)
    }
}
function Fixture($run,$hide){
    $script:case=Join-Path $root $run
    $script:patches=Join-Path $case 'dev\Switch\SD Card\atmosphere\exefs_patches'
    $null=New-Item -ItemType Directory -Path (Join-Path $patches $old.id) -Force
    foreach($m in $old.modules){Copy-Item -LiteralPath (Join-Path $oldDir $m.patch_file) -Destination (Join-Path $patches $old.id)}
    $bd=Join-Path $case $bundle;$wd=Join-Path $case $work
    foreach($folder in @($bd,$wd,(Join-Path $case 'outputs'))){$null=New-Item -ItemType Directory -Path $folder -Force}
    foreach($m in $new.modules){Copy-Item -LiteralPath (Join-Path $prod ($bundle+'\'+$m.patch_file)) -Destination $bd}
    Copy-Item -LiteralPath (Join-Path $prod ($bundle+'\manifest.json')) -Destination $bd
    foreach($f in @('deploy-fix2.ps1','manage-fix2.ps1','acceptance.json','release.json')){Copy-Item -LiteralPath (Join-Path $prod ($work+'\'+$f)) -Destination $wd}
    Copy-Item -LiteralPath (Join-Path $prod $sd) -Destination (Join-Path $case $sd)
    $script:entry=Join-Path $wd 'deploy-fix2.ps1'
    [MtpP3Fixture]::Root=Join-Path $case 'dev'
    [MtpP3Fixture]::Hide=$hide;[MtpP3Fixture]::Renames=0;[MtpP3Fixture]::Uploads=0;[MtpP3Fixture]::ComCalls=0
    [MtpP3Fixture]::CorruptUpload=0;[MtpP3Fixture]::FailUpload=0;[MtpP3Fixture]::FailRename=0;[MtpP3Fixture]::FailAfterRename=0
    [MtpP3Fixture]::Events.Clear()
    Physical $old
}
function RunAction([string]$action){(& $entry -Action $action -ProjectRoot $ProjectRoot|Out-String)|ConvertFrom-Json}
function Reject([scriptblock]$action,[string]$name){$errorMessage=$null;try{& $action|Out-Null}catch{$errorMessage=$_.Exception.Message};Assert ([bool]$errorMessage) ('Expected rejection: '+$name);return $errorMessage}
function EarlierSeed($receipt,$baseDirectory,$recordDirectory){
    $data=ReadJson $receipt;$null=New-Item -ItemType Directory -Path $recordDirectory -Force
    Copy-Item -LiteralPath $receipt -Destination (Join-Path $recordDirectory 'receipt.json')
    [IO.File]::WriteAllText((Join-Path $recordDirectory 'latest-receipt.txt'),(Join-Path $recordDirectory 'receipt.json'))
    foreach($e in $data.Baseline){
        $folder=Join-Path $patches $e.Folder;$null=New-Item -ItemType Directory -Path $folder -Force
        $source=Join-Path $baseDirectory $e.ActualName
        Assert ((Hash $source) -ceq $e.SHA256) 'Historical baseline bytes differ'
        Copy-Item -LiteralPath $source -Destination (Join-Path $folder $e.DisabledName)
    }
}
try{
    foreach($name in @('visible-chain','hidden','corrupt-upload','after-rename','partial-activation','foreign','tamper-acceptance','tamper-sd','tamper-payload')){
        Fixture $name ($name -cne 'visible-chain')
        if($name -ceq 'visible-chain'){
            $td=Join-Path $ProjectRoot 'mods\crm-p4-r2-test';$pd=Join-Path $ProjectRoot 'mods\crm-p4-r1'
            EarlierSeed $sourceReceipt $td (Join-Path $case 'prior-fix')
            EarlierSeed $priorReceipt $pd (Join-Path $case 'prior-test')
        }
        $prepared=RunAction 'Prepare'
        Assert ($prepared.Ready -eq $true -and -not $prepared.TransportOpened -and [MtpP3Fixture]::ComCalls -eq 0) 'Prepare accessed a device'
        if($name -like 'tamper-*'){
            $file=switch($name){'tamper-acceptance'{Join-Path $case ($work+'\acceptance.json')};'tamper-sd'{Join-Path $case $sd};'tamper-payload'{Join-Path (Join-Path $case $bundle) $new.modules[0].patch_file}}
            [IO.File]::AppendAllText($file,'changed')
            $null=Reject {RunAction 'Install'} $name
            Assert ([MtpP3Fixture]::ComCalls -eq 0 -and [MtpP3Fixture]::Uploads -eq 0) 'A changed candidate reached transport'
            Physical $old
        }elseif($name -ceq 'foreign'){
            $f=Join-Path $patches 'unexpected';$null=New-Item -ItemType Directory -Path $f
            $m=$old.modules[0];Copy-Item -LiteralPath (Join-Path $oldDir $m.patch_file) -Destination (Join-Path $f $m.patch_file)
            $null=Reject {RunAction 'Install'} $name
            Assert ([MtpP3Fixture]::Renames -eq 0 -and [MtpP3Fixture]::Uploads -eq 0) 'Unknown active module was modified'
        }elseif($name -in @('corrupt-upload','after-rename','partial-activation')){
            if($name -ceq 'corrupt-upload'){[MtpP3Fixture]::CorruptUpload=2}
            elseif($name -ceq 'after-rename'){[MtpP3Fixture]::FailAfterRename=3}
            else{[MtpP3Fixture]::FailAfterRename=6}
            $null=Reject {RunAction 'Install'} $name
            Physical $old
            $rd=Join-Path $case ($work+'\deployments')
            $receipt=ReadJson ((Get-Content -LiteralPath (Join-Path $rd 'latest-receipt.txt') -Raw).Trim())
            Assert ($receipt.State -ceq 'baseline-restored') 'Failure did not restore installed Fix'
        }else{
            $start=[MtpP3Fixture]::ComCalls
            $result=RunAction 'Install';Physical $new
            Assert ($result.State -ceq 'installed-and-readback-verified' -and ([MtpP3Fixture]::ComCalls-$start) -eq 1) 'Install reopened transport or failed'
            $writes=[MtpP3Fixture]::Renames+[MtpP3Fixture]::Uploads
            $repeat=RunAction 'Install';Physical $new
            Assert ($repeat.Transaction -ceq $result.Transaction -and ([MtpP3Fixture]::Renames+[MtpP3Fixture]::Uploads) -eq $writes) 'Repeat install changed device'
            $start=[MtpP3Fixture]::ComCalls;$restored=RunAction 'Rollback';Physical $old
            Assert ($restored.State -ceq 'baseline-restored' -and ([MtpP3Fixture]::ComCalls-$start) -eq 1) 'Rollback reopened transport or failed'
            $writes=[MtpP3Fixture]::Renames+[MtpP3Fixture]::Uploads;$null=RunAction 'Rollback';Physical $old
            Assert (([MtpP3Fixture]::Renames+[MtpP3Fixture]::Uploads) -eq $writes) 'Repeat rollback changed device'
            if($name -ceq 'visible-chain'){
                $fixManager=Join-Path $ProjectRoot 'work\codex\crm-p4-r2-fix\manage-fix.ps1'
                $testManager=Join-Path $ProjectRoot 'work\codex\crm-p4-r2-test\manage-test.ps1'
                & $fixManager -Action Rollback -ManifestPath (Join-Path $oldDir 'manifest.json') -RecordRoot (Join-Path $case 'prior-fix')|Out-Null
                Physical (ReadJson (Join-Path $td 'manifest.json'))
                & $testManager -Action Rollback -ManifestPath (Join-Path $td 'manifest.json') -RecordRoot (Join-Path $case 'prior-test')|Out-Null
                Physical (ReadJson (Join-Path $pd 'manifest.json'))
            }
        }
        $results.Add([pscustomobject]@{case=$name;passed=$true;uploads=[MtpP3Fixture]::Uploads;renames=[MtpP3Fixture]::Renames})
    }
    Assert ((Hash $sourceReceipt) -ceq '82712d007af1ff8b5ae1f3b731baf0ac98c4ef780d14a3be1c7419ef96bec50a' -and (Hash $sourcePost) -ceq 'c67d5461ab15fcc1c13484f0c61aa667d19b04e408c4d7438935e5e9b9940c87') 'Historical host receipt changed'
    if(-not $Report){$Report=Join-Path $PSScriptRoot 'operator-model.json'}
    $doc=[ordered]@{passed=$true;real_device_accessed=$false;manifest_sha256=Hash (Join-Path $ReleaseRoot ($bundle+'\manifest.json'));operator_sha256=Hash (Join-Path $ReleaseRoot ($work+'\deploy-fix2.ps1'));manager_sha256=Hash (Join-Path $ReleaseRoot ($work+'\manage-fix2.ps1'));source_receipt_sha256=Hash $sourceReceipt;cases=@($results.ToArray())}
    WriteJson $Report $doc
    Write-Output ('OK: '+$results.Count+' isolated SD transaction scenarios, Fix2 -> Fix -> Test -> P4R1. '+$Report)
}finally{
    $confirmed=[IO.Path]::GetFullPath($root);$base=[IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')+'\'
    if($confirmed.StartsWith($base,[StringComparison]::OrdinalIgnoreCase) -and [IO.Path]::GetFileName($confirmed) -cmatch '^m[0-9a-f]{7}$' -and (Test-Path -LiteralPath $confirmed)){Remove-Item -LiteralPath $confirmed -Recurse -Force}
}

