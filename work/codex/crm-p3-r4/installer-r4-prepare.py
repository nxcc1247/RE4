"""Prepare owned R4 installer/tests; never touch release or device state."""
from pathlib import Path
import hashlib,json,difflib
O=Path(__file__).parent
P=Path(r'D:\RE4\work\codex\crm-p3-r3')
R3=Path(r'D:\RE4\mods\crm-p3-r3')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(R3/'manage-crm-p3.ps1')=='42a82287466c5cd09ff1bcdc1d4d453bf3d9d8ece0b276807e7925e7bc4284e1'
assert sha(R3/'manifest.json')=='8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544'
before=(R3/'manage-crm-p3.ps1').read_bytes()
after=before.replace(b'crm-p3-r3',b'crm-p3-r4').replace(b'P3R3',b'P3R4').replace(b'CRM3R3',b'CRM3R4')
assert after.startswith(b'\xef\xbb\xbf')
(O/'installer-r4-manage-candidate.ps1').write_bytes(after)
(O/'installer-r4-candidate.diff').write_text(''.join(difflib.unified_diff(before.decode('utf-8-sig').splitlines(True),after.decode('utf-8-sig').splitlines(True),fromfile='frozen-R3/manage-crm-p3.ps1',tofile='candidate-R4/manage-crm-p3.ps1')),encoding='utf-8')
def out(name,s):
    (O/name).write_text(s,encoding='utf-8-sig',newline='\r\n')
def r4(s):return s.replace('P3R3','P3R4').replace('CRM3R3','CRM3R4').replace('crm-p3-r3','crm-p3-r4').replace('installer-r3','installer-r4').replace('ir3-','ir4-')
t=r4((P/'installer-r3-tests.ps1').read_text(encoding='utf-8-sig'))
t=t.replace("param([string]$Installer='')","param([string]$Installer='', [string]$ProductionManifest='')")
t=t.replace("'installer-r4-manage.ps1'","'installer-r4-manage-candidate.ps1'")
t=t.replace("$sourceHash=(Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash", """$sourceHash=(Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash
$productionSHA=$null;$production=$null
if($ProductionManifest){
 $production=Get-Content -LiteralPath $ProductionManifest -Raw -Encoding UTF8 | ConvertFrom-Json
 Assert ($production.id -ceq 'RE4-CRM-P3R4' -and @($production.modules).Count -eq 4) 'Wrong production source identity'
 $productionSHA=(Get-FileHash -LiteralPath $ProductionManifest -Algorithm SHA256).Hash.ToLowerInvariant()
 foreach($entry in $production.modules){
  Assert ([IO.Path]::GetFileName($entry.patch_file) -ceq $entry.patch_file -and $entry.patch_file -notmatch '[\\\\/:]') 'Unsafe production leaf'
  $p=Join-Path (Split-Path $ProductionManifest) $entry.patch_file
  Assert ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $entry.patch_sha256 -and (Get-Item -LiteralPath $p).Length -eq $entry.patch_size) 'Production payload differs'
 }
}
""")
needle="  [IO.File]::WriteAllBytes($path,$bytes)\n  $entries +="
assert needle in t
t=t.replace(needle,"""  if($production){
   $e=@($production.modules | Where-Object {$_.name -ceq $name});Assert ($e.Count -eq 1) 'Missing production module'
   $bytes=[IO.File]::ReadAllBytes((Join-Path (Split-Path $ProductionManifest) $e[0].patch_file))
  }
  [IO.File]::WriteAllBytes($path,$bytes)
  $entries +=""")
t=t.replace("$result=[ordered]@{passed=$true;", "$result=[ordered]@{production_payload_bytes_tested=[bool]$production;source_manifest_sha256=$productionSHA;exact_production_manifest_tested=$false;real_com_calls=0;real_device_access=$false;test_sha256=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant();passed=$true;")
t=t.replace("synthetic valid fixture IPS hashes only, not a production manifest;", "case-local manifests are explicitly test_fixture_only; payloads are production bytes iff production_payload_bytes_tested; not an exact production manifest;")
out('installer-r4-tests.ps1',t)
u=(P/'installer-r3-upgrade-test.ps1').read_text(encoding='utf-8-sig')
u=u.replace('P3R3','P3R4').replace('P3R2','P3R3').replace('crm-p3-r3','crm-p3-r4').replace('crm-p3-r2','crm-p3-r3').replace('installer-r3','installer-r4').replace('i3u-','i4u-').replace('R3ProductionBytesTested','R4ProductionBytesTested')
u=u.replace("'installer-r4-manage.ps1'","'installer-r4-manage-candidate.ps1'")
u=u.replace(" [switch]$UseTestFixture"," [switch]$UseTestFixture,\n [switch]$AllowUnverifiedCopy,\n [string]$InstalledReceipt=''")
u=u.replace("$sourceFiles=[Collections.Generic.List[object]]::new()","$sourceFiles=[Collections.Generic.List[object]]::new()\n$script:manifestPrepared=$false\n$installedReceiptSHA=$null")
u=u.replace(" Assert ($m.id -ceq $ExpectedId -and $m.offline_verified -eq $true -and -not $m.test_fixture_only) ('Not a frozen production '+$Role+' manifest')", """ Assert ($m.id -ceq $ExpectedId -and -not $m.test_fixture_only) ('Not a production '+$Role+' source manifest')
 $prepare=($ExpectedId -ceq 'RE4-CRM-P3R4' -and $m.offline_verified -ne $true -and $AllowUnverifiedCopy)
 Assert ($m.offline_verified -eq $true -or $prepare) ('Not an offline-verified '+$Role+' manifest')""")
u=u.replace(" return Join-Path $Dest 'manifest.json'",""" if($prepare){
  $script:manifestPrepared=$true
  $m.offline_verified=$true
  $m | Add-Member -NotePropertyName test_fixture_only -NotePropertyValue $true -Force
  $m | Add-Member -NotePropertyName installer_test_only_preparation -NotePropertyValue 'Exact source IPS bytes; source manifest remains unverified and unchanged' -Force
  $m | ConvertTo-Json -Depth 60 | Set-Content -LiteralPath (Join-Path $Dest 'manifest.json') -Encoding UTF8
 }
 return Join-Path $Dest 'manifest.json'""")
# Reconstruct the current installed transaction with exact five disabled paths,
# real backup bytes, four production R3 files and a local copy of the receipt.
where="$cases=[Collections.Generic.List[object]]::new()"
inject=r"""function Seed-InstalledReceipt {
 $r=Get-Content -LiteralPath $InstalledReceipt -Raw -Encoding UTF8 | ConvertFrom-Json
 Assert ($r.SchemaVersion -eq 1 -and $r.Bundle -ceq 'RE4-CRM-P3R3' -and $r.State -ceq 'installed-and-readback-verified' -and @($r.Baseline).Count -eq 5 -and @($r.Modules).Count -eq 4) 'Installed receipt shape differs'
 Assert ($r.Id -ceq '346ca588b8554bafa1d45dfdd17ac059') 'Not the requested installed R3 transaction'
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
 $own=Join-Path $script:patches 'RE4-CRM-P3R3';New-Item -ItemType Directory -Path $own | Out-Null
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
if($InstalledReceipt){$installedReceiptSHA=(Snapshot-Identity $InstalledReceipt 'real-installed-R3-receipt-read-only').SHA256}
"""
assert where in u;u=u.replace(where,inject+'\n'+where)
u=u.replace(' Invoke-Version P3 Install;Assert-Installed P3;Assert-Repeated P3 Install', ' if($InstalledReceipt){Seed-InstalledReceipt}else{Invoke-Version P3 Install}\n Assert-Installed P3;Assert-Repeated P3 Install')
u=u.replace('TestFixtureOnly=[bool]$UseTestFixture;', 'TestFixtureOnly=([bool]$UseTestFixture -or $script:manifestPrepared);ExactProductionManifestTested=(-not $UseTestFixture -and -not $script:manifestPrepared);ManifestPreparationOnly=$script:manifestPrepared;InstalledReceiptSourceSHA256=$installedReceiptSHA;InstalledReceiptCloned=[bool]$InstalledReceipt;')
u=u.replace("'actual frozen P3R3 installer/manifest/payload snapshots'", "'actual frozen P3R3 installer/manifest/payload snapshots; optional real installed transaction cloned with verified backup bytes'")
out('installer-r4-upgrade-test.ps1',u)
p=r4((P/'installer-r3-preflight.ps1').read_text(encoding='utf-8-sig'))
out('installer-r4-preflight.ps1',p)
print(json.dumps({'candidate_sha256':sha(O/'installer-r4-manage-candidate.ps1'),'source_r3_sha256':sha(R3/'manage-crm-p3.ps1'),'source_only_identity_substitution':True},indent=2))
