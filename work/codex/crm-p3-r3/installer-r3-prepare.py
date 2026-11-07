"""Create isolated four-module installer/tests from copied R2 sources."""
from pathlib import Path
import hashlib,json
O=Path(__file__).parent
OLD=O.parent/'crm-p3-r2'
RTLD='E701850BDB94823AFB3C0F133137832BF0E8D666000000000000000000000000'
def replace(s,a,b):
 assert a in s,a
 return s.replace(a,b)
assert hashlib.sha256((OLD/'manage-crm-p3.ps1').read_bytes()).hexdigest()=='f8c41d02238b9ed786945ef8e65bbf36a15f896b934df882164387ff3900c2bf'
source=(OLD/'manage-crm-p3.ps1').read_text(encoding='utf-8-sig')
s=source.replace('crm-p3-r2','crm-p3-r3').replace('CRM-P3R2','CRM-P3R3').replace('CRM3R2','CRM3R3')
s=replace(s,"    subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000'","    subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000'\n    rtld='"+RTLD+"'")
s=replace(s,"$activationOrder=@('sdk','subsdk0','main')","$activationOrder=@('rtld','sdk','subsdk0','main')")
s=replace(s,"$disableOrder=@('main','subsdk0','sdk')","$disableOrder=@('main','subsdk0','sdk','rtld')")
s=replace(s,"if ($modules.Count -lt 1 -or $modules.Count -gt 3 -or @($modules | Where-Object {$_.name -ceq 'main'}).Count -ne 1) { throw 'Manifest requires exactly one main and at most two helper modules' }","if ($modules.Count -ne 4) { throw 'Manifest requires exactly main, sdk, subsdk0 and rtld modules' }")
s=replace(s,"$m.name -cnotin @('main','sdk','subsdk0')","$m.name -cnotin @('main','sdk','subsdk0','rtld')")
s=replace(s,"foreach($helper in @('sdk','subsdk0'))","foreach($helper in @('sdk','subsdk0','rtld'))")
s=s.replace('same three identities','same four identities').replace('across three module identities','across four module identities')
# Make identical-copy exception explicitly legacy SDK/subSDK only; RTLD may never
# acquire duplicate authorization through absence of an oldHelperHashes entry.
s=replace(s,"if($name -ceq 'main' -or @($group", "if($name -cnotin @('sdk','subsdk0') -or @($group")
(O/'installer-r3-manage.ps1').write_text(s,encoding='utf-8-sig')

t=(OLD/'test_installer_p3.ps1').read_text(encoding='utf-8-sig')
t=t.replace("'manage-crm-p3.ps1'","'installer-r3-manage.ps1'").replace("'itp3-'","'ir3-'").replace('CRM-P3R2','CRM-P3R3')
t=replace(t,"subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000'}","subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000';rtld='"+RTLD+"'}")
t=replace(t,"subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF'}","subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF';rtld='"+RTLD.rstrip('0')+"'}")
t=replace(t,"[string[]]$NewModules=@('main','sdk','subsdk0')","[string[]]$NewModules=@('main','sdk','subsdk0','rtld')")
t=replace(t," foreach($name in $ids.Keys){\n  $folder=", " foreach($name in @('main','sdk','subsdk0')){\n  $folder=")
t=t.replace('TEST-ONLY-P3-','TEST-ONLY-P3R3-')
t=replace(t,"Assert ($renames.Count -eq 6)","Assert ($renames.Count -eq 7)")
t=replace(t,"Assert ($renames[3] -like ('*|*\\'+$ids.sdk+'.ips')) 'SDK not activated first'", "Assert ($renames[3] -like ('*|*\\'+$ids.rtld+'.ips')) 'RTLD not activated first'\n Assert ($renames[4] -like ('*|*\\'+$ids.sdk+'.ips')) 'SDK not activated after RTLD'")
t=replace(t,"$renames[4] -like ('*|*\\'+$ids.subsdk0", "$renames[5] -like ('*|*\\'+$ids.subsdk0")
t=replace(t,"$renames[5] -like ('*|*\\'+$ids.main", "$renames[6] -like ('*|*\\'+$ids.main")
t=replace(t,".Count -eq 3) 'Conflicts disabled before all staging'", ".Count -eq 4) 'Conflicts disabled before all staging'")
t=t.replace('foreach($step in 1..3)','foreach($step in 1..4)').replace('foreach($step in 1..6)','foreach($step in 1..7)')
t=t.replace("Setup 'complete-old-gyro' $true @('main','sdk','subsdk0') $true", "Setup 'complete-old-gyro' $true @('main','sdk','subsdk0','rtld') $true")
start=t.index("Setup 'main-only-new'");end=t.index("Setup 'foreign-helper-during-stage'",start)
t=t[:start]+'''foreach($missing in $ids.Keys){
 Setup ('missing-manifest-module-'+$missing) $true @($ids.Keys | Where-Object {$_ -cne $missing})
 Expect-Error {& $Installer -ValidateOnly -ManifestPath $manifest} 'Manifest requires exactly*'
 Assert ([MtpP3Fixture]::ComCalls -eq 0) 'Missing module opened transport'
 $passed.Add('missing manifest '+$missing+' rejected before transport')
}
'''+t[end:]
t=t.replace("'re4-crm-p3'","'re4-crm-p3r3'")
t=replace(t,'[MtpP3Fixture]::HideHelperAtRename=5','[MtpP3Fixture]::HideHelperAtRename=6')
t=replace(t,'[MtpP3Fixture]::Renames -eq 8','[MtpP3Fixture]::Renames -eq 9')
t=t.replace('foreach($step in 1..8)','foreach($step in 1..9)')
t=t.replace("'installer-p3-results.json'","'installer-r3-results.json'")
# Every extra RTLD case uses the same test-only complete IPS32 record payload.
marker="Assert ((Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash -ceq $sourceHash)"
extra=r'''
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
$dir=Join-Path $patches 'RE4-CRM-P3R3';New-Item -ItemType Directory -Path $dir | Out-Null
$collision=Join-Path $dir ($ids.rtld.ToLowerInvariant()+'.IPS');[IO.File]::WriteAllText($collision,'inactive RTLD')
$collisionHash=(Get-FileHash -LiteralPath $collision -Algorithm SHA256).Hash
Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*destination collision*'
Assert ((Get-FileHash -LiteralPath $collision -Algorithm SHA256).Hash -ceq $collisionHash) 'Inactive RTLD overwritten'
Assert ([MtpP3Fixture]::Renames -eq 0) 'RTLD case collision changed active files';Assert-Baseline
$passed.Add('inactive RTLD .IPS collision is preserved')
Setup 'rtld-disappears-before-main';Add-DuplicateOldHelpers
[MtpP3Fixture]::HideHelperPath=Join-Path $patches ('RE4-CRM-P3R3\'+$ids.rtld+'.ips')
[MtpP3Fixture]::HideHelperAtRename=8
Expect-Error {Invoke-Installer Install} 'Install failed; exact baseline recovery verified:*helper disappeared*'
Assert-Baseline
Assert (@([MtpP3Fixture]::Events | Where-Object {$_ -like ('rename|*|*\RE4-CRM-P3R3\'+$ids.main+'.ips')}).Count -eq 0) 'Main activated without RTLD'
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
 }else{[IO.File]::AppendAllText((Join-Path $patches ('RE4-CRM-P3R3\'+$ids.rtld+'.ips')),'changed')}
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
'''
t=replace(t,marker,extra+'\n'+marker)
(O/'installer-r3-tests.ps1').write_text(t,encoding='utf-8-sig')
u=(OLD/'test_upgrade_r1_r2.ps1').read_text(encoding='utf-8-sig')
u=u.replace('crm-p3-r2','__NEXT_PATH__').replace('crm-p3-r1','crm-p3-r2').replace('__NEXT_PATH__','crm-p3-r3')
u=u.replace('P3R2','__NEXT_NAME__').replace('P3R1','P3R2').replace('__NEXT_NAME__','P3R3')
u=u.replace("'manage-crm-p3.ps1'","'installer-r3-manage.ps1'")
u=u.replace("'test_installer_p3.ps1'","'installer-r3-tests.ps1'")
u=u.replace('real R2 manifest','real R3 manifest').replace('R2ProductionBytesTested','R3ProductionBytesTested')
u=u.replace('R2 direct install on P3R2','R3 direct install on P3R2')
u=u.replace("'upgrade-r1-r2-results.json'","'installer-r3-upgrade-results.json'")
u=u.replace("('ur-'","('i3u-'")
u=replace(u,"subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000'}","subsdk0='2E8D3A967B3539EB77F50D1647380378CD481ACF000000000000000000000000';rtld='"+RTLD+"'}")
u=replace(u,"$active.Count -eq 3","$active.Count -eq @($m.modules).Count")
u=replace(u,"[pscustomobject]@{Passed=$true;R3ProductionBytesTested", "Copy-Item -LiteralPath $reportPath -Destination (Join-Path $PSScriptRoot 'installer-r3-upgrade-results.json') -Force\n[pscustomobject]@{Passed=$true;R3ProductionBytesTested")
(O/'installer-r3-upgrade-test.ps1').write_text(u,encoding='utf-8-sig')
print(json.dumps({'installer':str(O/'installer-r3-manage.ps1'),'test':str(O/'installer-r3-tests.ps1'),'ids_rtld':RTLD,'base_installer_sha256':hashlib.sha256((OLD/'manage-crm-p3.ps1').read_bytes()).hexdigest()},indent=2))
