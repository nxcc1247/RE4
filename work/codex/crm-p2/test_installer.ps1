param([string]$Installer='D:\RE4\mods\crm-p2\manage-crm.ps1')
$ErrorActionPreference='Stop'
$testRoot=Join-Path $PSScriptRoot ('installer-tests-'+[guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $testRoot | Out-Null
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Linq;
public static class MtpFixture {
 public static string Root;
 public static bool Hide=true;
 public static int Renames=0, FailRename=0;
 public static bool FailUpload=false;
 public static string Escape(string path) { return Path.GetFullPath(path); }
}
public class FakeItem {
 public string PathValue;
 public FakeItem(string p) {PathValue=p;}
 public bool IsFolder {get{return Directory.Exists(PathValue);}}
 public string Name {
  get {string n=Path.GetFileName(PathValue); return !IsFolder && MtpFixture.Hide && n.EndsWith(".ips") ? n.Substring(0,n.Length-4):n;}
  set {
   MtpFixture.Renames++;
   if(MtpFixture.FailRename==MtpFixture.Renames) throw new IOException("Injected rename failure");
   string n=value;
   if(MtpFixture.Hide && PathValue.EndsWith(".ips")) n+=".ips";
   string target=Path.Combine(Path.GetDirectoryName(PathValue),n);
   File.Move(PathValue,target); PathValue=target;
  }
 }
 public FakeFolder GetFolder {get{return new FakeFolder(PathValue);}}
}
public class FakeFolder {
 public string Root;
 public FakeFolder(string p) {Root=p;}
 public FakeItem[] Items() {return Directory.GetFileSystemEntries(Root).Select(x=>new FakeItem(x)).ToArray();}
 public FakeItem ParseName(string n) {return new FakeItem(Path.Combine(Root,n));}
 public void NewFolder(string n) {Directory.CreateDirectory(Path.Combine(Root,n));}
 public void CopyHere(FakeItem source,int flags) {
  if(MtpFixture.FailUpload && Root.StartsWith(MtpFixture.Root) && Path.GetFileName(source.PathValue).StartsWith("_staged")) {
   MtpFixture.FailUpload=false; throw new IOException("Injected upload failure");
  }
  File.Copy(source.PathValue,Path.Combine(Root,Path.GetFileName(source.PathValue)),false);
 }
}
public class FakeShell {
 public FakeFolder Namespace(object p) {
  if(p is int && (int)p==17)return new FakeFolder(MtpFixture.Root);
  return new FakeFolder(p.ToString());
 }
}
'@
# These two overrides are inherited by the invoked script. No Shell COM object
# can be created by this harness. Tests only rename/copy inside a unique fixture.
function New-Object {param([string]$ComObject) if($ComObject -cne 'Shell.Application'){throw 'Unexpected COM request'}; return [FakeShell]::new()}
function Start-Sleep {param([int]$Milliseconds)}
$build='82C2A04A21D3E0B850F273D4149C9003'
$patch=Join-Path (Split-Path $Installer) ($build+'.ips')
$gyro=(Get-ChildItem -LiteralPath 'D:\RE4\work\codex\mtp-c1-20261105\backup-0' -File).FullName
$c2='D:\RE4\work\codex\mtp-c2-20261105\deployed-readback\'+$build+'.ips'
$passed=[System.Collections.Generic.List[string]]::new()
function Assert($Condition,[string]$Message){if(-not $Condition){throw $Message}}
function Setup([string]$Name,[bool]$Hide=$true) {
    $script:case=Join-Path $testRoot $Name
    $script:device=Join-Path $script:case 'device'
    $script:records=Join-Path $script:case 'records'
    $script:patches=Join-Path $script:device 'Switch\1: SD Card\atmosphere\exefs_patches'
    # ':' is not a legal Windows filename; the actual display matcher needs only SD Card.
    $script:patches=Join-Path $script:device 'Switch\SD Card\atmosphere\exefs_patches'
    foreach($folder in @('re4motion','RE4-C2')){New-Item -ItemType Directory -Path (Join-Path $script:patches $folder) -Force | Out-Null}
    Copy-Item -LiteralPath $gyro -Destination (Join-Path $script:patches ('re4motion\'+$build+'.ips'))
    Copy-Item -LiteralPath $c2 -Destination (Join-Path $script:patches ('RE4-C2\'+$build+'.ips'))
    [MtpFixture]::Root=$script:device;[MtpFixture]::Hide=$Hide
    [MtpFixture]::Renames=0;[MtpFixture]::FailRename=0;[MtpFixture]::FailUpload=$false
}
function Invoke-Installer([string]$Action) { & $Installer -Action $Action -RecordRoot $script:records }
function Latest { $path=(Get-Content -LiteralPath (Join-Path $script:records 'latest-receipt.txt') -Raw).Trim(); return Get-Content -LiteralPath $path -Raw | ConvertFrom-Json }
function Expect-Error([scriptblock]$Run,[string]$Pattern) {
    $message=$null
    try { & $Run | Out-Null } catch { $message=$_.Exception.Message }
    Assert ($message -like $Pattern) ('Unexpected error: '+$message+'; expected '+$Pattern)
}
function Assert-Baseline {
    Assert (Test-Path -LiteralPath (Join-Path $script:patches ('re4motion\'+$build+'.ips'))) 'Gyro not restored'
    Assert (-not(Test-Path -LiteralPath (Join-Path $script:patches ('RE4-C2\'+$build+'.ips')))) 'C2 still active'
    Assert (-not(Test-Path -LiteralPath (Join-Path $script:patches ('RE4-CRM-P2\'+$build+'.ips')))) 'CRM still active'
    Assert ((Latest).State -eq 'baseline-restored') 'Receipt is not restored'
}
foreach($hide in @($true,$false)) {
    Setup ('roundtrip-'+$hide) $hide
    Invoke-Installer Install | Out-Null
    Assert ((Latest).State -eq 'installed-and-readback-verified') 'Install state wrong'
    Assert (-not(Test-Path -LiteralPath (Join-Path $script:patches ('re4motion\'+$build+'.ips')))) 'Gyro active alongside CRM'
    $before=(Get-Content -LiteralPath (Join-Path $script:records 'latest-receipt.txt') -Raw)
    Invoke-Installer Install | Out-Null
    Assert ($before -eq (Get-Content -LiteralPath (Join-Path $script:records 'latest-receipt.txt') -Raw)) 'Idempotent install replaced receipt'
    [MtpFixture]::Hide=-not $hide
    Invoke-Installer Rollback | Out-Null; Assert-Baseline
    Invoke-Installer Rollback | Out-Null; Assert-Baseline
    $passed.Add('install/idempotence/rollback twice with extension display toggled: '+$hide)
}
Setup 'failed-upload'; [MtpFixture]::FailUpload=$true
Expect-Error {Invoke-Installer Install} 'Install failed; baseline recovery verified:*'
Assert-Baseline;$passed.Add('staging upload failure restores baseline')
foreach($failure in @(1,2,3)) {
    Setup ('failed-rename-'+$failure);[MtpFixture]::FailRename=$failure
    Expect-Error {Invoke-Installer Install} 'Install failed; baseline recovery verified:*'
    Assert-Baseline;$passed.Add('rename failure recovery step '+$failure)
}
Setup 'same-folder'
Move-Item -LiteralPath (Join-Path $script:patches ('RE4-C2\'+$build+'.ips')) -Destination (Join-Path $script:patches ('re4motion\'+$build.PadRight(64,'0')+'.ips'))
Invoke-Installer Install | Out-Null
Assert ((Latest).Disabled.Count -eq 2) 'Full module-id patch not inventoried'
Invoke-Installer Rollback | Out-Null
Assert (-not(Test-Path -LiteralPath (Join-Path $script:patches ('re4motion\'+$build.PadRight(64,'0')+'.ips')))) 'Duplicate-name C2 still active'
$passed.Add('two valid module filenames in one folder')
Setup 'interrupted-receipt';Invoke-Installer Install | Out-Null
$saved=(Get-Content -LiteralPath (Join-Path $script:records 'latest-receipt.txt') -Raw)
$receiptFile=$saved.Trim();$r=Latest;$r.State='staged-and-verified';$r | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $receiptFile -Encoding UTF8
Move-Item -LiteralPath (Join-Path $script:patches ('RE4-CRM-P2\'+$build+'.ips')) -Destination (Join-Path $script:patches ('RE4-CRM-P2\manual-disabled-'+$build+'.ips'))
Expect-Error {Invoke-Installer Install} 'Previous transaction is not restored*'
Assert ($saved -eq (Get-Content -LiteralPath (Join-Path $script:records 'latest-receipt.txt') -Raw)) 'Interrupted receipt overwritten'
Invoke-Installer Rollback | Out-Null;Assert-Baseline;$passed.Add('interrupted receipt retained and recovered')
foreach($kind in @('CRM','unknown')) {
    Setup ('foreign-'+$kind);Invoke-Installer Install | Out-Null
    $foreign=Join-Path $script:patches 'other';New-Item -ItemType Directory -Path $foreign | Out-Null
    $foreignFile=Join-Path $foreign ($build+'.ips')
    if($kind -eq 'CRM'){Copy-Item -LiteralPath $patch -Destination $foreignFile}else{[System.IO.File]::WriteAllText($foreignFile,'unknown')}
    Expect-Error {Invoke-Installer Rollback} '*Another active patch remains*'
    Assert (-not(Test-Path -LiteralPath (Join-Path $script:patches ('re4motion\'+$build+'.ips')))) 'Restored gyro despite foreign conflict'
    $passed.Add('rollback blocks foreign active '+$kind)
}
Setup 'unknown-before-install'
[System.IO.File]::WriteAllText((Join-Path $script:patches ('RE4-C2\'+$build.PadRight(64,'0')+'.ips')),'unknown')
Expect-Error {Invoke-Installer Install} 'Unreviewed active RE4 patch*'
Assert ([MtpFixture]::Renames -eq 0) 'Unknown patch caused mutation'
$passed.Add('unknown active patch blocks install before any rename')
Setup 'upgrade-p1-to-p2'
$oldInstaller='D:\RE4\mods\crm-p1\manage-crm.ps1'
$oldRecords=Join-Path $script:case 'p1-records'
& $oldInstaller -Action Install -RecordRoot $oldRecords | Out-Null
Expect-Error {Invoke-Installer Install} 'Unreviewed active RE4 patch*'
& $oldInstaller -Action Rollback -RecordRoot $oldRecords | Out-Null
Invoke-Installer Install | Out-Null
Assert ((Latest).State -eq 'installed-and-readback-verified') 'P2 upgrade failed'
Assert (-not(Test-Path -LiteralPath (Join-Path $script:patches ('RE4-CRM-P1\'+$build+'.ips')))) 'P1 active alongside P2'
Assert (Test-Path -LiteralPath (Join-Path $script:patches ('RE4-CRM-P2\'+$build+'.ips'))) 'P2 missing after upgrade'
$oldReceipt=Get-Content -LiteralPath ((Get-Content -LiteralPath (Join-Path $oldRecords 'latest-receipt.txt') -Raw).Trim()) -Raw | ConvertFrom-Json
Assert ($oldReceipt.State -eq 'baseline-restored') 'P1 restoration record lost'
Invoke-Installer Rollback | Out-Null;Assert-Baseline
$passed.Add('P1 blocks direct P2 install; P1 rollback then P2 install/rollback preserves baseline and both receipts')
$result=[ordered]@{passed=$true;tests=$passed;tested_at=(Get-Date).ToString('o');installer_sha256=(Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLowerInvariant();fixture_root=$testRoot;limitations='Filesystem-backed Shell test double; no real MTP transport or hardware test'}
$result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-results.json') -Encoding UTF8
$result | ConvertTo-Json -Depth 5
