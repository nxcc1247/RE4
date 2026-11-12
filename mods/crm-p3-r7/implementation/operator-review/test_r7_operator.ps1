[CmdletBinding()]
param([switch]$UseTestFixture,[string]$Bundle='',[string]$Operator='')
$ErrorActionPreference='Stop'
function Assert($Condition,[string]$Message) {if (-not $Condition) {throw $Message}}
function Read-Local($p){Get-Content -LiteralPath $p -Raw -Encoding UTF8|ConvertFrom-Json}
function File-Hash($p){(Get-FileHash -LiteralPath $p).Hash.ToLowerInvariant()}
function Save-Local($p,$data) {[IO.File]::WriteAllText($p,(ConvertTo-Json -InputObject $data -Depth 40),[Text.UTF8Encoding]::new($false))}
Assert ([bool]$UseTestFixture -ne [bool]$Bundle) 'Choose exactly one of a synthetic fixture or an exact frozen bundle'
if (-not $Operator){$Operator=Join-Path $PSScriptRoot 'deploy_r7_session.ps1'}
$oldBundle='D:\RE4\mods\crm-p3-r6';$sourceReceipt='D:\RE4\work\codex\crm-p3-r6\deployments\20261106-152056-f7ba10a0\receipt.json'
$snapshot='D:\RE4\work\codex\crm-p3-r7\upgrades\from-r6\r6-original-receipt.json'
if (Test-Path -LiteralPath $snapshot) {$sourceReceipt=$snapshot}
$priorFive='D:\RE4\work\codex\crm-p3-r6\upgrades\from-r5\r5-original-receipt.json'
$donor=Join-Path $oldBundle 'implementation\operator-review\installer-r6-tests.ps1'
Assert ((File-Hash $donor) -ceq 'cc771fd669d39e6cb0a8e7fe03e93ff91f75ef99b1a89dce8f0c33a386f384bb') 'Unexpected fake transport donor'
Assert ((File-Hash $sourceReceipt) -ceq 'dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287') 'Unexpected original R6 receipt'
$root=Join-Path $PSScriptRoot ('t'+[guid]::NewGuid().ToString('N').Substring(0,5));$null=New-Item -ItemType Directory -Path $root
$src=Get-Content -LiteralPath $donor -Raw;$cs=[regex]::Match($src,"(?s)Add-Type -TypeDefinition @'\r?\n(.*?)\r?\n'@").Groups[1].Value
Assert ($cs.Contains('public class P3FakeFolder')) 'Fake transport unavailable'
$extra=@'
 public static string Workspace; public static bool Disconnected; public static int CutAt, Audits;
 public static void Guard(string path){
    string root=Path.GetFullPath(Workspace).TrimEnd('\\'),p=Path.GetFullPath(path);
    if(!p.Equals(root,StringComparison.OrdinalIgnoreCase)&&!p.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))throw new IOException("Fake transport escaped fixture: "+p);
 }
 public static void Audit(){
   Audits++;var active=Directory.GetFiles(Root,"*.ips",SearchOption.AllDirectories).Where(p=>p.EndsWith(".ips",StringComparison.Ordinal)&&Path.GetFileNameWithoutExtension(p).All(Uri.IsHexDigit));
   if(active.Select(p=>Path.GetFileName(Path.GetDirectoryName(p))).Where(n=>n=="RE4-CRM-P3R6"||n=="RE4-CRM-P3R7").Distinct().Count()>1)throw new IOException("R6 and R7 overlap");
   if(CutAt>0 && CutAt==Renames){Disconnected=true;throw new IOException("Injected cable loss after rename");}
 }
'@
$cs=$cs.Replace('public static class MtpP3Fixture {','public static class MtpP3Fixture {'+[Environment]::NewLine+$extra)
$cs=$cs.Replace('public P3FakeItem(string p){PathValue=p;}','public P3FakeItem(string p){MtpP3Fixture.Guard(p);PathValue=p;}').Replace('public P3FakeFolder(string p){Root=p;}','public P3FakeFolder(string p){MtpP3Fixture.Guard(p);Root=p;}')
$cs=$cs.Replace('File.Move(PathValue,dest);PathValue=dest;','MtpP3Fixture.Guard(dest);File.Move(PathValue,dest);PathValue=dest;MtpP3Fixture.Audit();')
$cs=$cs.Replace('File.Copy(source.PathValue,dest,false);','MtpP3Fixture.Guard(dest);File.Copy(source.PathValue,dest,false);if(upload)MtpP3Fixture.Audit();')
$cs=$cs.Replace('public P3FakeItem[] Items(){return','public P3FakeItem[] Items(){if(MtpP3Fixture.Disconnected)throw new IOException("Fake MTP disconnected");return')
$tmp=Join-Path $root 'tmp';$null=New-Item -ItemType Directory -Path $tmp;$savedT=$env:TEMP;$savedTmp=$env:TMP
try {$env:TEMP=$tmp;$env:TMP=$tmp;Add-Type -TypeDefinition $cs} finally {$env:TEMP=$savedT;$env:TMP=$savedTmp}
[MtpP3Fixture]::Workspace=$root
function New-Object {param([string]$ComObject) Assert ($ComObject -ceq 'Shell.Application') 'Unexpected COM request';[MtpP3Fixture]::ComCalls++;if($global:LostOpen -eq [MtpP3Fixture]::ComCalls){throw 'Injected final-status cable loss'};return [P3FakeShell]::new()}
function Start-Sleep {param([int]$Milliseconds)}
$source=Read-Local $sourceReceipt;$old=Read-Local (Join-Path $oldBundle 'manifest.json');$driver=Join-Path $root 'op.ps1'
if ($UseTestFixture) {
    $Bundle=Join-Path $root 'b';$null=New-Item -ItemType Directory -Path $Bundle
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'manage-crm-p3.ps1') -Destination (Join-Path $Bundle 'manage-crm-p3.ps1')
    $mods=@();foreach ($m in $old.modules) {
        $file=Join-Path $Bundle $m.patch_file;$bytes=[IO.File]::ReadAllBytes((Join-Path $oldBundle $m.patch_file))
        if ($m.name -ceq 'main') {$bytes[$bytes.Length-5]=$bytes[$bytes.Length-5] -bxor 4}
        [IO.File]::WriteAllBytes($file,$bytes);$mods+=[ordered]@{name=$m.name;module_id=$m.module_id;patch_file=$m.patch_file;patch_size=$bytes.Length;patch_sha256=File-Hash $file}
    }
    Save-Local (Join-Path $Bundle 'manifest.json') ([ordered]@{schema_version=1;id='RE4-CRM-P3R7';title_id='010099A00BC1E000';offline_verified=$true;test_fixture_only=$true;installer_sha256=File-Hash (Join-Path $Bundle 'manage-crm-p3.ps1');modules=$mods})
    $files=[ordered]@{};foreach ($f in Get-ChildItem -LiteralPath $Bundle -File) {$files[$f.Name]=File-Hash $f.FullName}
    Save-Local (Join-Path $Bundle 'FROZEN.json') ([ordered]@{manifest_sha256=File-Hash (Join-Path $Bundle 'manifest.json');files=$files})
    $t=[IO.File]::ReadAllText($Operator);$guard='-not $Manifest.test_fixture_only';Assert ($t.Contains($guard) -and $t.IndexOf($guard) -eq $t.LastIndexOf($guard)) 'Synthetic guard anchor changed'
    [IO.File]::WriteAllText($driver,$t.Replace($guard,"([bool]`$Manifest.test_fixture_only -eq (`$Manifest.id -ceq 'RE4-CRM-P3R7'))"),[Text.UTF8Encoding]::new($true))
} else {Copy-Item -LiteralPath $Operator -Destination $driver}
$new=Read-Local (Join-Path $Bundle 'manifest.json');$reports=@()
function Seed([int]$i) {
    $script:workspace=Join-Path $root ('c'+$i);$null=New-Item -ItemType Directory -Path $workspace
    $script:previousRecords=Join-Path $workspace 'r6';$prevDir=Join-Path $previousRecords 'a';$null=New-Item -ItemType Directory -Path $prevDir -Force
    $localReceipt=Join-Path $prevDir 'receipt.json';Copy-Item -LiteralPath $sourceReceipt -Destination $localReceipt
    [IO.File]::WriteAllText((Join-Path $previousRecords 'latest-receipt.txt'),$localReceipt)
    $device=Join-Path $workspace 'sd';$script:patches=Join-Path $device 'Switch\SD Card\atmosphere\exefs_patches'
    foreach($e in $source.Baseline) {
        $back=$e.Backup
        if (-not (Test-Path -LiteralPath $back)) {
            if ($e.Module -ceq 'main') {$back=Join-Path 'D:\RE4\mods\crm-p2' $e.ActualName}
            else {$back=(Get-ChildItem -LiteralPath 'D:\RE4\ref\gyro_user' -File -Recurse -Filter $e.ActualName | Where-Object {(File-Hash $_.FullName) -ceq $e.SHA256}|Select-Object -First 1).FullName}
        }
        Assert ($back -and (File-Hash $back) -ceq $e.SHA256) 'Original backup differs'
        $dir=Join-Path $patches $e.Folder;$null=New-Item -ItemType Directory -Path $dir -Force;Copy-Item -LiteralPath $back -Destination (Join-Path $dir $e.DisabledName)
    }
    $dir=Join-Path $patches $old.id;$null=New-Item -ItemType Directory -Path $dir
    foreach($m in $old.modules) {Copy-Item -LiteralPath (Join-Path $oldBundle $m.patch_file) -Destination (Join-Path $dir $m.patch_file)}
    $history=Join-Path $patches 'history';$null=New-Item -ItemType Directory -Path $history
    foreach($m in $old.modules){foreach($n in 1..12){[IO.File]::WriteAllText((Join-Path $history ('_history_probe_'+$n+'_'+$m.patch_file)),'irrelevant')}}
    [MtpP3Fixture]::Root=$device;[MtpP3Fixture]::Events.Clear();[MtpP3Fixture]::Renames=0;[MtpP3Fixture]::Uploads=0;[MtpP3Fixture]::Audits=0;[MtpP3Fixture]::ComCalls=0;[MtpP3Fixture]::CutAt=0;[MtpP3Fixture]::Disconnected=$false;$global:LostOpen=0
    $script:planFile=Join-Path $workspace 'deployment-plan.json'
    Save-Local $planFile ([ordered]@{version=$new.id;bundle=$Bundle;manifest_sha256=File-Hash (Join-Path $Bundle 'manifest.json');frozen_sha256=File-Hash (Join-Path $Bundle 'FROZEN.json');installer_sha256=File-Hash (Join-Path $Bundle 'manage-crm-p3.ps1');operator_sha256=File-Hash $driver;previous_bundle=$oldBundle;previous_frozen_sha256=File-Hash (Join-Path $oldBundle 'FROZEN.json');previous_manifest_sha256=File-Hash (Join-Path $oldBundle 'manifest.json');previous_installer_sha256=File-Hash (Join-Path $oldBundle 'manage-crm-p3.ps1');previous_records=$previousRecords;previous_receipt=$localReceipt;previous_receipt_sha256=File-Hash $localReceipt;previous_transaction=$source.Id;five_baseline_receipt=$priorFive;five_baseline_receipt_sha256=File-Hash $priorFive})
}
function Operate([string]$Kind) {return (& $driver -PlanPath $planFile -Action $Kind |Out-String|ConvertFrom-Json)}
function Check-Physical([string]$Version) {
    $active=@(Get-ChildItem -LiteralPath $patches -File -Recurse|Where-Object {$_.Name -cmatch '^[0-9a-fA-F]{2,64}\.ips$'})
    if ($Version -ceq 'original') {
        Assert ($active.Count -eq 5) 'Original file count differs';foreach($e in $source.Baseline){$f=Join-Path (Join-Path $patches $e.Folder) $e.ActualName;Assert ((File-Hash $f) -ceq $e.SHA256) 'Original five path/hash differs'}
    } else {
        $m=if ($Version -ceq 'r6') {$old} else {$new};Assert ($active.Count -eq 4) 'Four-file count differs'
        foreach($e in $m.modules){$f=Join-Path (Join-Path $patches $m.id) $e.patch_file;Assert ((File-Hash $f) -ceq $e.patch_sha256) 'Version path/hash differs'}
    }
}
function Fail-Required($Run,[string]$Message){$errorMessage=$null;try {& $Run|Out-Null} catch {$errorMessage=$_.Exception.Message};Assert ([bool]$errorMessage) ('Expected failure: '+$Message);return $errorMessage}
function Reconnect {[MtpP3Fixture]::Disconnected=$false;[MtpP3Fixture]::CutAt=0;$global:LostOpen=0}
function No-Mutation($Run) {$beforeRename=[MtpP3Fixture]::Renames;$beforeUpload=[MtpP3Fixture]::Uploads;& $Run|Out-Null;Assert ($beforeRename -eq [MtpP3Fixture]::Renames -and $beforeUpload -eq [MtpP3Fixture]::Uploads) ('Repeated '+$Run+' changed counts '+$beforeRename+'/'+$beforeUpload+' to '+[MtpP3Fixture]::Renames+'/'+[MtpP3Fixture]::Uploads)}
$i=0
foreach ($scenario in @('clean-hidden','clean-visible','partial-r7-disable','partial-r7-activate','after-final-commit','changed-r6','foreign-alias','rollback-loss','rollback-switch-to-install','original-loss','original-switch-to-install','r6-reinstall-loss','other-operator-lock')) {
    Seed (++$i);[MtpP3Fixture]::Hide=($scenario -cne 'clean-visible');$fail=$null
    $pre=Operate Prepare;Assert ($pre.PackageValidated -and -not $pre.TransportOpened -and [MtpP3Fixture]::ComCalls -eq 0) 'Prepare accessed a transport'
    if ($scenario -in 'changed-r6','foreign-alias') {
        $m=$old.modules|Where-Object name -ceq 'main';$src=Join-Path (Join-Path $patches $old.id) $m.patch_file;$temp=Join-Path $patches 'elsewhere';$null=New-Item -ItemType Directory -Path $temp;$other=Join-Path $temp $m.patch_file
        if($scenario -ceq 'changed-r6'){Move-Item -LiteralPath $src -Destination $other}else{Copy-Item -LiteralPath $src -Destination $other}
        $fail=Fail-Required {Operate Install} $scenario;Assert ([MtpP3Fixture]::Uploads -eq 0 -and [MtpP3Fixture]::Renames -eq 0) 'Foreign baseline was mutated'
        if($scenario -ceq 'changed-r6'){Move-Item -LiteralPath $other -Destination $src}else{Remove-Item -LiteralPath $other}
    }
    if ($scenario -ceq 'other-operator-lock') {
        $held=[IO.Path]::Combine($workspace,'lock-ready');$end=[IO.Path]::Combine($workspace,'lock-end')
        $job=Start-Job -ArgumentList $held,$end -ScriptBlock {param($r,$e)$m=[Threading.Mutex]::new($false,'Local\RE4-R6-Upgrade');$null=$m.WaitOne();try{[IO.File]::WriteAllText($r,'ready');while(-not [IO.File]::Exists($e)){[Threading.Thread]::Sleep(15)}}finally{$m.ReleaseMutex();$m.Dispose()}}
        try {
            for($tick=0;$tick -lt 450 -and -not (Test-Path -LiteralPath $held);$tick++){[Threading.Thread]::Sleep(20)}
            Assert (Test-Path -LiteralPath $held) 'Lock fixture unavailable';$fail=Fail-Required {Operate Install} $scenario
            $rawManager=Join-Path $Bundle 'manage-crm-p3.ps1';$rawManifest=Join-Path $Bundle 'manifest.json'
            $null=Fail-Required {& $rawManager -Action Status -ManifestPath $rawManifest -RecordRoot (Join-Path $workspace 'busy')} 'low-level manager also respects R6 operator lock'
            Assert ([MtpP3Fixture]::ComCalls -eq 0) 'Busy operator/manager opened transport'
        }finally{[IO.File]::WriteAllText($end,'done');$null=Wait-Job $job;Remove-Job $job}
    }
    if ($scenario -in 'partial-r7-disable','partial-r7-activate','after-final-commit') {
        if($scenario -ceq 'after-final-commit'){$global:LostOpen=3}else{[MtpP3Fixture]::CutAt=if($scenario -ceq 'partial-r7-disable'){2}else{6}}
        $fail=Fail-Required {Operate Install} $scenario;Reconnect
    }
    $r7=Operate Install;Check-Physical 'r7';No-Mutation {Operate Install}
    if($scenario -in 'rollback-loss','rollback-switch-to-install') {
        [MtpP3Fixture]::CutAt=[MtpP3Fixture]::Renames+2;$fail=Fail-Required {Operate Rollback} $scenario;Reconnect
        if($scenario -ceq 'rollback-switch-to-install') {$null=Operate Install;Check-Physical 'r7'}
    }
    $back=Operate Rollback;Check-Physical 'r6';No-Mutation {Operate Rollback};Assert ($back.R6Transaction -ceq $source.Id) 'Direct rollback did not retain original R6 transaction'
    if($scenario -in 'original-loss','original-switch-to-install') {
        [MtpP3Fixture]::CutAt=[MtpP3Fixture]::Renames+3;$fail=Fail-Required {Operate Original} $scenario;Reconnect
        if($scenario -ceq 'original-switch-to-install') {$null=Operate Install;Check-Physical 'r7'}
    }
    $base=Operate Original;Check-Physical 'original';No-Mutation {Operate Original}
    if($scenario -ceq 'clean-hidden') {
        $rawManager=Join-Path $Bundle 'manage-crm-p3.ps1';$probeRecords=Join-Path $workspace 'reject';$rawManifest=Join-Path $Bundle 'manifest.json';$snap=Join-Path $workspace 'upgrades\from-r6\r6-original-receipt.json'
        $calls=[MtpP3Fixture]::ComCalls
        $null=Fail-Required {& $rawManager -Action Install -ManifestPath $rawManifest -RecordRoot $probeRecords} 'missing source receipt'
        Assert ([MtpP3Fixture]::ComCalls -eq $calls) 'Missing source receipt opened a transport'
        No-Mutation {$null=Fail-Required {& $rawManager -Action Install -ManifestPath $rawManifest -RecordRoot $probeRecords -ExpectedBaselineReceipt $snap} 'direct upgrade of five original files'}
        Assert (-not (Test-Path -LiteralPath (Join-Path $probeRecords 'latest-receipt.txt'))) 'Five-file direct upgrade created a transaction'
    }
    if($scenario -in 'clean-hidden','clean-visible','r6-reinstall-loss') {
        if($scenario -ceq 'r6-reinstall-loss'){[MtpP3Fixture]::CutAt=[MtpP3Fixture]::Renames+3;$fail=Fail-Required {Operate RestoreR6} $scenario;Reconnect}
        $re=Operate RestoreR6;Check-Physical 'r6';Assert ($re.R6Transaction -cne $source.Id) 'Reinstalling R6 did not create a real new transaction';$null=Operate Install;Check-Physical 'r7';$null=Operate Original;Check-Physical 'original'
    }
    $historyReads=@([MtpP3Fixture]::Events|Where-Object {$_ -like 'readback|*_history_probe_*'}).Count
    Assert ($historyReads -eq 0) 'Read inactive historical files'
    $reports+=[pscustomobject]@{Scenario=$scenario;Passed=$true;ExpectedFailure=$fail;FinalActive=5;OverlapGuards=[MtpP3Fixture]::Audits;HistoryReadbacks=$historyReads;Renames=[MtpP3Fixture]::Renames;Uploads=[MtpP3Fixture]::Uploads;MockTransportCalls=[MtpP3Fixture]::ComCalls}
}
$result=[ordered]@{Passed=$true;SourceReceiptSHA256=File-Hash $sourceReceipt;ManifestSHA256=File-Hash (Join-Path $Bundle 'manifest.json');FrozenSHA256=File-Hash (Join-Path $Bundle 'FROZEN.json');ManagerSHA256=File-Hash (Join-Path $Bundle 'manage-crm-p3.ps1');OperatorSHA256=File-Hash $Operator;ExecutedOperatorSHA256=File-Hash $driver;TestFixtureOnly=[bool]$UseTestFixture;ExactProductionOperator=(-not $UseTestFixture);RealDeviceAccess=$false;RealCOMCalls=0;Cases=$reports;RunnerSHA256=File-Hash $PSCommandPath}
$file=if($UseTestFixture){'installer-r7-operator-synthetic-results.json'}else{'installer-r7-operator-results.json'}
Save-Local (Join-Path $PSScriptRoot $file) $result
[pscustomobject]@{Passed=$true;Cases=$reports.Count;TestFixtureOnly=$result.TestFixtureOnly;RealDeviceAccess=$false;Report=$file}|ConvertTo-Json -Compress
