"""Rebase the frozen USB double and transaction scenarios without touching a device."""
from pathlib import Path
from prepare_r9_operator import HERE,IMPL,REC7,REC8,one,version,read_checked

def main():
    test=version(read_checked(IMPL/'operator-review/test_r8_operator.ps1','e99678a637a330b15f50b49f4796833cb2d6906e88cb480aef4636067dc96934'))
    a=test.index('$oldBundle=');b=test.index('$src=Get-Content',a)
    test=test[:a]+r"""$oldBundle='D:\RE4\mods\crm-p3-r8';$olderBundle='D:\RE4\mods\crm-p3-r7';$base6Bundle='D:\RE4\mods\crm-p3-r6'
$sourceReceipt='D:\RE4\work\codex\crm-p3-r8\deployments\20261106-193047-2bda1f0f\receipt.json'
$snapshot='D:\RE4\work\codex\crm-p3-r9\upgrades\from-r8\r8-original-receipt.json';if(Test-Path -LiteralPath $snapshot){$sourceReceipt=$snapshot}
$source7='D:\RE4\work\codex\crm-p3-r8\upgrades\from-r7\r7-original-receipt.json';$source6='D:\RE4\work\codex\crm-p3-r7\upgrades\from-r6\r6-original-receipt.json';$source5='D:\RE4\work\codex\crm-p3-r6\upgrades\from-r5\r5-original-receipt.json'
Assert ((File-Hash $sourceReceipt) -ceq 'REC8' -and (File-Hash $source7) -ceq 'REC7' -and (File-Hash $source6) -ceq 'dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287') 'Wrong source transactions'
$donor=Join-Path $base6Bundle 'implementation\operator-review\installer-r6-tests.ps1';Assert ((File-Hash $donor) -ceq 'cc771fd669d39e6cb0a8e7fe03e93ff91f75ef99b1a89dce8f0c33a386f384bb') 'Wrong fake transport'
$root=Join-Path $PSScriptRoot ('t'+[guid]::NewGuid().ToString('N').Substring(0,5));$null=New-Item -ItemType Directory -Path $root
""".replace('REC8',REC8).replace('REC7',REC7)+test[b:]
    test=one(test,' public static string Workspace; public static int Audits, CutAt; public static bool Disconnected;',
        ' public static string Workspace, PrefixOnce, PendingPath; public static byte[] PendingBytes; public static int Audits, CutAt, PollWaits; public static bool Disconnected, MissingSize;')
    test=one(test,'n=="RE4-CRM-P3R6"||n=="RE4-CRM-P3R8"||n=="RE4-CRM-P3R9"','n=="RE4-CRM-P3R6"||n=="RE4-CRM-P3R7"||n=="RE4-CRM-P3R8"||n=="RE4-CRM-P3R9"')
    test=one(test,"$cs=$cs.Replace('File.Move(PathValue,dest);PathValue=dest;'", """$cs=$cs.Replace(' public string PathValue;',' public long Size {get{return MtpP3Fixture.MissingSize||IsFolder?0:new FileInfo(PathValue).Length;}} public string PathValue;')
$cs=$cs.Replace('File.Move(PathValue,dest);PathValue=dest;'""")
    test=one(test,'File.Copy(source.PathValue,dest,false);if(upload)MtpP3Fixture.Audit();', """File.Copy(source.PathValue,dest,false);if(upload)MtpP3Fixture.Audit();if(!upload&&source.PathValue==MtpP3Fixture.PrefixOnce){MtpP3Fixture.PrefixOnce=null;MtpP3Fixture.PendingPath=dest;MtpP3Fixture.PendingBytes=File.ReadAllBytes(dest);File.WriteAllBytes(dest,MtpP3Fixture.PendingBytes.Take(MtpP3Fixture.PendingBytes.Length-1).ToArray());}""")
    test=one(test,'function Start-Sleep {param([int]$Milliseconds)}',"""function Start-Sleep {param([int]$Milliseconds)
    if ($Milliseconds -eq 250) {[MtpP3Fixture]::PollWaits++;if ([MtpP3Fixture]::PendingPath){[IO.File]::WriteAllBytes([MtpP3Fixture]::PendingPath,[MtpP3Fixture]::PendingBytes);[MtpP3Fixture]::PendingPath=$null;[MtpP3Fixture]::PendingBytes=$null}}
}""")
    test=one(test,'[MtpP3Fixture]::Root=$device;[MtpP3Fixture]::Events.Clear();','[MtpP3Fixture]::Root=$device;[MtpP3Fixture]::Events.Clear();[MtpP3Fixture]::PrefixOnce=$null;[MtpP3Fixture]::PendingPath=$null;[MtpP3Fixture]::MissingSize=$false;[MtpP3Fixture]::PollWaits=0;')
    a=test.index('function Earlier-Chain');b=test.index('$results=@();',a)
    test=test[:a]+(HERE/'test_chain_r9.ps1').read_text(encoding='utf-8')+'\n'+test[b:]
    test=one(test,"'clean-hidden','clean-visible','disable-loss'","'clean-hidden','clean-visible','missing-size','valid-prefix-incomplete-copy','disable-loss'")
    test=one(test,"$p=Execute Prepare;Assert", "$p=Execute Prepare;[MtpP3Fixture]::MissingSize=($scenario -ceq 'missing-size');Assert")
    anchor="    if($scenario -ceq 'other-operator-lock'){"
    test=one(test,anchor,"""    if($scenario -ceq 'valid-prefix-incomplete-copy'){
        $m=$old.modules|Where-Object name -ceq 'main';$src=Join-Path (Join-Path $patches $old.id) $m.patch_file
        $valid=[IO.File]::ReadAllBytes($src);[byte[]]$longer=$valid+[byte]113;[IO.File]::WriteAllBytes($src,$longer);[MtpP3Fixture]::PrefixOnce=$src
        $fail=Rejected {Execute Install} $scenario;Assert ([MtpP3Fixture]::Uploads -eq 0 -and [MtpP3Fixture]::Renames -eq 0 -and -not [MtpP3Fixture]::PendingPath -and -not [MtpP3Fixture]::PrefixOnce) 'A valid prefix passed as a complete R8 file'
        [IO.File]::WriteAllBytes($src,$valid)
    }
"""+anchor)
    test=one(test,'[MtpP3Fixture]::ComCalls+3','[MtpP3Fixture]::ComCalls+2')
    test=one(test,'    $installed=Execute Install;Physical $new;No-Mutation {Execute Install};',"""    $firstCalls=[MtpP3Fixture]::ComCalls;$firstReads=@([MtpP3Fixture]::Events|Where-Object {$_ -like 'readback|*'}).Count;$firstWaits=[MtpP3Fixture]::PollWaits
    $installed=Execute Install;Physical $new
    $opens=[MtpP3Fixture]::ComCalls-$firstCalls;$readsForInstall=@([MtpP3Fixture]::Events|Where-Object {$_ -like 'readback|*'}).Count-$firstReads;$polls=[MtpP3Fixture]::PollWaits-$firstWaits
    if($scenario -in 'clean-hidden','clean-visible','missing-size','valid-prefix-incomplete-copy'){
        Assert ($opens -eq 2 -and $readsForInstall -gt 0) 'Clean install did not use exactly two USB opens'
        if($scenario -ceq 'missing-size'){Assert ($polls -gt 0) 'Unknown size skipped stable-content check'}else{Assert ($polls -eq 0) 'Complete immediately delivered known files waited for extra polls'}
    }
    No-Mutation {Execute Install};""")
    test=one(test,'ExpectedFailure=$fail;OverlapGuards=', 'ExpectedFailure=$fail;InstallUSBOpens=$opens;InstallReadbacks=$readsForInstall;InstallPollWaits=$polls;OverlapGuards=')
    (HERE/'test_r9_operator.ps1').write_text(test,encoding='utf-8',newline='\n')

if __name__=='__main__':main()
