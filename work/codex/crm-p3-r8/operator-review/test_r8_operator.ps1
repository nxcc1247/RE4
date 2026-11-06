[CmdletBinding()]
param([switch]$UseTestFixture,[string]$Bundle='',[string]$Operator='')
$ErrorActionPreference='Stop'
function Assert($Ok,[string]$Message) {if(-not $Ok){throw $Message}}
function Read-Local($p) {Get-Content -LiteralPath $p -Raw -Encoding UTF8|ConvertFrom-Json}
function File-Hash($p) {(Get-FileHash -LiteralPath $p).Hash.ToLowerInvariant()}
function Save-Local($p,$data) {[IO.File]::WriteAllText($p,(ConvertTo-Json -InputObject $data -Depth 40),[Text.UTF8Encoding]::new($false))}
function No-Mutation($run) {$b=[MtpP3Fixture]::Renames;$u=[MtpP3Fixture]::Uploads;& $run|Out-Null;Assert ($b -eq [MtpP3Fixture]::Renames -and $u -eq [MtpP3Fixture]::Uploads) ('Unexpected device writes: '+$run)}
function Rejected($run,$why) {$msg=$null;try{& $run|Out-Null}catch{$msg=$_.Exception.Message};Assert ([bool]$msg) ('Missing rejection: '+$why);return $msg}
Assert ([bool]$UseTestFixture -ne [bool]$Bundle) 'Choose synthetic or frozen R8 input'
if(-not $Operator){$Operator=Join-Path $PSScriptRoot 'deploy_r8_session.ps1'}
$oldBundle='D:\RE4\mods\crm-p3-r7';$olderBundle='D:\RE4\mods\crm-p3-r6'
$sourceReceipt='D:\RE4\work\codex\crm-p3-r7\deployments\20261106-172116-b2a7ee94\receipt.json'
$snapshot='D:\RE4\work\codex\crm-p3-r8\upgrades\from-r7\r7-original-receipt.json';if(Test-Path -LiteralPath $snapshot){$sourceReceipt=$snapshot}
$source6='D:\RE4\work\codex\crm-p3-r7\upgrades\from-r6\r6-original-receipt.json';$source5='D:\RE4\work\codex\crm-p3-r6\upgrades\from-r5\r5-original-receipt.json'
Assert ((File-Hash $sourceReceipt) -ceq '75cf55210690b1a626547eb2c04083c8869b1e9dc758fe00702f81e20c0a43c9' -and (File-Hash $source6) -ceq 'dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287') 'Wrong source transactions'
$donor=Join-Path $olderBundle 'implementation\operator-review\installer-r6-tests.ps1';Assert ((File-Hash $donor) -ceq 'cc771fd669d39e6cb0a8e7fe03e93ff91f75ef99b1a89dce8f0c33a386f384bb') 'Wrong fake transport'
$root=Join-Path $PSScriptRoot ('t'+[guid]::NewGuid().ToString('N').Substring(0,5));$null=New-Item -ItemType Directory -Path $root
$src=Get-Content -LiteralPath $donor -Raw;$cs=[regex]::Match($src,"(?s)Add-Type -TypeDefinition @'\r?\n(.*?)\r?\n'@").Groups[1].Value
Assert ($cs.Contains('public class P3FakeFolder')) 'Fake USB transport missing'
$guards=@'
 public static string Workspace; public static int Audits, CutAt; public static bool Disconnected;
 public static void Guard(string path){string r=Path.GetFullPath(Workspace).TrimEnd('\\'),p=Path.GetFullPath(path);if(p!=r&&!p.StartsWith(r+"\\",StringComparison.OrdinalIgnoreCase))throw new IOException("Fake USB escaped fixture: "+p);}
 public static void Audit(){
   Audits++;
   var active=Directory.GetFiles(Root,"*.ips",SearchOption.AllDirectories).Where(p=>p.EndsWith(".ips",StringComparison.Ordinal)&&Path.GetFileNameWithoutExtension(p).All(Uri.IsHexDigit));
   if(active.Select(p=>Path.GetFileName(Path.GetDirectoryName(p))).Where(n=>n=="RE4-CRM-P3R6"||n=="RE4-CRM-P3R7"||n=="RE4-CRM-P3R8").Distinct().Count()>1)throw new IOException("R6/R7/R8 overlap");
   if(CutAt>0&&CutAt==Renames){Disconnected=true;throw new IOException("Injected lost cable after rename");}
 }
'@
$cs=$cs.Replace('public static class MtpP3Fixture {','public static class MtpP3Fixture {'+[Environment]::NewLine+$guards)
$cs=$cs.Replace('public P3FakeItem(string p){PathValue=p;}','public P3FakeItem(string p){MtpP3Fixture.Guard(p);PathValue=p;}').Replace('public P3FakeFolder(string p){Root=p;}','public P3FakeFolder(string p){MtpP3Fixture.Guard(p);Root=p;}')
$cs=$cs.Replace('File.Move(PathValue,dest);PathValue=dest;','MtpP3Fixture.Guard(dest);File.Move(PathValue,dest);PathValue=dest;MtpP3Fixture.Audit();')
$cs=$cs.Replace('File.Copy(source.PathValue,dest,false);','MtpP3Fixture.Guard(dest);File.Copy(source.PathValue,dest,false);if(upload)MtpP3Fixture.Audit();')
$cs=$cs.Replace('public P3FakeItem[] Items(){return','public P3FakeItem[] Items(){if(MtpP3Fixture.Disconnected)throw new IOException("Fake USB disconnected");return')
$tmp=Join-Path $root 'tmp';$null=New-Item -ItemType Directory -Path $tmp;$saved=$env:TEMP;$savedTmp=$env:TMP
try{$env:TEMP=$tmp;$env:TMP=$tmp;Add-Type -TypeDefinition $cs}finally{$env:TEMP=$saved;$env:TMP=$savedTmp}
[MtpP3Fixture]::Workspace=$root
function New-Object {param([string]$ComObject) Assert ($ComObject -ceq 'Shell.Application') 'Unexpected COM request';[MtpP3Fixture]::ComCalls++;if($global:lostOpen -eq [MtpP3Fixture]::ComCalls){throw 'Injected transport-open failure'};return [P3FakeShell]::new()}
function Start-Sleep {param([int]$Milliseconds)}
$old=Read-Local (Join-Path $oldBundle 'manifest.json');$source=Read-Local $sourceReceipt;$driver=Join-Path $root 'op.ps1'
if($UseTestFixture){
    $Bundle=Join-Path $root 'b';$null=New-Item -ItemType Directory -Path $Bundle;Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'manage-crm-p3.ps1') -Destination (Join-Path $Bundle 'manage-crm-p3.ps1')
    $mods=@();foreach($m in $old.modules){
        $bytes=[IO.File]::ReadAllBytes((Join-Path $oldBundle $m.patch_file));if($m.name -ceq 'main'){$bytes[$bytes.Length-5]=$bytes[$bytes.Length-5] -bxor 8}
        $path=Join-Path $Bundle $m.patch_file;[IO.File]::WriteAllBytes($path,$bytes);$mods+=[ordered]@{name=$m.name;module_id=$m.module_id;patch_file=$m.patch_file;patch_size=$bytes.Length;patch_sha256=File-Hash $path}
    }
    Save-Local (Join-Path $Bundle 'manifest.json') ([ordered]@{schema_version=1;id='RE4-CRM-P3R8';title_id='010099A00BC1E000';offline_verified=$true;test_fixture_only=$true;installer_sha256=File-Hash (Join-Path $Bundle 'manage-crm-p3.ps1');modules=$mods})
    $files=[ordered]@{};foreach($f in Get-ChildItem -LiteralPath $Bundle -File){$files[$f.Name]=File-Hash $f.FullName}
    Save-Local (Join-Path $Bundle 'FROZEN.json') ([ordered]@{manifest_sha256=File-Hash (Join-Path $Bundle 'manifest.json');files=$files})
    $text=[IO.File]::ReadAllText($Operator);$guard='-not $Manifest.test_fixture_only';Assert ($text.Contains($guard) -and $text.IndexOf($guard) -eq $text.LastIndexOf($guard)) 'Test-only guard changed'
    [IO.File]::WriteAllText($driver,$text.Replace($guard,"([bool]`$Manifest.test_fixture_only -eq (`$Manifest.id -ceq 'RE4-CRM-P3R8'))"),[Text.UTF8Encoding]::new($true))
}else{Copy-Item -LiteralPath $Operator -Destination $driver}
$new=Read-Local (Join-Path $Bundle 'manifest.json')
function Seed([int]$index){
    $script:area=Join-Path $root ('c'+$index);$null=New-Item -ItemType Directory -Path $area
    $script:oldWork=Join-Path $area 'p';$script:oldRecords=Join-Path $oldWork 'deployments';$dir=Join-Path $oldRecords 'a';$null=New-Item -ItemType Directory -Path $dir -Force
    $script:oldFile=Join-Path $dir 'receipt.json';Copy-Item -LiteralPath $sourceReceipt -Destination $oldFile;[IO.File]::WriteAllText((Join-Path $oldRecords 'latest-receipt.txt'),$oldFile)
    $device=Join-Path $area 'sd';$script:patches=Join-Path $device 'Switch\SD Card\atmosphere\exefs_patches'
    foreach($row in $source.Baseline){$save=Join-Path $olderBundle $row.ActualName;Assert ((File-Hash $save) -ceq $row.SHA256) 'R7 underlying baseline differs';$where=Join-Path $patches $row.Folder;$null=New-Item -ItemType Directory -Force -Path $where;Copy-Item -LiteralPath $save -Destination (Join-Path $where $row.DisabledName)}
    $where=Join-Path $patches $old.id;$null=New-Item -ItemType Directory -Path $where
    foreach($m in $old.modules){Copy-Item -LiteralPath (Join-Path $oldBundle $m.patch_file) -Destination (Join-Path $where $m.patch_file)}
    $history=Join-Path $patches 'history';$null=New-Item -ItemType Directory -Path $history
    foreach($m in $old.modules){foreach($n in 1..12){[IO.File]::WriteAllText((Join-Path $history ('_history_probe_'+$n+'_'+$m.patch_file)),'inactive')}}
    [MtpP3Fixture]::Root=$device;[MtpP3Fixture]::Events.Clear();[MtpP3Fixture]::Renames=0;[MtpP3Fixture]::Uploads=0;[MtpP3Fixture]::Audits=0;[MtpP3Fixture]::ComCalls=0;[MtpP3Fixture]::CutAt=0;[MtpP3Fixture]::Disconnected=$false;$global:lostOpen=0
    $script:planFile=Join-Path $area 'deployment-plan.json'
    Save-Local $planFile ([ordered]@{version=$new.id;bundle=$Bundle;manifest_sha256=File-Hash (Join-Path $Bundle 'manifest.json');frozen_sha256=File-Hash (Join-Path $Bundle 'FROZEN.json');installer_sha256=File-Hash (Join-Path $Bundle 'manage-crm-p3.ps1');operator_sha256=File-Hash $driver;previous_bundle=$oldBundle;previous_records=$oldRecords;previous_receipt=$oldFile;previous_receipt_sha256=File-Hash $oldFile;previous_transaction=$source.Id;previous_manifest_sha256=File-Hash (Join-Path $oldBundle 'manifest.json');previous_installer_sha256=File-Hash (Join-Path $oldBundle 'manage-crm-p3.ps1');previous_frozen_sha256=File-Hash (Join-Path $oldBundle 'FROZEN.json')})
}
function Execute([string]$name){return (& $driver -Action $name -PlanPath $planFile|Out-String|ConvertFrom-Json)}
function Physical($m){$active=@(Get-ChildItem -LiteralPath $patches -File -Recurse|Where-Object {$_.Name -cmatch '^[0-9a-fA-F]{2,64}\.ips$'});Assert ($active.Count -eq 4) 'Physical activity count differs';foreach($e in $m.modules){$path=Join-Path (Join-Path $patches $m.id) $e.patch_file;Assert ((File-Hash $path) -ceq $e.patch_sha256) 'Active bytes differ'}}
function Reconnect {[MtpP3Fixture]::CutAt=0;[MtpP3Fixture]::Disconnected=$false;$global:lostOpen=0}
function Earlier-Chain {
    # Supply an isolated R6 receipt/base layer, then call the unchanged R7 operator.
    $r6=Read-Local $source6;$old6=Read-Local (Join-Path $olderBundle 'manifest.json');$records6=Join-Path $area 'r6';$di=Join-Path $records6 'a';$null=New-Item -ItemType Directory -Force -Path $di
    $rec=Join-Path $di 'receipt.json';Copy-Item -LiteralPath $source6 -Destination $rec;[IO.File]::WriteAllText((Join-Path $records6 'latest-receipt.txt'),$rec)
    foreach($e in $r6.Baseline){$back=$e.Backup;if(-not(Test-Path -LiteralPath $back)){if($e.Module -ceq 'main'){$back=Join-Path 'D:\RE4\mods\crm-p2' $e.ActualName}else{$back=(Get-ChildItem -LiteralPath 'D:\RE4\ref\gyro_user' -Recurse -File -Filter $e.ActualName|Where-Object {(File-Hash $_.FullName) -ceq $e.SHA256}|Select-Object -First 1).FullName}};Assert ($back -and (File-Hash $back) -ceq $e.SHA256) 'Wrong original-five backup';$dir=Join-Path $patches $e.Folder;$null=New-Item -ItemType Directory -Force -Path $dir;Copy-Item -LiteralPath $back -Destination (Join-Path $dir $e.DisabledName)}
    $previousOperator=Join-Path $oldBundle 'implementation\deploy_r7_session.ps1';$r7plan=Join-Path $oldWork 'deployment-plan.json'
    Save-Local $r7plan ([ordered]@{version=$old.id;bundle=$oldBundle;manifest_sha256=File-Hash (Join-Path $oldBundle 'manifest.json');frozen_sha256=File-Hash (Join-Path $oldBundle 'FROZEN.json');installer_sha256=File-Hash (Join-Path $oldBundle 'manage-crm-p3.ps1');operator_sha256=File-Hash $previousOperator;previous_bundle=$olderBundle;previous_records=$records6;previous_receipt=$rec;previous_transaction=$r6.Id;previous_receipt_sha256=File-Hash $rec;previous_manifest_sha256=File-Hash (Join-Path $olderBundle 'manifest.json');previous_frozen_sha256=File-Hash (Join-Path $olderBundle 'FROZEN.json');previous_installer_sha256=File-Hash (Join-Path $olderBundle 'manage-crm-p3.ps1');five_baseline_receipt=$source5;five_baseline_receipt_sha256=File-Hash $source5})
    & $previousOperator -Action Rollback -PlanPath $r7plan|Out-Null;Physical $old6
    & $previousOperator -Action Original -PlanPath $r7plan|Out-Null
    $active=@(Get-ChildItem -LiteralPath $patches -File -Recurse|Where-Object {$_.Name -cmatch '^[0-9a-fA-F]{2,64}\.ips$'});Assert ($active.Count -eq 5) 'Underlying original active count differs';foreach($e in $r6.Baseline){Assert ((File-Hash (Join-Path (Join-Path $patches $e.Folder) $e.ActualName)) -ceq $e.SHA256) 'Underlying original bytes differ'}
    $before=[MtpP3Fixture]::ComCalls;No-Mutation {$null=Rejected {Execute Install} 'retired R7 transaction'};Assert ([MtpP3Fixture]::ComCalls -eq $before) 'Retired upstream receipt reached device'
}
$results=@();$i=0
foreach($scenario in @('clean-hidden','clean-visible','disable-loss','activation-loss','final-status-loss','changed-r7','foreign-alias','rollback-loss','rollback-switch-to-install','other-operator-lock','earlier-chain')) {
    Seed (++$i);[MtpP3Fixture]::Hide=($scenario -cne 'clean-visible');$fail=$null
    $p=Execute Prepare;Assert ($p.PackageValidated -and -not $p.TransportOpened -and [MtpP3Fixture]::ComCalls -eq 0) 'Prepare accessed transport';No-Mutation {Execute Rollback};Physical $old
    if($scenario -in 'changed-r7','foreign-alias'){
        $m=$old.modules|Where-Object name -ceq 'main';$src=Join-Path (Join-Path $patches $old.id) $m.patch_file;$where=Join-Path $patches 'foreign';$null=New-Item -ItemType Directory -Path $where;$dest=Join-Path $where $m.patch_file
        if($scenario -ceq 'changed-r7'){Move-Item -LiteralPath $src -Destination $dest}else{Copy-Item -LiteralPath $src -Destination $dest}
        $fail=Rejected {Execute Install} $scenario;Assert ([MtpP3Fixture]::Uploads -eq 0 -and [MtpP3Fixture]::Renames -eq 0) 'Foreign baseline was mutated'
        if($scenario -ceq 'changed-r7'){Move-Item -LiteralPath $dest -Destination $src}else{Remove-Item -LiteralPath $dest}
    }
    if($scenario -ceq 'other-operator-lock'){
        $ready=Join-Path $area 'ready';$done=Join-Path $area 'done';$job=Start-Job -ArgumentList $ready,$done -ScriptBlock {param($r,$d)$m=[Threading.Mutex]::new($false,'Local\RE4-R6-Upgrade');$null=$m.WaitOne();try{[IO.File]::WriteAllText($r,'yes');while(-not [IO.File]::Exists($d)){[Threading.Thread]::Sleep(15)}}finally{$m.ReleaseMutex();$m.Dispose()}}
        try{for($j=0;$j -lt 450 -and -not(Test-Path -LiteralPath $ready);$j++){[Threading.Thread]::Sleep(20)};Assert (Test-Path -LiteralPath $ready) 'Lock fixture failed';$before=[MtpP3Fixture]::ComCalls;$fail=Rejected {Execute Install} $scenario;$mgr=Join-Path $Bundle 'manage-crm-p3.ps1';$null=Rejected {& $mgr -Action Status -ManifestPath (Join-Path $Bundle 'manifest.json') -RecordRoot (Join-Path $area 'busy')} 'raw manager lock';Assert ([MtpP3Fixture]::ComCalls -eq $before) 'Busy path opened transport'}finally{[IO.File]::WriteAllText($done,'done');$null=Wait-Job $job;Remove-Job $job}
    }
    if($scenario -in 'disable-loss','activation-loss','final-status-loss'){
        if($scenario -ceq 'final-status-loss'){$global:lostOpen=[MtpP3Fixture]::ComCalls+3}else{[MtpP3Fixture]::CutAt=if($scenario -ceq 'disable-loss'){2}else{6}}
        $fail=Rejected {Execute Install} $scenario;Reconnect
    }
    $installed=Execute Install;Physical $new;No-Mutation {Execute Install};Assert ((File-Hash $oldFile) -ceq (File-Hash $sourceReceipt)) 'R8 changed its R7 source transaction'
    if($scenario -in 'rollback-loss','rollback-switch-to-install'){[MtpP3Fixture]::CutAt=[MtpP3Fixture]::Renames+2;$fail=Rejected {Execute Rollback} $scenario;Reconnect;if($scenario -ceq 'rollback-switch-to-install'){$null=Execute Install;Physical $new}}
    $back=Execute Rollback;Physical $old;No-Mutation {Execute Rollback};Assert ($back.R7Transaction -ceq $source.Id -and (File-Hash $oldFile) -ceq (File-Hash $sourceReceipt)) 'Direct rollback did not retain exact R7 transaction'
    if($scenario -ceq 'earlier-chain'){Earlier-Chain}
    $reads=@([MtpP3Fixture]::Events|Where-Object {$_ -like 'readback|*_history_probe_*'}).Count;Assert ($reads -eq 0) 'Inactive history was read'
    $results+=[pscustomobject]@{Scenario=$scenario;Passed=$true;R7FourVerified=$true;EarlierChain=($scenario -ceq 'earlier-chain');ExpectedFailure=$fail;OverlapGuards=[MtpP3Fixture]::Audits;HistoryReadbacks=$reads;Renames=[MtpP3Fixture]::Renames;Uploads=[MtpP3Fixture]::Uploads}
}
$report=[ordered]@{Passed=$true;ManifestSHA256=File-Hash (Join-Path $Bundle 'manifest.json');FrozenSHA256=File-Hash (Join-Path $Bundle 'FROZEN.json');SourceReceiptSHA256=File-Hash $sourceReceipt;ManagerSHA256=File-Hash (Join-Path $Bundle 'manage-crm-p3.ps1');OperatorSHA256=File-Hash $Operator;ExecutedOperatorSHA256=File-Hash $driver;TestFixtureOnly=[bool]$UseTestFixture;ExactProductionOperator=(-not $UseTestFixture);RealDeviceAccess=$false;RealCOMCalls=0;Cases=$results;RunnerSHA256=File-Hash $PSCommandPath}
$name=if($UseTestFixture){'installer-r8-operator-synthetic-results.json'}else{'installer-r8-operator-results.json'};Save-Local (Join-Path $PSScriptRoot $name) $report
[pscustomobject]@{Passed=$true;Cases=$results.Count;TestFixtureOnly=[bool]$UseTestFixture;RealDeviceAccess=$false;Report=$name}|ConvertTo-Json -Compress
