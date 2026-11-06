[CmdletBinding()]
param(
    [switch]$UseTestFixture,
    [string]$NextManifest='',
    [string]$Operator='',
    [string]$InstalledReceipt='D:\RE4\work\codex\crm-p3-r5\deployments\20261106-124351-f6603bf0\receipt.json'
)
$ErrorActionPreference='Stop'
if (-not $Operator) {$Operator=Join-Path $PSScriptRoot 'deploy_r6_session.ps1'}
if (-not $UseTestFixture -and -not $NextManifest) {throw 'Choose explicit fake-only mode or pass a frozen R6 manifest'}
if ($UseTestFixture -and $NextManifest) {throw 'Choose a single test mode'}
$PreviousInstaller='D:\RE4\work\codex\crm-p3-r5\manage-r5-active-files.ps1'
$PreviousManifest='D:\RE4\mods\crm-p3-r5\manifest.json'
$NextInstaller=Join-Path $PSScriptRoot 'manage-crm-p3.ps1'
$FakeShellDonor=Join-Path $PSScriptRoot 'installer-r6-tests.ps1'
$AllowUnverifiedCopy=$false
$fixtureDir=$PSScriptRoot
$fixtureSource=Join-Path $PSScriptRoot 'installer-r6-upgrade-test.ps1'
$sourceText=[IO.File]::ReadAllText($fixtureSource)
$head=$sourceText.IndexOf('$ErrorActionPreference=''Stop''')
$tail=$sourceText.IndexOf('$cases=[Collections.Generic.List[object]]::new()')
if ($head -lt 0 -or $tail -le $head) {throw 'Fixture helpers changed'}
$prefix=$sourceText.Substring($head,$tail-$head).Replace('$PSScriptRoot','$fixtureDir').Replace('$PSCommandPath','$fixtureSource')
$insert=@'
$csharp=$match.Groups[1].Value
$csharp=$csharp.Replace('public static List<string> Events=', 'public static bool Disconnected=false; public static int DisconnectAfter=0; public static List<string> Events=')
$csharp=$csharp.Replace('public P3FakeItem[] Items(){return','public P3FakeItem[] Items(){if(MtpP3Fixture.Disconnected)throw new IOException("Fake MTP disconnected");return')
$csharp=$csharp.Replace('File.Move(PathValue,dest);PathValue=dest;', 'File.Move(PathValue,dest);PathValue=dest;if(MtpP3Fixture.DisconnectAfter>0 && MtpP3Fixture.Renames==MtpP3Fixture.DisconnectAfter){MtpP3Fixture.Disconnected=true;throw new IOException("Injected transport loss during rename");}')
'@
$prefix=$prefix.Replace('$csharp=$match.Groups[1].Value',$insert)
. ([scriptblock]::Create($prefix))

# Both managers use this test process's fake COM. Failures below occur in
# real operator stages; the production script is byte-identical in final mode.
function New-Object {
    param([string]$ComObject)
    if ($ComObject -cne 'Shell.Application') {throw 'Unexpected COM request'}
    [UpgradeP3Fixture]::ComCalls++
    if ($global:R6FixtureStopAt -eq [UpgradeP3Fixture]::ComCalls) {throw 'Injected transport-open interruption'}
    if ($global:R6FixtureMoveAt -eq [UpgradeP3Fixture]::ComCalls) {
        $other=Join-Path $global:R6FixturePatches 'moved-review-copy'; $null=New-Item -ItemType Directory -Path $other
        Move-Item -LiteralPath (Join-Path (Join-Path $global:R6FixturePatches 'RE4-CRM-P2') ($global:R6FixtureMain+'.ips')) -Destination (Join-Path $other ($global:R6FixtureMain+'.ips'))
    }
    return [UpgradeFakeShell]::new()
}
function Hash-File([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }

$driver=Join-Path $testRoot 'op.ps1'
if ($UseTestFixture) {
    # Test only the transaction state machine on synthetic IPS32 bytes; keep
    # its publication guard inverted ONLY in this private harness copy.
    $text=[IO.File]::ReadAllText($Operator)
    Assert ($text.IndexOf('-not $manifest.test_fixture_only') -eq $text.LastIndexOf('-not $manifest.test_fixture_only') -and $text.Contains('-not $manifest.test_fixture_only')) 'Fixture-only flag guard differs'
    [IO.File]::WriteAllText($driver,$text.Replace('-not $manifest.test_fixture_only','[bool]$manifest.test_fixture_only'),[Text.UTF8Encoding]::new($true))
    $bundle=Split-Path $testR1Manifest
    Copy-Item -LiteralPath $NextInstaller -Destination (Join-Path $bundle 'manage-crm-p3.ps1')
    $fm=Get-Content -LiteralPath $testR1Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    $fm | Add-Member -NotePropertyName installer_sha256 -NotePropertyValue (Hash-File $NextInstaller)
    $fm | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $testR1Manifest -Encoding UTF8
    $files=[ordered]@{}
    foreach ($f in (Get-ChildItem -LiteralPath $bundle -File)) {$files[$f.Name]=Hash-File $f.FullName}
    [ordered]@{manifest_sha256=Hash-File $testR1Manifest;files=$files} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $bundle 'FROZEN.json') -Encoding UTF8
} else {
    Copy-Item -LiteralPath $Operator -Destination $driver
    $bundle=Split-Path $NextManifest
    Assert ((Hash-File $driver) -ceq (Hash-File $Operator)) 'Formal operator source changed'
    Assert ((Hash-File $NextInstaller) -ceq (Hash-File (Join-Path $bundle 'manage-crm-p3.ps1'))) 'Formal manager differs'
}
$scenarios=@('clean-hidden','clean-visible','old-mid-rollback','baseline-status-interrupted','new-mid-install','final-status-interrupted','changed-known-baseline')
$results=@()
foreach ($scenario in $scenarios) {
    $sequence=$results.Count
    $caseRoot=Join-Path $testRoot ("s"+$sequence)
    $script:device=Join-Path $caseRoot 'd'
    $script:patches=Join-Path $script:device 'Switch\SD Card\atmosphere\exefs_patches'
    $global:R6FixturePatches=$script:patches; $global:R6FixtureMain=$stems.main
    $script:p3Records=Join-Path $caseRoot 'o'
    $work=Join-Path $caseRoot 'w'
    $script:r1Records=Join-Path $work 'deployments'
    $null=New-Item -ItemType Directory -Path $work
    $script:baseline=@()
    foreach($folder in @('RE4-CRM-P2','re4motion','_off_re4motion')){
        $dir=Join-Path $script:patches $folder; $null=New-Item -ItemType Directory -Path $dir -Force
        $names=if($folder -ceq 'RE4-CRM-P2'){@('main')}else{@('sdk','subsdk0')}
        foreach($name in $names){
            $path=Join-Path $dir ($stems[$name]+'.ips')
            Copy-Item -LiteralPath $old[$name] -Destination $path
            $script:baseline += [pscustomobject]@{Module=$name;Path=$path;SHA256=Hash-File $path}
        }
    }
    $history=Join-Path $script:patches '_history_probe'
    $null=New-Item -ItemType Directory -Path $history
    foreach($module in $ids.Keys) {
        foreach($n in 1..12) {[IO.File]::WriteAllText((Join-Path $history ('_history_'+$n+'_'+$ids[$module]+'.ips')),'archived')}
    }
    [UpgradeP3Fixture]::Root=$script:device
    [UpgradeP3Fixture]::Hide=($scenario -ne 'clean-visible')
    [UpgradeP3Fixture]::Disconnected=$false; [UpgradeP3Fixture]::DisconnectAfter=0; [UpgradeP3Fixture]::FailAfterRename=0
    [UpgradeP3Fixture]::ComCalls=0; [UpgradeP3Fixture]::Uploads=0; [UpgradeP3Fixture]::Renames=0; [UpgradeP3Fixture]::MixedChecks=0; [UpgradeP3Fixture]::Events.Clear()
    $global:R6FixtureStopAt=0; $global:R6FixtureMoveAt=0
    Seed-InstalledReceipt
    $prior=(Get-Content -LiteralPath (Join-Path $script:p3Records 'latest-receipt.txt') -Raw).Trim()
    $plan=Join-Path $work 'deployment-plan.json'
    [ordered]@{version='RE4-CRM-P3R6';bundle=$bundle;manifest_sha256=Hash-File (Join-Path $bundle 'manifest.json');frozen_sha256=Hash-File (Join-Path $bundle 'FROZEN.json');installer_sha256=Hash-File $NextInstaller;operator_sha256=Hash-File $driver;previous_manifest=$testP3Manifest;previous_active_manager=$testP3Installer;previous_records=$script:p3Records;previous_receipt=$prior;previous_receipt_sha256=Hash-File $prior;previous_transaction='83e088d3c04543108a859cb696b1b772'} | ConvertTo-Json | Set-Content -LiteralPath $plan -Encoding UTF8
    & $driver -Action Prepare -PlanPath $plan | Out-Null
    & $driver -Action Prepare -PlanPath $plan | Out-Null
    Assert ([UpgradeP3Fixture]::ComCalls -eq 0) 'Prepare opened a transport'
    switch ($scenario) {
        'old-mid-rollback' { [UpgradeP3Fixture]::FailAfterRename=3 }
        'baseline-status-interrupted' { $global:R6FixtureStopAt=3 }
        'new-mid-install' { [UpgradeP3Fixture]::DisconnectAfter=12 }
        'final-status-interrupted' { $global:R6FixtureStopAt=5 }
        'changed-known-baseline' { $global:R6FixtureMoveAt=4 }
    }
    $firstFailure=$null
    try {& $driver -Action Install -PlanPath $plan | Out-Null} catch {$firstFailure=$_.Exception.Message}
    if ($scenario -like 'clean-*') {Assert (-not $firstFailure) $firstFailure}
    else {
        Assert ([bool]$firstFailure) ('Missing expected failure: '+$scenario)
        switch ($scenario) {
            'old-mid-rollback' {Assert ($firstFailure -like '*post-rename interruption*') $firstFailure}
            'baseline-status-interrupted' {Assert ($firstFailure -like '*transport-open interruption*') $firstFailure;Assert ((Latest P3).State -ceq 'baseline-restored') 'Old rollback did not commit'}
            'new-mid-install' {Assert ($firstFailure -like '*Recovery blocked/failed*' -and [bool](Test-Path -LiteralPath (Join-Path $script:r1Records 'latest-receipt.txt'))) $firstFailure;Assert ((Latest R1).State -ne 'baseline-restored') 'Expected partial R6 receipt'}
            'final-status-interrupted' {Assert ($firstFailure -like '*transport-open interruption*') $firstFailure;Assert ((Latest R1).State -ceq 'installed-and-readback-verified') 'Expected completed install before failed final Status'}
            'changed-known-baseline' {
                Assert ($firstFailure -like '*R5 baseline changed before staging R6*' -and [UpgradeP3Fixture]::Uploads -eq 0) $firstFailure
                Move-Item -LiteralPath (Join-Path (Join-Path $script:patches 'moved-review-copy') ($stems.main+'.ips')) -Destination (Join-Path (Join-Path $script:patches 'RE4-CRM-P2') ($stems.main+'.ips'))
            }
        }
        $global:R6FixtureStopAt=0; $global:R6FixtureMoveAt=0; [UpgradeP3Fixture]::Disconnected=$false; [UpgradeP3Fixture]::DisconnectAfter=0; [UpgradeP3Fixture]::FailAfterRename=0
        & $driver -Action Install -PlanPath $plan | Out-Null
    }
    Assert-Installed R1
    $id=(Latest R1).Id;$renames=[UpgradeP3Fixture]::Renames;$uploads=[UpgradeP3Fixture]::Uploads
    & $driver -Action Install -PlanPath $plan | Out-Null
    Assert ((Latest R1).Id -ceq $id -and [UpgradeP3Fixture]::Renames -eq $renames -and [UpgradeP3Fixture]::Uploads -eq $uploads) 'Repeated Install mutated device or replaced receipt'
    & $driver -Action Rollback -PlanPath $plan | Out-Null
    Assert-OriginalFive R1
    $renames=[UpgradeP3Fixture]::Renames
    & $driver -Action Rollback -PlanPath $plan | Out-Null
    Assert ([UpgradeP3Fixture]::Renames -eq $renames) 'Repeated Rollback mutated device'
    $historyReads=@([UpgradeP3Fixture]::Events | Where-Object {$_ -like 'readback|*_history_probe*'}).Count
    Assert ($historyReads -eq 0) 'Found history scan'
    $results += [pscustomobject]@{Case=$scenario;Passed=$true;FirstFailure=$firstFailure;MtpHidden=[UpgradeP3Fixture]::Hide;HistorySentinelReadbacks=$historyReads;NoMixedVersionChecks=[UpgradeP3Fixture]::MixedChecks;FinalBaselineFiles=5;R6Transaction=$id;TotalMockReads=@([UpgradeP3Fixture]::Events|Where-Object {$_ -like 'readback|*'}).Count}
}
$output=[ordered]@{Passed=$true;Cases=$results;TestFixtureOnly=[bool]$UseTestFixture;ExactProductionManifestTested=(-not $UseTestFixture);ExactOperatorBytesTested=(-not $UseTestFixture);RealDeviceAccess=$false;RealCOMCalls=0;ManifestSHA256=Hash-File (Join-Path $bundle 'manifest.json');FrozenIndexSHA256=Hash-File (Join-Path $bundle 'FROZEN.json');InstallerSHA256=Hash-File $NextInstaller;OperatorSHA256=Hash-File $Operator;ExecutedDriverSHA256=Hash-File $driver;RunnerSHA256=Hash-File $PSCommandPath;UpgradeHarnessSHA256=Hash-File $fixtureSource;DonorSHA256=Hash-File $FakeShellDonor;RealInstalledReceiptSHA256=Hash-File $InstalledReceipt;FixtureRoot=$testRoot;TestedAt=(Get-Date).ToString('o')}
$output | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'installer-r6-operator-results.json') -Encoding UTF8
[pscustomobject]@{Passed=$true;Cases=$results.Count;ExactProductionManifestTested=$output.ExactProductionManifestTested;RealCOMCalls=0} | ConvertTo-Json -Compress
