[CmdletBinding()]
param(
 [string]$PreviousInstaller='D:\RE4\work\codex\crm-p3-r5\manage-r5-active-files.ps1',
 [string]$PreviousManifest='D:\RE4\mods\crm-p3-r5\manifest.json',
 [string]$NextInstaller='',
 [string]$NextManifest='',
 [string]$FakeShellDonor='',
 [switch]$UseTestFixture,
 [switch]$AllowUnverifiedCopy,
 [string]$InstalledReceipt=''
)
$ErrorActionPreference='Stop'
if(-not $NextInstaller){$NextInstaller=Join-Path $PSScriptRoot 'manage-crm-p3.ps1'}
if(-not $FakeShellDonor){$FakeShellDonor=Join-Path $PSScriptRoot 'installer-r6-tests.ps1'}
if($UseTestFixture -and $NextManifest){throw 'Choose a real R6 manifest OR explicit test fixture mode'}
if(-not $UseTestFixture -and -not $NextManifest){throw 'Pass -NextManifest for frozen production bytes, or explicitly -UseTestFixture'}
$testRoot=Join-Path $PSScriptRoot ('u'+[guid]::NewGuid().ToString('N').Substring(0,5))
New-Item -ItemType Directory -Path $testRoot | Out-Null
$sourceFiles=[Collections.Generic.List[object]]::new()
$script:manifestPrepared=$false
$installedReceiptSHA=$null
function Snapshot-Identity([string]$Path,[string]$Role){
 $p=[IO.Path]::GetFullPath($Path);$f=Get-Item -LiteralPath $p
 $e=[pscustomobject]@{Role=$Role;Path=$p;Bytes=$f.Length;SHA256=(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()}
 $sourceFiles.Add($e);return $e
}
function Assert($Value,[string]$Message){if(-not $Value){throw $Message}}
function Assert-FixturePath([string]$Path){
 $p=[IO.Path]::GetFullPath($Path);$r=[IO.Path]::GetFullPath($testRoot)
 Assert ($p -ieq $r -or $p.StartsWith($r.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) ('Outside fixture: '+$p)
 return $p
}
function Copy-Snapshot([string]$Source,[string]$Dest,[string]$Role){
 $id=Snapshot-Identity $Source $Role;$null=Assert-FixturePath $Dest
 Copy-Item -LiteralPath $Source -Destination $Dest
 Assert ((Get-FileHash -LiteralPath $Dest -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $id.SHA256) ('Snapshot differs: '+$Role)
 return $id
}
$null=Snapshot-Identity $PSCommandPath 'upgrade-test-script'
$null=Snapshot-Identity $FakeShellDonor 'fake-shell-donor'
$testP3Installer=Join-Path $testRoot 'p3.ps1';$null=Copy-Snapshot $PreviousInstaller $testP3Installer 'frozen-P3R5-installer'
$testR1Installer=Join-Path $testRoot 'r1.ps1';$null=Copy-Snapshot $NextInstaller $testR1Installer 'P3R6-installer'
Assert ((Get-FileHash -LiteralPath $testP3Installer).Hash -ieq 'c1e40aa5af085125592f10e89f5ddb59ee6d28b22c09e0d925ec97e621419134') 'Wrong verified R5 active-only wrapper'
foreach($p in @('D:\RE4\mods\crm-p3-r5\manage-crm-p3.ps1',$testR1Installer)){
 $body=Get-Content -LiteralPath $p -Raw
 Assert ([regex]::Matches($body,'(?i)-ComObject').Count -eq 1) 'Unexpected transport construction count'
 Assert ($body -match '(?m)^\$shellMtp=New-Object -ComObject Shell\.Application\s*$') 'Transport construction differs from reviewed interception point'
 Assert ($body -notmatch 'GetTypeFromProgID|GetActiveObject|Activator\]') 'Unexpected direct COM constructor'
}
# Reuse ONLY the fake transport declaration, never execute the donor's test loop.
$donor=Get-Content -LiteralPath $FakeShellDonor -Raw
$match=[regex]::Match($donor,"(?s)Add-Type -TypeDefinition @'\r?\n(.*?)\r?\n'@")
Assert $match.Success 'Could not find fake transport declaration'
$csharp=$match.Groups[1].Value
foreach($pair in @(@('MtpP3Fixture','UpgradeP3Fixture'),@('P3FakeItem','UpgradeFakeItem'),@('P3FakeFolder','UpgradeFakeFolder'),@('P3FakeShell','UpgradeFakeShell'))){$csharp=$csharp.Replace($pair[0],$pair[1])}
$guard=@'
 public static string Workspace;
 public static int MixedChecks=0;
 public static void Guard(string p){
  string full=System.IO.Path.GetFullPath(p),root=System.IO.Path.GetFullPath(Workspace).TrimEnd('\\');
  if(!full.Equals(root,StringComparison.OrdinalIgnoreCase)&&!full.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))throw new IOException("Fake transport outside fixture: "+full);
 }
 public static void Audit(){
  MixedChecks++;if(String.IsNullOrEmpty(Root)||!Directory.Exists(Root))return;
  bool p3=false,r1=false;
  foreach(string p in Directory.GetFiles(Root,"*",SearchOption.AllDirectories)){
   if(!p.EndsWith(".ips",StringComparison.Ordinal))continue;
   string stem=System.IO.Path.GetFileNameWithoutExtension(p);
   if(stem.Length<2||stem.Length>64||stem.Length%2!=0||!stem.All(Uri.IsHexDigit))continue;
   string folder=System.IO.Path.GetFileName(System.IO.Path.GetDirectoryName(p));
   if(folder.Equals("RE4-CRM-P3R5",StringComparison.OrdinalIgnoreCase))p3=true;
   if(folder.Equals("RE4-CRM-P3R6",StringComparison.OrdinalIgnoreCase))r1=true;
  }
  if(p3&&r1)throw new IOException("P3R5 and P3R6 were active simultaneously");
 }
'@
# Single-quoted PS here-string preserves C# slash escapes literally.
$csharp=$csharp.Replace('public static class UpgradeP3Fixture {','public static class UpgradeP3Fixture {'+[Environment]::NewLine+$guard)
$csharp=$csharp.Replace('public UpgradeFakeItem(string p){PathValue=p;}','public UpgradeFakeItem(string p){UpgradeP3Fixture.Guard(p);PathValue=p;}')
$csharp=$csharp.Replace('public UpgradeFakeFolder(string p){Root=p;}','public UpgradeFakeFolder(string p){UpgradeP3Fixture.Guard(p);Root=p;}')
$csharp=$csharp.Replace('File.Move(PathValue,dest);PathValue=dest;','UpgradeP3Fixture.Guard(dest);File.Move(PathValue,dest);PathValue=dest;UpgradeP3Fixture.Audit();')
$csharp=$csharp.Replace('public void NewFolder(string n){Directory.CreateDirectory(Path.Combine(Root,n));}','public void NewFolder(string n){string p=Path.Combine(Root,n);UpgradeP3Fixture.Guard(p);Directory.CreateDirectory(p);}')
$csharp=$csharp.Replace('File.Copy(source.PathValue,dest,false);','UpgradeP3Fixture.Guard(dest);File.Copy(source.PathValue,dest,false);if(upload)UpgradeP3Fixture.Audit();')
Assert ($csharp -match 'UpgradeP3Fixture.Guard\(dest\)') 'Guard injection failed'
[IO.File]::WriteAllText((Join-Path $testRoot 'fake-shell.cs'),$csharp)
$savedTemp=$env:TEMP;$savedTmp=$env:TMP
$tempDir=Join-Path $testRoot 'tmp';New-Item -ItemType Directory -Path $tempDir | Out-Null
try{$env:TEMP=$tempDir;$env:TMP=$tempDir;Add-Type -TypeDefinition $csharp}finally{$env:TEMP=$savedTemp;$env:TMP=$savedTmp}
[UpgradeP3Fixture]::Workspace=$testRoot
# There is no real Shell COM creation. Both exact installer snapshots call this.
function New-Object{param([string]$ComObject)if($ComObject -cne 'Shell.Application'){throw 'Unexpected COM request'};[UpgradeP3Fixture]::ComCalls++;return [UpgradeFakeShell]::new()}
function Start-Sleep{param([int]$Milliseconds)}
$ids=[ordered]@{main='82C2A04A21D3E0B850F273D4149C900300000000000000000000000000000000';sdk='F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C000000000000000000000000';subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000';rtld='E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000'}
$stems=@{main='82C2A04A21D3E0B850F273D4149C9003';sdk='F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C';subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF'}
function Copy-Bundle([string]$ManifestPath,[string]$Dest,[string]$Role,[string]$ExpectedId){
 New-Item -ItemType Directory -Path $Dest | Out-Null
 $m=Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
 Assert ($m.id -ceq $ExpectedId -and -not $m.test_fixture_only) ('Not a production '+$Role+' source manifest')
 $prepare=($ExpectedId -ceq 'RE4-CRM-P3R6' -and $m.offline_verified -ne $true -and $AllowUnverifiedCopy)
 Assert ($m.offline_verified -eq $true -or $prepare) ('Not an offline-verified '+$Role+' manifest')
 $null=Copy-Snapshot $ManifestPath (Join-Path $Dest 'manifest.json') ($Role+'-manifest')
 foreach($e in @($m.modules)){
  Assert ($e.patch_file -and [IO.Path]::GetFileName($e.patch_file) -ceq $e.patch_file -and $e.patch_file -notmatch '[\\/:]') 'Unsafe bundle leaf'
  $null=Copy-Snapshot (Join-Path (Split-Path $ManifestPath) $e.patch_file) (Join-Path $Dest $e.patch_file) ($Role+'-payload-'+$e.name)
 }
 if($prepare){
  $script:manifestPrepared=$true
  $m.offline_verified=$true
  $m | Add-Member -NotePropertyName test_fixture_only -NotePropertyValue $true -Force
  $m | Add-Member -NotePropertyName installer_test_only_preparation -NotePropertyValue 'Exact source IPS bytes; source manifest remains unverified and unchanged' -Force
  $m | ConvertTo-Json -Depth 60 | Set-Content -LiteralPath (Join-Path $Dest 'manifest.json') -Encoding UTF8
 }
 return Join-Path $Dest 'manifest.json'
}
$testP3Manifest=Copy-Bundle $PreviousManifest (Join-Path $testRoot 'b3') 'frozen-P3R5' 'RE4-CRM-P3R5'
if($UseTestFixture){
 $b1=Join-Path $testRoot 'b1';New-Item -ItemType Directory -Path $b1 | Out-Null;$entries=@()
 foreach($name in $ids.Keys){
  $file=$ids[$name]+'.ips';$path=Join-Path $b1 $file
  $data=[Text.Encoding]::ASCII.GetBytes('TEST-ONLY-UPGRADE-P3R6-'+$name)
  [byte[]]$bytes=[Text.Encoding]::ASCII.GetBytes('IPS32')+[byte[]]@(0,0,1,16,0,$data.Length)+$data+[Text.Encoding]::ASCII.GetBytes('EEOF')
  [IO.File]::WriteAllBytes($path,$bytes)
  $entries += [pscustomobject]@{name=$name;module_id=$ids[$name];patch_file=$file;patch_size=$bytes.Length;patch_sha256=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
 }
 $testR1Manifest=Join-Path $b1 'manifest.json'
 [ordered]@{schema_version=1;id='RE4-CRM-P3R6';title_id='010099A00BC1E000';offline_verified=$true;test_fixture_only=$true;modules=$entries} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $testR1Manifest -Encoding UTF8
 $null=Snapshot-Identity $testR1Manifest 'SYNTHETIC-P3R6-manifest-NOT-production'
 foreach($e in $entries){$null=Snapshot-Identity (Join-Path $b1 $e.patch_file) ('SYNTHETIC-P3R6-'+$e.name)}
}else{$testR1Manifest=Copy-Bundle $NextManifest (Join-Path $testRoot 'b1') 'frozen-P3R6' 'RE4-CRM-P3R6'}
$bundleP3=Get-Content -LiteralPath $testP3Manifest -Raw | ConvertFrom-Json
$bundleR1=Get-Content -LiteralPath $testR1Manifest -Raw | ConvertFrom-Json
$old=@{main='D:\RE4\mods\crm-p2\82C2A04A21D3E0B850F273D4149C9003.ips'}
foreach($name in @('sdk','subsdk0')){$old[$name]=(Get-ChildItem -LiteralPath 'D:\RE4\ref\gyro_user' -Recurse -File -Filter ($stems[$name]+'.ips') | Select-Object -First 1).FullName;Assert ([bool]$old[$name]) 'Missing reviewed original helper'}
foreach($name in $old.Keys){$null=Snapshot-Identity $old[$name] ('original-baseline-'+$name)}
function Active-Files{
 $out=@()
 foreach($f in @(Get-ChildItem -LiteralPath $script:patches -Recurse -File)){
  if([IO.Path]::GetExtension($f.Name) -cne '.ips'){continue}
  $stem=[IO.Path]::GetFileNameWithoutExtension($f.Name)
  if($stem -notmatch '^[0-9A-Fa-f]{2,64}$' -or $stem.Length%2){continue}
  foreach($name in $ids.Keys){if($stem.PadRight(64,'0') -ieq $ids[$name]){$out += [pscustomobject]@{Module=$name;Path=$f.FullName;Name=$f.Name;Folder=$f.Directory.Name;SHA256=(Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()};break}}
 }
 return $out
}
function Latest([string]$Version){
 $root=if($Version -ceq 'P3'){$script:p3Records}else{$script:r1Records}
 $path=(Get-Content -LiteralPath (Join-Path $root 'latest-receipt.txt') -Raw).Trim();$null=Assert-FixturePath $path
 return Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
}
function Invoke-Version([string]$Version,[string]$Action){
 if($Version -ceq 'P3'){& $testP3Installer -Action $Action -ManifestPath $testP3Manifest -RecordRoot $script:p3Records | Out-Null}
 else{& $testR1Installer -Action $Action -ManifestPath $testR1Manifest -RecordRoot $script:r1Records | Out-Null}
 [UpgradeP3Fixture]::Audit()
}
function Assert-OriginalFive([string]$Version){
 $active=@(Active-Files);Assert ($active.Count -eq 5) 'Restored active set is not exactly five files'
 foreach($e in $script:baseline){
  $matches=@($active | Where-Object {$_.Path -ceq $e.Path -and $_.SHA256 -ceq $e.SHA256})
  Assert ($matches.Count -eq 1) ('Original path/name/hash not restored: '+$e.Path)
 }
 $r=Latest $Version;Assert ($r.State -ceq 'baseline-restored' -and @($r.Baseline).Count -eq 5) 'Wrong restored receipt'
}
function Assert-Installed([string]$Version){
 $folder=if($Version -ceq 'P3'){'RE4-CRM-P3R5'}else{'RE4-CRM-P3R6'}
 $m=if($Version -ceq 'P3'){$bundleP3}else{$bundleR1}
 $active=@(Active-Files);Assert ($active.Count -eq @($m.modules).Count) ('Installed '+$Version+' has extra/missing active module')
 foreach($e in $m.modules){Assert (@($active | Where-Object {$_.Folder -ceq $folder -and $_.Name -ceq $e.patch_file -and $_.SHA256 -ceq $e.patch_sha256}).Count -eq 1) ('Wrong active '+$Version+' '+$e.name)}
 $r=Latest $Version;Assert ($r.State -ceq 'installed-and-readback-verified' -and @($r.Baseline).Count -eq 5) 'Wrong installed receipt'
}
function Receipt-Hash([string]$Version){
 $root=if($Version -ceq 'P3'){$script:p3Records}else{$script:r1Records}
 $latest=Join-Path $root 'latest-receipt.txt';$path=(Get-Content -LiteralPath $latest -Raw).Trim()
 return (Get-FileHash -LiteralPath $latest -Algorithm SHA256).Hash+'/'+(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}
function Assert-Repeated([string]$Version,[string]$Action){
 $before=Receipt-Hash $Version;$beforeReceipt=Latest $Version;$renames=[UpgradeP3Fixture]::Renames;$uploads=[UpgradeP3Fixture]::Uploads
 Invoke-Version $Version $Action
 Assert ([UpgradeP3Fixture]::Renames -eq $renames -and [UpgradeP3Fixture]::Uploads -eq $uploads) 'Repeated operation mutated device'
 $afterReceipt=Latest $Version
 Assert ($afterReceipt.Id -ceq $beforeReceipt.Id -and $afterReceipt.Bundle -ceq $beforeReceipt.Bundle -and $afterReceipt.ManifestSHA256 -ceq $beforeReceipt.ManifestSHA256) 'Repeated operation replaced receipt identity'
 Assert (($afterReceipt.Baseline | ConvertTo-Json -Depth 10 -Compress) -ceq ($beforeReceipt.Baseline | ConvertTo-Json -Depth 10 -Compress)) 'Repeated operation changed baseline receipt'
 Assert (($afterReceipt.Modules | ConvertTo-Json -Depth 10 -Compress) -ceq ($beforeReceipt.Modules | ConvertTo-Json -Depth 10 -Compress)) 'Repeated operation changed payload receipt'
 # Rollback legitimately refreshes RestoredAt after a fresh readback; Install
 # returns the existing completed receipt without writing it.
 if($Action -ceq 'Install'){Assert ((Receipt-Hash $Version) -ceq $before) 'Repeated Install changed receipt'}
}
function Seed-InstalledReceipt {
 $r=Get-Content -LiteralPath $InstalledReceipt -Raw -Encoding UTF8 | ConvertFrom-Json
 Assert ($r.SchemaVersion -eq 1 -and $r.Bundle -ceq 'RE4-CRM-P3R5' -and $r.State -ceq 'installed-and-readback-verified' -and @($r.Baseline).Count -eq 5 -and @($r.Modules).Count -eq 4) 'Installed receipt shape differs'
 Assert ($r.Id -ceq '83e088d3c04543108a859cb696b1b772') 'Not the requested installed R5 transaction'
 Assert ($r.ManifestSHA256 -ceq (Get-FileHash -LiteralPath $PreviousManifest -Algorithm SHA256).Hash.ToLowerInvariant()) 'Installed manifest identity differs'
 $localDir=Join-Path $script:p3Records 'cloned';New-Item -ItemType Directory -Path $localDir -Force | Out-Null
 $n=0
 foreach($e in @($r.Baseline)){
  foreach($leaf in @($e.Folder,$e.ActualName,$e.DisabledName)){Assert ([IO.Path]::GetFileName($leaf) -ceq $leaf -and $leaf -notmatch '[\\/:]') 'Unsafe receipt leaf'}
  $source=Snapshot-Identity $e.Backup ('installed-baseline-'+$n)
  Assert ($source.SHA256 -ceq $e.SHA256 -and $source.Bytes -eq $e.Bytes) 'Installed backup differs'
  $on=Join-Path (Join-Path $script:patches $e.Folder) $e.ActualName
  $off=Join-Path (Split-Path $on) $e.DisabledName
  $null=Assert-FixturePath $off
  Assert ((Get-FileHash -LiteralPath $on -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $e.SHA256) 'Fixture baseline differs from real receipt'
  Move-Item -LiteralPath $on -Destination $off
  $backup=Join-Path $localDir ('backup-'+$n+'.bin');Copy-Item -LiteralPath $e.Backup -Destination $backup
  $e.Backup=$backup;$n++
 }
 $own=Join-Path $script:patches 'RE4-CRM-P3R5';New-Item -ItemType Directory -Path $own | Out-Null
 foreach($entry in @($r.Modules)){
  $m=@($bundleP3.modules | Where-Object {$_.name -ceq $entry.Name})
  Assert ($m.Count -eq 1 -and $entry.File -ceq $m[0].patch_file -and $entry.SHA256 -ceq $m[0].patch_sha256 -and $entry.Bytes -eq $m[0].patch_size -and $entry.Activated -and $entry.Staged) 'Installed module differs from frozen release'
  Copy-Item -LiteralPath (Join-Path (Split-Path $testP3Manifest) $entry.File) -Destination (Join-Path $own $entry.File)
 }
 $receipt=Join-Path $localDir 'receipt.json'
 $r | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $receipt -Encoding UTF8
 [IO.File]::WriteAllText((Join-Path $script:p3Records 'latest-receipt.txt'),$receipt,[Text.UTF8Encoding]::new($false))
 [UpgradeP3Fixture]::Audit()
}
if($InstalledReceipt){$installedReceiptSHA=(Snapshot-Identity $InstalledReceipt 'real-installed-R5-receipt-read-only').SHA256}

$cases=[Collections.Generic.List[object]]::new()
foreach($hide in @($true,$false)){
 $caseRoot=Join-Path $testRoot $(if($hide){'h1'}else{'h0'});$script:device=Join-Path $caseRoot 'd'
 $script:patches=Join-Path $script:device 'Switch\SD Card\atmosphere\exefs_patches'
 $script:p3Records=Join-Path $caseRoot 'r3';$script:r1Records=Join-Path $caseRoot 'r1';$script:baseline=@()
 foreach($folder in @('RE4-CRM-P2','re4motion','_off_re4motion')){
  $dir=Join-Path $script:patches $folder;New-Item -ItemType Directory -Path $dir -Force | Out-Null
  $names=if($folder -ceq 'RE4-CRM-P2'){@('main')}else{@('sdk','subsdk0')}
  foreach($name in $names){$path=Join-Path $dir ($stems[$name]+'.ips');Copy-Item -LiteralPath $old[$name] -Destination $path;$script:baseline += [pscustomobject]@{Module=$name;Path=$path;SHA256=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}}
 }
 [UpgradeP3Fixture]::Root=$script:device;[UpgradeP3Fixture]::Hide=$hide
 [UpgradeP3Fixture]::Renames=0;[UpgradeP3Fixture]::Uploads=0;[UpgradeP3Fixture]::ComCalls=0;[UpgradeP3Fixture]::MixedChecks=0;[UpgradeP3Fixture]::Events.Clear()
 & $testP3Installer -ValidateOnly -ManifestPath $testP3Manifest | Out-Null
 & $testR1Installer -ValidateOnly -ManifestPath $testR1Manifest | Out-Null
 Assert ([UpgradeP3Fixture]::ComCalls -eq 0) 'ValidateOnly opened transport'
 if($InstalledReceipt){Seed-InstalledReceipt}else{Invoke-Version P3 Install}
 Assert-Installed P3;Assert-Repeated P3 Install
 $directErrors=@()
 foreach($display in @($hide,(-not $hide))){
  [UpgradeP3Fixture]::Hide=$display;$renames=[UpgradeP3Fixture]::Renames;$uploads=[UpgradeP3Fixture]::Uploads;$saved=Receipt-Hash P3;$errorMessage=$null
  try{Invoke-Version R1 Install}catch{$errorMessage=$_.Exception.Message}
  Assert ($errorMessage -like 'Unreviewed active RE4 module patch*') ('Direct upgrade not rejected at preflight: '+$errorMessage)
  Assert ([UpgradeP3Fixture]::Renames -eq $renames -and [UpgradeP3Fixture]::Uploads -eq $uploads) 'Rejected direct upgrade mutated device'
  Assert (-not(Test-Path -LiteralPath (Join-Path $script:r1Records 'latest-receipt.txt'))) 'Rejected direct upgrade created a transaction receipt'
  Assert ((Receipt-Hash P3) -ceq $saved) 'Rejected direct upgrade changed P3 receipt';Assert-Installed P3
  $directErrors += [pscustomobject]@{HiddenExtensions=$display;Message=$errorMessage;DeviceMutations=0}
 }
 [UpgradeP3Fixture]::Hide=-not $hide
 Invoke-Version P3 Rollback;Assert-OriginalFive P3;Assert-Repeated P3 Rollback;Assert-OriginalFive P3
 $p3RollbackReadbacks=@([UpgradeP3Fixture]::Events | Where-Object {$_ -like 'readback|*'}).Count
 Invoke-Version R1 Install;Assert-Installed R1;Assert-Repeated R1 Install
 [UpgradeP3Fixture]::Hide=$hide
 Invoke-Version R1 Rollback;Assert-OriginalFive R1;Assert-Repeated R1 Rollback;Assert-OriginalFive R1
 $events=@([UpgradeP3Fixture]::Events);$eventFile=Join-Path $caseRoot 'events.json';$events | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $eventFile -Encoding UTF8
 $cases.Add([pscustomobject]@{InitialHiddenExtensions=$hide;Passed=$true;Baseline=$script:baseline;FinalActive=@(Active-Files);P3Receipt=(Latest P3);R1Receipt=(Latest R1);DirectUpgradeRejections=$directErrors;Renames=[UpgradeP3Fixture]::Renames;Uploads=[UpgradeP3Fixture]::Uploads;FakeShellCalls=[UpgradeP3Fixture]::ComCalls;VersionOverlapChecks=[UpgradeP3Fixture]::MixedChecks;ReadbacksBeforeR1Install=$p3RollbackReadbacks;TotalReadbacks=@($events | Where-Object {$_ -like 'readback|*'}).Count;Events=$eventFile})
}
foreach($id in $sourceFiles){Assert ((Get-FileHash -LiteralPath $id.Path -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $id.SHA256) ('Source changed during test: '+$id.Role)}
$report=[ordered]@{schema_version=1;Passed=$true;FixtureRoot=$testRoot;R6ProductionBytesTested=(-not $UseTestFixture);TestFixtureOnly=([bool]$UseTestFixture -or $script:manifestPrepared);ExactProductionManifestTested=(-not $UseTestFixture -and -not $script:manifestPrepared);ManifestPreparationOnly=$script:manifestPrepared;InstalledReceiptSourceSHA256=$installedReceiptSHA;InstalledReceiptCloned=[bool]$InstalledReceipt;RealCOMCalls=0;RealDeviceAccess=$false;PowerShellVersion=$PSVersionTable.PSVersion.ToString();SourceIdentities=@($sourceFiles.ToArray());FakeShellSourceSHA256=(Get-FileHash -LiteralPath (Join-Path $testRoot 'fake-shell.cs') -Algorithm SHA256).Hash.ToLowerInvariant();Cases=@($cases.ToArray());Assertions=@('actual frozen P3R5 installer/manifest/payload snapshots; optional real installed transaction cloned with verified backup bytes','P2 plus two copies each original SDK/subSDK baseline','P3R5 install and idempotent repeat','R6 direct install on P3R5 rejects preflight without device mutation in both display behaviors','P3R5 rollback readback and idempotent repeat restore five original paths/names/hashes','P3R6 install and idempotent repeat','P3R6 rollback readback and idempotent repeat restore five original paths/names/hashes','P3R5 and P3R6 never simultaneously active after any fake device mutation','production source files unchanged')}
$reportPath=Join-Path $testRoot 'upgrade-report.json';$report | ConvertTo-Json -Depth 18 | Set-Content -LiteralPath $reportPath -Encoding UTF8
Copy-Item -LiteralPath $reportPath -Destination (Join-Path $PSScriptRoot 'installer-r6-upgrade-results.json') -Force
[pscustomobject]@{Passed=$true;R6ProductionBytesTested=(-not $UseTestFixture);Cases=$cases.Count;DirectUpgradeRejections=4;Report=$reportPath} | ConvertTo-Json
