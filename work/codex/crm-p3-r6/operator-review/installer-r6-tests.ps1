param([string]$Installer='', [string]$ProductionManifest='')
$ErrorActionPreference='Stop'
if(-not $Installer){$Installer=Join-Path $PSScriptRoot 'manage-crm-p3.ps1'}
$testRoot=Join-Path $PSScriptRoot ('t'+[guid]::NewGuid().ToString('N').Substring(0,6))
New-Item -ItemType Directory -Path $testRoot | Out-Null
Add-Type -TypeDefinition @'
using System; using System.IO; using System.Linq; using System.Collections.Generic;
public static class MtpP3Fixture {
 public static string Root; public static bool Hide=true;
 public static int Renames=0,Uploads=0,FailRename=0,FailAfterRename=0,FailUpload=0,CorruptUpload=0,ComCalls=0;
 public static int InjectAtUpload=0,HideHelperAtRename=0; public static string ForeignPath,HideHelperPath;
 public static List<string> Events=new List<string>();
}
public class P3FakeItem {
 public string PathValue; public P3FakeItem(string p){PathValue=p;}
 public bool IsFolder{get{return Directory.Exists(PathValue);}}
 public string Name{
  get{string n=Path.GetFileName(PathValue);return !IsFolder&&MtpP3Fixture.Hide&&n.EndsWith(".ips")?n.Substring(0,n.Length-4):n;}
  set{
   MtpP3Fixture.Renames++;
   if(MtpP3Fixture.FailRename==MtpP3Fixture.Renames)throw new IOException("Injected rename failure");
   string n=value;if(MtpP3Fixture.Hide&&PathValue.EndsWith(".ips"))n+=".ips";
   string dest=Path.Combine(Path.GetDirectoryName(PathValue),n);
   MtpP3Fixture.Events.Add("rename|"+PathValue+"|"+dest);
   File.Move(PathValue,dest);PathValue=dest;
   if(MtpP3Fixture.HideHelperAtRename==MtpP3Fixture.Renames)File.Move(MtpP3Fixture.HideHelperPath,MtpP3Fixture.HideHelperPath+".externally-disabled");
   if(MtpP3Fixture.FailAfterRename==MtpP3Fixture.Renames)throw new IOException("Injected post-rename interruption");
  }
 }
 public P3FakeFolder GetFolder{get{return new P3FakeFolder(PathValue);}}
}
public class P3FakeFolder {
 public string Root;public P3FakeFolder(string p){Root=p;}
 public P3FakeItem[] Items(){return Directory.GetFileSystemEntries(Root).Select(x=>new P3FakeItem(x)).ToArray();}
 public P3FakeItem ParseName(string n){return new P3FakeItem(Path.Combine(Root,n));}
 public void NewFolder(string n){Directory.CreateDirectory(Path.Combine(Root,n));}
 public void CopyHere(P3FakeItem source,int flags){
  bool upload=Root.StartsWith(MtpP3Fixture.Root,StringComparison.OrdinalIgnoreCase);
  if(upload){
   MtpP3Fixture.Uploads++;MtpP3Fixture.Events.Add("upload|"+source.PathValue+"|"+Root);
   if(MtpP3Fixture.FailUpload==MtpP3Fixture.Uploads)throw new IOException("Injected upload failure");
  }
  string dest=Path.Combine(Root,Path.GetFileName(source.PathValue));File.Copy(source.PathValue,dest,false);
  if(upload&&MtpP3Fixture.CorruptUpload==MtpP3Fixture.Uploads)File.AppendAllText(dest,"corrupt");
  if(upload&&MtpP3Fixture.InjectAtUpload==MtpP3Fixture.Uploads){Directory.CreateDirectory(Path.GetDirectoryName(MtpP3Fixture.ForeignPath));File.WriteAllText(MtpP3Fixture.ForeignPath,"foreign");}
  if(!upload)MtpP3Fixture.Events.Add("readback|"+source.PathValue+"|"+dest);
 }
}
public class P3FakeShell{public P3FakeFolder Namespace(object p){if(p is int&&(int)p==17)return new P3FakeFolder(MtpP3Fixture.Root);return new P3FakeFolder(p.ToString());}}
'@
# No real Shell COM is possible inside this harness. All mutations remain in
# its unique fixture tree. Actual production manifest/payloads are not invented.
function New-Object{param([string]$ComObject)if($ComObject -cne 'Shell.Application'){throw 'Unexpected COM'};[MtpP3Fixture]::ComCalls++;return [P3FakeShell]::new()}
function Start-Sleep{param([int]$Milliseconds)}
function Assert($Value,[string]$Message){if(-not $Value){throw $Message}}
function Expect-Error([scriptblock]$Run,[string]$Pattern){$message=$null;try{& $Run | Out-Null}catch{$message=$_.Exception.Message};Assert ($message -like $Pattern) ('Unexpected error: '+$message+'; expected '+$Pattern)}
$ids=[ordered]@{main='82C2A04A21D3E0B850F273D4149C900300000000000000000000000000000000';sdk='F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C000000000000000000000000';subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000';rtld='E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000'}
$stems=@{main='82C2A04A21D3E0B850F273D4149C9003';sdk='F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C';subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF';rtld='E701850BDB94823AFB3C0F133137832BF0E8D666'}
$old=@{main='D:\RE4\mods\crm-p2\82C2A04A21D3E0B850F273D4149C9003.ips'}
foreach($name in @('sdk','subsdk0')){$old[$name]=(Get-ChildItem -LiteralPath 'D:\RE4\ref\gyro_user' -Recurse -File -Filter ($stems[$name]+'.ips') | Select-Object -First 1).FullName;Assert ([bool]$old[$name]) 'Missing reviewed old gyro fixture'}
$gyroMain='D:\RE4\work\codex\mtp-c1-20261105\backup-1\82C2A04A21D3E0B850F273D4149C9003.ips'
$passed=[Collections.Generic.List[string]]::new()
$sourceHash=(Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash
$productionSHA=$null;$production=$null
if($ProductionManifest){
 $production=Get-Content -LiteralPath $ProductionManifest -Raw -Encoding UTF8 | ConvertFrom-Json
 Assert ($production.id -ceq 'RE4-CRM-P3R6' -and @($production.modules).Count -eq 4) 'Wrong production source identity'
 $productionSHA=(Get-FileHash -LiteralPath $ProductionManifest -Algorithm SHA256).Hash.ToLowerInvariant()
 foreach($entry in $production.modules){
  Assert ([IO.Path]::GetFileName($entry.patch_file) -ceq $entry.patch_file -and $entry.patch_file -notmatch '[\\/:]') 'Unsafe production leaf'
  $p=Join-Path (Split-Path $ProductionManifest) $entry.patch_file
  Assert ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $entry.patch_sha256 -and (Get-Item -LiteralPath $p).Length -eq $entry.patch_size) 'Production payload differs'
 }
}

function Setup([string]$Name,[bool]$Hide=$true,[string[]]$NewModules=@('main','sdk','subsdk0','rtld'),[bool]$GyroBaseline=$false){
 # Keep the .NET Framework fake transport below MAX_PATH on Windows PS5.1.
 # Descriptive case names are saved separately instead of lengthening paths.
 $script:case=Join-Path $testRoot ('c-'+[guid]::NewGuid().ToString('N').Substring(0,6));$script:device=Join-Path $script:case 'device';$script:records=Join-Path $script:case 'r'
 $script:patches=Join-Path $script:device 'Switch\SD Card\atmosphere\exefs_patches'
 $script:bundle=Join-Path $script:case 'bundle';New-Item -ItemType Directory -Path $script:bundle | Out-Null
 [IO.File]::WriteAllText((Join-Path $script:case 'case-name.txt'),$Name)
 $script:baseline=@()
 foreach($name in @('main','sdk','subsdk0')){
  $folder=if($name -eq 'main'){'RE4-CRM-P2'}else{'re4motion'}
  if($GyroBaseline -and $name -eq 'main'){$folder='re4motion'}
  $destDir=Join-Path $script:patches $folder;New-Item -ItemType Directory -Path $destDir -Force | Out-Null
  $path=Join-Path $destDir ($stems[$name]+'.ips');$src=if($GyroBaseline -and $name -eq 'main'){$gyroMain}else{$old[$name]}
  Copy-Item -LiteralPath $src -Destination $path
  $script:baseline += [pscustomobject]@{Name=$name;Path=$path;Hash=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash}
 }
 $entries=@()
 foreach($name in $NewModules){
  # Real, syntactically complete tiny IPS32 fixture payload. Hashes are derived
  # from these bytes, never fake production identities or hardcoded placeholders.
  $file=$ids[$name]+'.ips';$path=Join-Path $script:bundle $file
  $data=[Text.Encoding]::ASCII.GetBytes('TEST-ONLY-P3R6-'+$name)
  [byte[]]$bytes=[Text.Encoding]::ASCII.GetBytes('IPS32')+[byte[]]@(0,0,1,16,0,$data.Length)+$data+[Text.Encoding]::ASCII.GetBytes('EEOF')
  if($production){
   $e=@($production.modules | Where-Object {$_.name -ceq $name});Assert ($e.Count -eq 1) 'Missing production module'
   $bytes=[IO.File]::ReadAllBytes((Join-Path (Split-Path $ProductionManifest) $e[0].patch_file))
  }
  [IO.File]::WriteAllBytes($path,$bytes)
  $entries += [pscustomobject]@{name=$name;module_id=$ids[$name];patch_file=$file;patch_size=$bytes.Length;patch_sha256=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
 }
 $script:manifest=Join-Path $script:bundle 'manifest.json'
 [ordered]@{schema_version=1;id='RE4-CRM-P3R6';title_id='010099A00BC1E000';offline_verified=$true;test_fixture_only=$true;modules=$entries} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $script:manifest -Encoding UTF8
 [MtpP3Fixture]::Root=$script:device;[MtpP3Fixture]::Hide=$Hide;[MtpP3Fixture]::Renames=0;[MtpP3Fixture]::Uploads=0;[MtpP3Fixture]::ComCalls=0
 [MtpP3Fixture]::FailRename=0;[MtpP3Fixture]::FailAfterRename=0;[MtpP3Fixture]::FailUpload=0;[MtpP3Fixture]::CorruptUpload=0;[MtpP3Fixture]::InjectAtUpload=0;[MtpP3Fixture]::HideHelperAtRename=0
 [MtpP3Fixture]::Events.Clear()
}
function Invoke-Installer([string]$Action){& $Installer -Action $Action -ManifestPath $script:manifest -RecordRoot $script:records}
function Add-DuplicateOldHelpers {
 $dir=Join-Path $script:patches '_off_re4motion';New-Item -ItemType Directory -Path $dir | Out-Null
 foreach($name in @('sdk','subsdk0')){
  $path=Join-Path $dir ($stems[$name]+'.ips');Copy-Item -LiteralPath $old[$name] -Destination $path
  $script:baseline += [pscustomobject]@{Name=$name;Path=$path;Hash=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash}
 }
}
function Latest{$script:receiptFile=(Get-Content -LiteralPath (Join-Path $script:records 'latest-receipt.txt') -Raw).Trim();Get-Content -LiteralPath $script:receiptFile -Raw | ConvertFrom-Json}
function Assert-Baseline{
 foreach($e in $script:baseline){Assert (Test-Path -LiteralPath $e.Path) ('Missing baseline '+$e.Name);Assert ((Get-FileHash -LiteralPath $e.Path -Algorithm SHA256).Hash -ceq $e.Hash) ('Wrong baseline '+$e.Name)}
 $r=Latest;Assert ($r.State -eq 'baseline-restored') 'Receipt not restored'
 foreach($m in $r.Modules){
  $p=Join-Path $script:patches ('RE4-CRM-P3R6\'+$m.File)
  if(Test-Path -LiteralPath $p){
   # Get-Item can echo requested casing on Windows. Directory enumeration is
   # required to distinguish an actually inactive .IPS from an active .ips.
   $actual=@(Get-ChildItem -LiteralPath (Split-Path $p) -File | Where-Object {$_.Name -eq $m.File})
   Assert ($actual.Count -eq 1 -and [IO.Path]::GetExtension($actual[0].Name) -cne '.ips') 'P3 active after rollback'
  }
 }
}
function Assert-Install{
 $r=Latest;Assert ($r.State -eq 'installed-and-readback-verified') 'Wrong installed state'
 foreach($e in $script:baseline){Assert (-not(Test-Path -LiteralPath $e.Path)) 'Baseline remains active'}
 foreach($m in $r.Modules){$p=Join-Path $script:patches ('RE4-CRM-P3R6\'+$m.File);Assert (Test-Path -LiteralPath $p) 'Missing new module';Assert ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $m.SHA256) 'New module hash mismatch'}
}
foreach($hide in @($true,$false)){
 Setup ('roundtrip-'+$hide) $hide
 & $Installer -ValidateOnly -ManifestPath $manifest | Out-Null;Assert ([MtpP3Fixture]::ComCalls -eq 0) 'ValidateOnly opened transport'
 Invoke-Installer Install | Out-Null;Assert-Install
 $events=@([MtpP3Fixture]::Events);$renames=@($events | Where-Object {$_ -like 'rename|*'})
 Assert ($renames.Count -eq 7) 'Unexpected install rename count'
 Assert ($renames[0] -like ('*'+$stems.main+'.ips|*')) 'Old main not disabled first'
 Assert ($renames[3] -like ('*|*\'+$ids.rtld+'.ips')) 'RTLD not activated first'
 Assert ($renames[4] -like ('*|*\'+$ids.sdk+'.ips')) 'SDK not activated after RTLD'
 Assert ($renames[5] -like ('*|*\'+$ids.subsdk0+'.ips')) 'subsdk not activated before main'
 Assert ($renames[6] -like ('*|*\'+$ids.main+'.ips')) 'New main not activated last'
 $firstRename=[Array]::IndexOf($events,$renames[0]);Assert (@($events[0..($firstRename-1)] | Where-Object {$_ -like 'upload|*'}).Count -eq 4) 'Conflicts disabled before all staging'
 $saved=(Get-Content -LiteralPath (Join-Path $records 'latest-receipt.txt') -Raw)
 Invoke-Installer Install | Out-Null;Assert ((Get-Content -LiteralPath (Join-Path $records 'latest-receipt.txt') -Raw) -ceq $saved) 'Idempotent install replaced receipt'
 [MtpP3Fixture]::Hide=-not $hide;[MtpP3Fixture]::Events.Clear()
 Invoke-Installer Rollback | Out-Null;Assert-Baseline
 $renames=@([MtpP3Fixture]::Events | Where-Object {$_ -like 'rename|*'})
 Assert ($renames[0] -like ('*\'+$ids.main+'.ips|*')) 'Rollback did not stop new main first'
 Assert ($renames[-1] -like ('*|*\'+$stems.main+'.ips')) 'Rollback did not restore original main last'
 Invoke-Installer Rollback | Out-Null;Assert-Baseline
 $passed.Add('roundtrip/idempotence/order/hidden-extension toggle '+$hide)
}
foreach($property in @('FailUpload','CorruptUpload')){foreach($step in 1..4){
 Setup ($property+'-'+$step);[MtpP3Fixture]::$property=$step
 Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*';Assert-Baseline
 Assert ([MtpP3Fixture]::Renames -eq 0) 'Changed active files before every stage verified'
 $passed.Add($property+' at stage '+$step)
}}
foreach($property in @('FailRename','FailAfterRename')){foreach($step in 1..7){
 Setup ($property+'-'+$step);[MtpP3Fixture]::$property=$step
 Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*';Assert-Baseline
 $passed.Add($property+' at transaction rename '+$step)
}}
foreach($step in 1..7){
 Setup ('rollback-interruption-'+$step);Invoke-Installer Install | Out-Null
 [MtpP3Fixture]::Renames=0;[MtpP3Fixture]::FailAfterRename=$step
 Expect-Error {Invoke-Installer Rollback} '*Injected post-rename interruption*'
 Invoke-Installer Rollback | Out-Null;Assert-Baseline
 $passed.Add('retry rollback after interruption step '+$step)
}
foreach($name in $ids.Keys){
 Setup ('unknown-'+$name)
 $dir=Join-Path $patches 'foreign';New-Item -ItemType Directory -Path $dir | Out-Null
 [IO.File]::WriteAllText((Join-Path $dir ($ids[$name]+'.ips')),'unknown')
 Expect-Error {Invoke-Installer Install} 'Unreviewed active RE4 module patch*'
 Assert ([MtpP3Fixture]::Renames -eq 0 -and [MtpP3Fixture]::Uploads -eq 0) 'Unknown active caused mutation'
 $passed.Add('unknown '+$name+' full-id blocks before mutation')
}
Setup 'duplicate-gyro-p2-main'
Copy-Item -LiteralPath $gyroMain -Destination (Join-Path $patches ('re4motion\'+$ids.main+'.ips'))
Expect-Error {Invoke-Installer Install} 'Multiple active patches for one module*'
Assert ([MtpP3Fixture]::Renames -eq 0 -and [MtpP3Fixture]::Uploads -eq 0) 'Unsafe duplicate baseline mutated'
$passed.Add('P2 plus gyro main forbidden as rollback baseline')
Setup 'complete-old-gyro' $true @('main','sdk','subsdk0','rtld') $true
Invoke-Installer Install | Out-Null;Assert-Install;Invoke-Installer Rollback | Out-Null;Assert-Baseline
$passed.Add('complete original three-module gyro exact rollback')
foreach($missing in $ids.Keys){
 Setup ('missing-manifest-module-'+$missing) $true @($ids.Keys | Where-Object {$_ -cne $missing})
 Expect-Error {& $Installer -ValidateOnly -ManifestPath $manifest} 'Manifest requires exactly*'
 Assert ([MtpP3Fixture]::ComCalls -eq 0) 'Missing module opened transport'
 $passed.Add('missing manifest '+$missing+' rejected before transport')
}
Setup 'foreign-helper-during-stage'
[MtpP3Fixture]::ForeignPath=Join-Path $patches ('foreign\'+$ids.sdk+'.ips');[MtpP3Fixture]::InjectAtUpload=2
Expect-Error {Invoke-Installer Install} '*Recovery blocked/failed:*Unexpected active patch*'
foreach($e in $baseline){Assert (Test-Path -LiteralPath $e.Path) 'Original changed despite pre-disable foreign conflict'}
$passed.Add('concurrent unknown helper blocks commit and unsafe recovery')
foreach($kind in @('foreign-copy','changed-own')){
 Setup ('rollback-'+$kind);Invoke-Installer Install | Out-Null
 if($kind -eq 'foreign-copy'){
  $dir=Join-Path $patches 'foreign';New-Item -ItemType Directory -Path $dir | Out-Null
  Copy-Item -LiteralPath (Join-Path $bundle ($ids.sdk+'.ips')) -Destination (Join-Path $dir ($ids.sdk+'.ips'))
 }else{[IO.File]::AppendAllText((Join-Path $patches ('RE4-CRM-P3R6\'+$ids.sdk+'.ips')),'changed')}
 $count=[MtpP3Fixture]::Renames
 Expect-Error {Invoke-Installer Rollback} '*Unexpected active patch*'
 Assert ([MtpP3Fixture]::Renames -eq $count) 'Unknown rollback conflict mutated device'
 foreach($e in $baseline){Assert (-not(Test-Path -LiteralPath $e.Path)) 'Restored baseline with conflicting active helper'}
 $passed.Add('rollback refuses '+$kind+' before mutation')
}
Setup 'interrupted-receipt';Invoke-Installer Install | Out-Null
$r=Latest;$r.State='activating';$r | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $receiptFile -Encoding UTF8
$saved=(Get-Content -LiteralPath (Join-Path $records 'latest-receipt.txt') -Raw)
Expect-Error {Invoke-Installer Install} 'Previous transaction is not restored*'
Assert ((Get-Content -LiteralPath (Join-Path $records 'latest-receipt.txt') -Raw) -ceq $saved) 'Interrupted receipt lost'
Invoke-Installer Rollback | Out-Null;Assert-Baseline;$passed.Add('receipt interrupted before final commit recovered')
Setup 'bad-payload'
[IO.File]::AppendAllText((Join-Path $bundle ($ids.main+'.ips')),'tampered')
Expect-Error {& $Installer -ValidateOnly -ManifestPath $manifest} 'Local payload identity mismatch*'
Assert ([MtpP3Fixture]::ComCalls -eq 0) 'Bad payload opened transport';$passed.Add('local hash/size fails before transport')
Setup 'inactive-case-collision'
$dir=Join-Path $patches 'RE4-CRM-P3R6';New-Item -ItemType Directory -Path $dir | Out-Null
$collision=Join-Path $dir ($ids.sdk.ToLowerInvariant()+'.IPS')
[IO.File]::WriteAllText($collision,'inactive unrelated content')
$collisionHash=(Get-FileHash -LiteralPath $collision -Algorithm SHA256).Hash
Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*destination collision*'
Assert ((Get-FileHash -LiteralPath $collision -Algorithm SHA256).Hash -ceq $collisionHash) 'Inactive case-collision file overwritten'
Assert ([MtpP3Fixture]::Renames -eq 0) 'Case collision changed active files'
Assert-Baseline;$passed.Add('inactive .IPS case variant blocks destination without overwrite')
Setup 'folder-case-reuse'
New-Item -ItemType Directory -Path (Join-Path $patches 're4-crm-p3r3') | Out-Null
Invoke-Installer Install | Out-Null;Assert-Install
Invoke-Installer Rollback | Out-Null;Assert-Baseline
$passed.Add('existing case-variant P3 folder reused and exactly rolled back')
Setup 'helper-disappears-before-main'
[MtpP3Fixture]::HideHelperPath=Join-Path $patches ('RE4-CRM-P3R6\'+$ids.sdk+'.ips')
[MtpP3Fixture]::HideHelperAtRename=6
Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*helper disappeared*'
Assert-Baseline
Assert (@([MtpP3Fixture]::Events | Where-Object {$_ -like ('rename|*|*\RE4-CRM-P3R6\'+$ids.main+'.ips')}).Count -eq 0) 'Main activated with missing helper'
$passed.Add('disappearing verified helper blocks main activation and baseline recovers')
foreach($hide in @($true,$false)){
 Setup ('duplicate-helpers-roundtrip-'+$hide) $hide;Add-DuplicateOldHelpers
 Invoke-Installer Install | Out-Null;Assert-Install
 Assert (@((Latest).Baseline).Count -eq 5) 'Did not record all five original active files'
 Assert ([MtpP3Fixture]::Renames -eq 9) 'Did not disable all old helper copies before activation'
 [MtpP3Fixture]::Hide=-not $hide
 Invoke-Installer Rollback | Out-Null;Assert-Baseline
 Invoke-Installer Rollback | Out-Null;Assert-Baseline
 $passed.Add('two copies each old helper exact roundtrip and idempotence '+$hide)
}
foreach($property in @('FailRename','FailAfterRename')){foreach($step in 1..9){
 Setup ('duplicate-helpers-'+$property+'-'+$step);Add-DuplicateOldHelpers;[MtpP3Fixture]::$property=$step
 Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*';Assert-Baseline
 Assert (@((Latest).Baseline).Count -eq 5) 'Duplicate-helper baseline lost during recovery'
 $passed.Add('duplicate old helpers '+$property+' at rename '+$step)
}}
foreach($step in 1..9){
 Setup ('duplicate-helpers-rollback-'+$step);Add-DuplicateOldHelpers;Invoke-Installer Install | Out-Null
 [MtpP3Fixture]::Renames=0;[MtpP3Fixture]::FailAfterRename=$step
 Expect-Error {Invoke-Installer Rollback} '*Injected post-rename interruption*'
 Invoke-Installer Rollback | Out-Null;Assert-Baseline
 $passed.Add('duplicate old helpers rollback retry step '+$step)
}
Setup 'mixed-new-old-helper-rejected'
$dir=Join-Path $patches 'mixed-helper';New-Item -ItemType Directory -Path $dir | Out-Null
Copy-Item -LiteralPath (Join-Path $bundle ($ids.sdk+'.ips')) -Destination (Join-Path $dir ($ids.sdk+'.ips'))
Expect-Error {Invoke-Installer Install} 'Multiple active patches for one module*'
Assert ([MtpP3Fixture]::Renames -eq 0 -and [MtpP3Fixture]::Uploads -eq 0) 'Mixed new/old helper mutated baseline'
$passed.Add('known new helper mixed with old helper remains forbidden')

foreach($shape in @('short-lowercase','full-lowercase')){
 Setup ('foreign-rtld-'+$shape)
 $dir=Join-Path $patches 'foreign';New-Item -ItemType Directory -Path $dir | Out-Null
 $stem=if($shape -eq 'short-lowercase'){$stems.rtld.ToLowerInvariant()}else{$ids.rtld.ToLowerInvariant()}
 [IO.File]::WriteAllText((Join-Path $dir ($stem+'.ips')),'foreign RTLD')
 Expect-Error {Invoke-Installer Install} 'Unreviewed active RE4 module patch*'
 Assert ([MtpP3Fixture]::Uploads -eq 0 -and [MtpP3Fixture]::Renames -eq 0) 'RTLD foreign alias mutated'
 $passed.Add('foreign RTLD '+$shape+' rejected before mutation')
}
Setup 'rtld-inactive-case-collision'
$dir=Join-Path $patches 'RE4-CRM-P3R6';New-Item -ItemType Directory -Path $dir | Out-Null
$collision=Join-Path $dir ($ids.rtld.ToLowerInvariant()+'.IPS');[IO.File]::WriteAllText($collision,'inactive RTLD')
$collisionHash=(Get-FileHash -LiteralPath $collision -Algorithm SHA256).Hash
Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*destination collision*'
Assert ((Get-FileHash -LiteralPath $collision -Algorithm SHA256).Hash -ceq $collisionHash) 'Inactive RTLD overwritten'
Assert ([MtpP3Fixture]::Renames -eq 0) 'RTLD case collision changed active files';Assert-Baseline
$passed.Add('inactive RTLD .IPS collision is preserved')
Setup 'rtld-disappears-before-main';Add-DuplicateOldHelpers
[MtpP3Fixture]::HideHelperPath=Join-Path $patches ('RE4-CRM-P3R6\'+$ids.rtld+'.ips')
[MtpP3Fixture]::HideHelperAtRename=8
Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*helper disappeared*'
Assert-Baseline
Assert (@([MtpP3Fixture]::Events | Where-Object {$_ -like ('rename|*|*\RE4-CRM-P3R6\'+$ids.main+'.ips')}).Count -eq 0) 'Main activated without RTLD'
$passed.Add('missing activated RTLD blocks main and restores five baseline files')
Setup 'rtld-concurrent-during-stage';Add-DuplicateOldHelpers
[MtpP3Fixture]::ForeignPath=Join-Path $patches ('foreign\'+$ids.rtld+'.ips');[MtpP3Fixture]::InjectAtUpload=4
Expect-Error {Invoke-Installer Install} '*Recovery blocked/failed:*Unexpected active patch*'
Assert ([MtpP3Fixture]::Renames -eq 0) 'Concurrent RTLD changed old active files'
foreach($e in $baseline){Assert (Test-Path -LiteralPath $e.Path) 'Concurrent RTLD lost baseline'}
$passed.Add('concurrent foreign RTLD blocks before disabling five baseline files')
foreach($kind in @('foreign-copy','changed-own')){
 Setup ('rtld-rollback-'+$kind);Add-DuplicateOldHelpers;Invoke-Installer Install | Out-Null
 if($kind -eq 'foreign-copy'){
  $dir=Join-Path $patches 'foreign';New-Item -ItemType Directory -Path $dir | Out-Null
  Copy-Item -LiteralPath (Join-Path $bundle ($ids.rtld+'.ips')) -Destination (Join-Path $dir ($ids.rtld+'.ips'))
 }else{[IO.File]::AppendAllText((Join-Path $patches ('RE4-CRM-P3R6\'+$ids.rtld+'.ips')),'changed')}
 $count=[MtpP3Fixture]::Renames;Expect-Error {Invoke-Installer Rollback} '*Unexpected active patch*'
 Assert ([MtpP3Fixture]::Renames -eq $count) 'RTLD rollback conflict caused mutation'
 foreach($e in $baseline){Assert (-not(Test-Path -LiteralPath $e.Path)) 'Original main restored with conflicting RTLD'}
 $passed.Add('rollback blocks '+$kind+' RTLD without mutation')
}
Setup 'foreign-rtld-manifest'
$m=Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
($m.modules | Where-Object {$_.name -eq 'rtld'}).module_id='0000000000000000000000000000000000000000000000000000000000000000'
$m | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifest -Encoding UTF8
Expect-Error {& $Installer -ValidateOnly -ManifestPath $manifest} 'Manifest has duplicate or wrong module identity'
Assert ([MtpP3Fixture]::ComCalls -eq 0) 'Wrong RTLD identity opened transport'
$passed.Add('wrong RTLD build ID rejected before transport')
Setup 'missing-rtld-local-payload'
Move-Item -LiteralPath (Join-Path $bundle ($ids.rtld+'.ips')) -Destination (Join-Path $bundle 'held-rtld-payload')
Expect-Error {& $Installer -ValidateOnly -ManifestPath $manifest} '*does not exist*'
Assert ([MtpP3Fixture]::ComCalls -eq 0) 'Missing RTLD payload opened transport'
$passed.Add('missing RTLD local payload rejected before transport')
Setup 'duplicate-rtld-receipt';Add-DuplicateOldHelpers;Invoke-Installer Install | Out-Null
$r=Latest;$r.Modules+=@($r.Modules | Where-Object {$_.Name -ceq 'rtld'})
$r | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $receiptFile -Encoding UTF8
$count=[MtpP3Fixture]::Renames;Expect-Error {Invoke-Installer Rollback} '*Receipt payload module count mismatch*'
Assert ([MtpP3Fixture]::Renames -eq $count) 'Duplicate RTLD receipt mutated files'
$passed.Add('duplicate RTLD receipt rejected before rollback mutation')
# A large history should cost no copies. Exercise exposed and hidden final
# extensions; lower-case, shortened and fully zero-padded active names remain visible.
foreach ($hide in @($true,$false)) {
    Setup ('fast-inventory-'+$hide) $hide
    Add-DuplicateOldHelpers
    $hist=Join-Path $patches 'historical'; New-Item -ItemType Directory -Path $hist | Out-Null
    foreach ($module in $ids.Keys) {
        foreach ($i in 1..12) {
            [IO.File]::WriteAllText((Join-Path $hist ('_disabled_CRM3R5_'+$i+'_'+$ids[$module]+'.ips')),'historical only')
        }
    }
    [MtpP3Fixture]::Events.Clear()
    $inv=(Invoke-Installer Status | Out-String) | ConvertFrom-Json
    $reads=@([MtpP3Fixture]::Events | Where-Object {$_ -like 'readback|*'})
    Assert ($reads.Count -eq 5 -and @($inv | Where-Object {$_.Active}).Count -eq 5) 'Fast status did not read exactly the five active files'
    Assert (@($reads | Where-Object {$_ -like '*_disabled_CRM3R5_*'}).Count -eq 0) 'Inactive history was read'
    $passed.Add('48 history files skipped; exactly 5 active reads, hidden='+$hide)
}
# Exercise Windows PowerShell 5.1 -File parameter defaults from another cwd.
Setup 'native-default-validate'
$copy=Join-Path $bundle 'manage-crm-p3.ps1';Copy-Item -LiteralPath $Installer -Destination $copy
foreach($explicit in @($false,$true)){
 Push-Location C:\
 try{
  $args=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$copy,'-ValidateOnly')
  if($explicit){$args+=@('-ManifestPath',$manifest)}
  $out=& "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" @args
  Assert ($LASTEXITCODE -eq 0) 'Native ValidateOnly failed'
  $v=($out|Out-String)|ConvertFrom-Json
  Assert ($v.Validated -and -not $v.TransportOpened -and @($v.Modules).Count -eq 4 -and $v.InventoryModuleIds.rtld -ceq $ids.rtld) 'Native validation missing RTLD'
 }finally{Pop-Location}
 $passed.Add('Windows PS5.1 -File ValidateOnly defaultmanifest='+(-not $explicit))
}

Assert ((Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash -ceq $sourceHash) 'Installer source modified by tests'
$result=[ordered]@{production_payload_bytes_tested=[bool]$production;source_manifest_sha256=$productionSHA;exact_production_manifest_tested=$false;real_com_calls=0;real_device_access=$false;test_sha256=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant();passed=$true;count=$passed.Count;tests=$passed;installer_sha256=$sourceHash.ToLowerInvariant();powershell_version=$PSVersionTable.PSVersion.ToString();fixture_root=$testRoot;tested_at=(Get-Date).ToString('o');limitations='Filesystem Shell test double; case-local manifests are explicitly test_fixture_only; payloads are production bytes iff production_payload_bytes_tested; not an exact production manifest; no real MTP/device/interrupt power-loss test'}
$result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-r6-results.json') -Encoding UTF8
$result | ConvertTo-Json -Depth 6
