"""Prepare R6's fast transaction manager and offline-only test suites."""
from pathlib import Path
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
R5 = Path(r'D:\RE4\work\codex\crm-p3-r5')
BUNDLE = Path(r'D:\RE4\mods\crm-p3-r5')
sha = lambda b: hashlib.sha256(b).hexdigest()


def write_ps(name, source):
    (HERE / name).write_text(source, encoding='utf-8-sig', newline='\r\n')


def replace_once(body, old, new):
    if body.count(old) != 1:
        raise ValueError('Unexpected template anchor: ' + old[:90])
    return body.replace(old, new)


def rename(text, mapping):
    pattern = re.compile('|'.join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    return pattern.sub(lambda match: mapping[match[0]], text)


def prepare():
    original_path = BUNDLE / 'manage-crm-p3.ps1'
    assert sha(original_path.read_bytes()) == 'a40dda056a050747ff854f4309b1b497296996693d21e7c0715fa6906adcc0f9'
    assert sha((BUNDLE / 'manifest.json').read_bytes()) == '9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb'
    assert sha((R5 / 'manage-r5-active-files.ps1').read_bytes()) == 'c1e40aa5af085125592f10e89f5ddb59ee6d28b22c09e0d925ec97e621419134'
    body = rename(original_path.read_text(encoding='utf-8-sig'), {'crm-p3-r5':'crm-p3-r6','P3R5':'P3R6','CRM3R5':'CRM3R6'})
    start = body.index('            $candidate=$false')
    end = body.index('            $copy=Read-Back $item', start)
    body = body[:start] + """            # A live alias must match with an exposed or a hidden final extension.
            # Rename/restore still explicitly read their own physical backup files.
            $shown=[string]$item.Name
            if (-not ((Get-ModuleName $shown) -or (Get-ModuleName ($shown+'.ips')))) {continue}
""" + body[end:]
    body = replace_once(body, "    [string]$ManifestPath='',", "    [string]$ManifestPath='',\n    [string]$ExpectedBaselineReceipt='',")
    body = replace_once(body, "if ($magic -notin @('PATCH','IPS32')) { throw 'Local payload is not IPS/IPS32' }",
        "if ($magic -cne 'IPS32' -or [Text.Encoding]::ASCII.GetString($bytes,$bytes.Length-4,4) -cne 'EEOF') { throw \"R6 payload is not complete IPS32\" }")
    body = replace_once(body, "$id=[guid]::NewGuid().ToString('N')", """# Check the original five before accepting them into a new upgrade receipt.
# Re-running an already installed transaction returns above this point.
if ($ExpectedBaselineReceipt) {
    $expected=Get-Content -LiteralPath $ExpectedBaselineReceipt -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($expected.Bundle -cne 'RE4-CRM-P3R5' -or $expected.Id -cne '83e088d3c04543108a859cb696b1b772' -or
        $expected.ManifestSHA256 -cne '9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb' -or
        @($expected.Baseline).Count -ne 5 -or @($active).Count -ne 5) {throw 'R6 upgrade requires the exact installed R5 five-file baseline'}
    foreach ($entry in @($expected.Baseline)) {
        if (@($active | Where-Object {(Entry-Is $_ $entry) -and $_.Bytes -eq $entry.Bytes}).Count -ne 1) {
            throw 'R5 baseline changed before staging R6'
        }
    }
}
$id=[guid]::NewGuid().ToString('N')""")
    write_ps('manage-crm-p3.ps1', body)

    mapping = {'crm-p3-r5':'crm-p3-r6','crm-p3-r4':'crm-p3-r5','P3R5':'P3R6','P3R4':'P3R5',
               'CRM3R5':'CRM3R6','installer-r5':'installer-r6','R5ProductionBytesTested':'R6ProductionBytesTested',
               'real-installed-R4':'real-installed-R5','installed R4 transaction':'installed R5 transaction',
               'af4cc0a3a6114a899bf7f1071e759244':'83e088d3c04543108a859cb696b1b772',
               'real R5 manifest':'real R6 manifest','R5 direct install':'R6 direct install'}
    tests = rename((R5/'installer-r5-tests.ps1').read_text(encoding='utf-8-sig'),mapping)
    tests = tests.replace('installer-r6-manage-candidate.ps1','manage-crm-p3.ps1')
    tests = replace_once(tests, "('ir5-'+[guid]::NewGuid().ToString('N').Substring(0,8))", "('t'+[guid]::NewGuid().ToString('N').Substring(0,6))")
    tests = replace_once(tests, "$script:records=Join-Path $script:case 'records'", "$script:records=Join-Path $script:case 'r'")
    anchor = '# Exercise Windows PowerShell 5.1 -File parameter defaults from another cwd.'
    tests = replace_once(tests, anchor, """# A large history should cost no copies. Exercise exposed and hidden final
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
""" + anchor)
    write_ps('installer-r6-tests.ps1',tests)
    for suffix in ('preflight','unverified-test','upgrade-test'):
        test=rename((R5/f'installer-r5-{suffix}.ps1').read_text(encoding='utf-8-sig'),mapping).replace('installer-r6-manage-candidate.ps1','manage-crm-p3.ps1')
        if suffix == 'upgrade-test':
            test=replace_once(test, "Join-Path 'D:\\RE4\\work\\codex' ('i5u-'+[guid]::NewGuid().ToString('N').Substring(0,8))", "Join-Path $PSScriptRoot ('u'+[guid]::NewGuid().ToString('N').Substring(0,5))")
            test=replace_once(test, "[string]$PreviousInstaller='D:\\RE4\\mods\\crm-p3-r5\\manage-crm-p3.ps1'","[string]$PreviousInstaller='D:\\RE4\\work\\codex\\crm-p3-r5\\manage-r5-active-files.ps1'")
            test=replace_once(test, "foreach($p in @($testP3Installer,$testR1Installer)){", """Assert ((Get-FileHash -LiteralPath $testP3Installer).Hash -ieq 'c1e40aa5af085125592f10e89f5ddb59ee6d28b22c09e0d925ec97e621419134') 'Wrong verified R5 active-only wrapper'
foreach($p in @('D:\\RE4\\mods\\crm-p3-r5\\manage-crm-p3.ps1',$testR1Installer)){""")
            guard="Assert ($source.SHA256 -ceq $e.SHA256 -and $source.Bytes -eq $e.Bytes) 'Installed backup differs'"
            assert guard in test
        write_ps(f'installer-r6-{suffix}.ps1', test)
    report = {'source_manager_sha256':sha(original_path.read_bytes()),'r6_manager_sha256':sha((HERE/'manage-crm-p3.ps1').read_bytes()),
        'r5_active_manager_sha256':sha((R5/'manage-r5-active-files.ps1').read_bytes()),'old_installed_transaction':'83e088d3c04543108a859cb696b1b772','device_access':False}
    (HERE/'operator-preparation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':
    prepare()
