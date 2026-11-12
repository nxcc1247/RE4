"""Derive R7's direct, four-to-four transaction from the frozen R6 manager."""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent
R6=Path(r'D:\RE4\mods\crm-p3-r6')
RECEIPT=Path(r'D:\RE4\work\codex\crm-p3-r6\deployments\20261106-152056-f7ba10a0\receipt.json')
SHA_R6='92d8c3a20edc4dc96738fc2a3e09499c4f973bfa7fe108a7e9a0f1416c023a89'
SHA_MAN='7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d'
SHA_RECEIPT='dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def change(s,a,b):
    if s.count(a)!=1:raise ValueError(a[:80])
    return s.replace(a,b)

def main():
    original=R6/'manage-crm-p3.ps1';manifest=R6/'manifest.json'
    assert sha(original)==SHA_R6 and sha(manifest)==SHA_MAN and sha(RECEIPT)==SHA_RECEIPT
    r=json.loads(RECEIPT.read_text('utf-8-sig'));m=json.loads(manifest.read_text('utf-8-sig'))
    assert r['Id']=='352405ead43542b1965e39a708dfd8a2' and len(r['Baseline'])==5
    s=original.read_text('utf-8-sig').replace('P3R6','P3R7').replace('CRM3R6','CRM3R7').replace('crm-p3-r6','crm-p3-r7').replace('R6 payload','R7 payload')
    a=s.index('# Reviewed hashes');b=s.index('function Get-ModuleName',a)
    static=['$previousFiles=@{']
    for w in m['modules']:
        prev=next(e for e in r['Modules'] if e['Name']==w['name']);assert prev['SHA256']==w['patch_sha256'] and prev['File']==w['patch_file']
        static.append("    '%s'=[pscustomobject]@{File='%s';SHA256='%s';Bytes=%d}"%(w['name'],w['patch_file'],w['patch_sha256'],w['patch_size']))
    static.extend(['}','function Assert-AllowedMultiplicity($Entries) {',"    foreach ($name in $ids.Keys) {if (@($Entries | Where-Object {$_.Module -ceq $name}).Count -gt 1) {throw 'Multiple active copies for one module'}}",'}',
        'function Is-R6Entry($Entry) {', '    $e=$previousFiles[[string]$Entry.Module]',"    return $e -and $Entry.Folder -ceq 'RE4-CRM-P3R6' -and $Entry.ActualName -ceq $e.File -and $Entry.SHA256 -ceq $e.SHA256 -and $Entry.Bytes -eq $e.Bytes",'}',
        'function Assert-R6Set($Entries) {',"    $rows=@($Entries);if ($rows.Count -ne 4) {throw 'R7 requires the exact four R6 files'}",'    Assert-AllowedMultiplicity $rows',"    foreach ($row in $rows) {if (-not (Is-R6Entry $row)) {throw 'R6 module path, size or checksum differs; no new transaction is allowed'}}",'}',''])
    s=s[:a]+'\n'.join(static)+s[b:]
    s=change(s,"    $known[$m.name+'/'+$m.patch_sha256]='CRM-P3R7'",'')
    s=change(s,"$kind=if($name){$known[$name+'/'+$copy.SHA256]}else{$null}\n            if(-not $kind){$kind='unknown'}", """$own=if ($name) {$payloads[$name]}
            $prior=if ($name) {$previousFiles[$name]}
            $kind='unknown'
            if ($own -and $folder.Name -ceq $folderName -and $copy.Name -ceq $own.File -and $copy.SHA256 -ceq $own.SHA256 -and $copy.Bytes -eq $own.Bytes) {$kind='CRM-P3R7'}
            elseif ($prior -and $folder.Name -ceq 'RE4-CRM-P3R6' -and $copy.Name -ceq $prior.File -and $copy.SHA256 -ceq $prior.SHA256 -and $copy.Bytes -eq $prior.Bytes) {$kind='CRM-P3R6'}""")
    s=change(s,"if((Get-ModuleName $e.ActualName) -cne $e.Module -or -not $known[$e.Module+'/'+$e.SHA256] -or $known[$e.Module+'/'+$e.SHA256] -eq 'CRM-P3R7'){throw 'Receipt baseline is not reviewed'}", "if(-not (Is-R6Entry $e) -or $e.DisabledName -cne ('_disabled_CRM3R7_'+$script:receipt.Id+'_'+$e.Module+'_'+$e.ActualName)){throw 'R7 receipt baseline is not an exact R6 module'}")
    s=change(s,'    Assert-AllowedMultiplicity @($script:receipt.Baseline)','    Assert-R6Set @($script:receipt.Baseline)')
    s=change(s,"$script:receipt.Bundle -cne $folderName){throw 'Receipt identity mismatch'}","$script:receipt.Bundle -cne $folderName -or $script:receipt.ManifestSHA256 -cne $manifestHash){throw 'Receipt identity mismatch'}")
    s=change(s,'        Assert-Leaf $e.File;Assert-Leaf $e.StageName;Assert-Leaf $e.OffName',"""        Assert-Leaf $e.File;Assert-Leaf $e.StageName;Assert-Leaf $e.OffName
        if($e.StageName -cne ('_staged_CRM3R7_'+$script:receipt.Id+'_'+$e.File) -or $e.OffName -cne ('_disabled_CRM3R7_'+$script:receipt.Id+'_new_'+$e.File)){throw 'R7 receipt staged/disabled name differs'}""")
    a=s.index('# Check the original five');b=s.index('$id=[guid]::NewGuid()',a)
    s=s[:a]+"Assert-R6Set $active\n"+s[b:]
    a=s.index('    foreach($c in $same){');b=s.index('    $null=Rename-Verified $off[0]',a)
    s=s[:a]+"    if ($same.Count -ne 0) {throw 'Another module is still active before restoring R6'}\n"+s[b:]
    a=s.index('$recordBase=[IO.Path]::GetFullPath($RecordRoot)')
    s=s[:a]+"""if ($Action -ceq 'Install') {
    if (-not $ExpectedBaselineReceipt -or (Get-FileHash -LiteralPath $ExpectedBaselineReceipt).Hash.ToLowerInvariant() -cne '"""+SHA_RECEIPT+"""') {throw 'R7 install requires the verified R6 installation receipt'}
}
$managerMutex=[Threading.Mutex]::new($false,'Local\\RE4-R6-Upgrade')
$managerHeld=$false
try {
try {$managerHeld=$managerMutex.WaitOne(0)} catch [Threading.AbandonedMutexException] {$managerHeld=$true}
if (-not $managerHeld) {throw 'Another R7 transaction is in progress'}
"""+s[a:]+"\n} finally {if ($managerHeld) {$managerMutex.ReleaseMutex()};$managerMutex.Dispose()}\n"
    out=HERE/'manage-crm-p3.ps1';out.write_text(s,encoding='utf-8-sig',newline='\r\n');print(sha(out))

if __name__=='__main__':main()
