"""Build reviewable R9 scripts from pinned, frozen R8 sources and current receipt."""
import hashlib
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=Path(r'D:\RE4');OLD=ROOT/'mods/crm-p3-r8';IMPL=OLD/'implementation'
RECEIPT=ROOT/'work/codex/crm-p3-r8/deployments/20261106-193047-2bda1f0f/receipt.json'
MAN8='d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b'
FROZEN8='c3e1ea18c6c6530e21c3adf6be575166547ba32ee3c3884088abc793b49d3518'
MGR8='6e700d57e0f17829c3f25c0f6d0a19348f0abce536d50e94182bfb300a859376'
REC8='445c90a8186cd170c5f453fe5480b5804f15e058954cb270c309dfe609b655f0'
TX8='f14598bd08c6454faae99177566eabbe'
MAN7='188aca52aa2d3d02678887cbb32861c459c727312667df14c72338384d069acf'
FROZEN7='b17990c7d7c64c76a9e7939bd345dd23555f15c76279db4d588a856b9bcf59c9'
MGR7='406429fc07d2d6633c1edd4787cac10efa0f687ce469a8f37069605c59dc19d1'
REC7='75cf55210690b1a626547eb2c04083c8869b1e9dc758fe00702f81e20c0a43c9'
TX7='b3204944b31746c499cc21d8dac70361'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read_checked(path,identity):
    assert sha(path)==identity,path
    return path.read_text('utf-8-sig')
def one(s,old,new):
    assert s.count(old)==1,old[:110]
    return s.replace(old,new)
def map_text(s,pairs):
    pattern=re.compile('|'.join(map(re.escape,sorted(pairs,key=len,reverse=True))))
    return pattern.sub(lambda m:pairs[m[0]],s)
def version(s):
    return map_text(s,{'Local\\RE4-R6-Upgrade':'Local\\RE4-R6-Upgrade','R7':'R8','R8':'R9','r7':'r8','r8':'r9'})
def build_manager(r,m):
    s=version(read_checked(OLD/'manage-crm-p3.ps1',MGR8));s=one(s,REC7,REC8)
    rows=[]
    for mod in m['modules']:
        e=next(x for x in r['Modules'] if x['Name']==mod['name'])
        assert e['File']==mod['patch_file'] and e['Bytes']==mod['patch_size'] and e['SHA256']==mod['patch_sha256']
        rows.append("    '%s'=[pscustomobject]@{File='%s';SHA256='%s';Bytes=%d}"%(mod['name'],e['File'],e['SHA256'],e['Bytes']))
    a=s.index('$previousFiles=@{');b=s.index('function Assert-AllowedMultiplicity',a)
    s=s[:a]+'$previousFiles=@{\n'+'\n'.join(rows)+'\n}\n'+s[b:]
    s=one(s,"function Read-Back($Item,[string]$ExpectedHash='') {","function Read-Back($Item,[string]$ExpectedHash='',[string]$KnownHash='') {")
    s=one(s,"    $previous=''\n    for($i=0;$i -lt 40;$i++) {\n        Start-Sleep -Milliseconds 250", """    # Hash immediately if CopyHere already completed. A known remote size
    # prevents accepting a partially copied file with a valid prefix.
    $advertised=try {[long]$Item.Size} catch {0}
    $previous=''
    for($i=0;$i -lt 40;$i++) {
        if ($i -gt 0) {Start-Sleep -Milliseconds 250}""")
    s=one(s,"if($files.Count -ne 1 -or $files[0].Length -le 0){continue}","if($files.Count -ne 1 -or $files[0].Length -le 0 -or ($advertised -gt 0 -and $files[0].Length -ne $advertised)){continue}")
    s=one(s,"-not $ExpectedHash -and $hash -ceq $previous","-not $ExpectedHash -and ($hash -ceq $previous -or ($advertised -gt 0 -and $KnownHash -and $hash -ceq $KnownHash))")
    s=one(s,"            if (-not ((Get-ModuleName $shown) -or (Get-ModuleName ($shown+'.ips')))) {continue}\n            $copy=Read-Back $item", """            $alias=Get-ModuleName $shown
            if (-not $alias) {$alias=Get-ModuleName ($shown+'.ips')}
            if (-not $alias) {continue}
            $match=if ($folder.Name -ceq $folderName) {$payloads[$alias]} elseif ($folder.Name -ceq 'RE4-CRM-P3R8') {$previousFiles[$alias]}
            $hint=''
            if ($match -and ($shown -ceq $match.File -or $shown -ceq [IO.Path]::GetFileNameWithoutExtension($match.File))) {$hint=$match.SHA256}
            $copy=Read-Back $item '' $hint""")
    target=HERE/'manage-crm-p3.ps1';target.write_text(s,encoding='utf-8-sig',newline='\r\n');return sha(target)

def operational(source,digest,manager):
    s=version(read_checked(source,digest))
    return map_text(s,{MAN7:MAN8,FROZEN7:FROZEN8,MGR7:MGR8,MGR8:manager,REC7:REC8,TX7:TX8,'20261106-172116-b2a7ee94':'20261106-193047-2bda1f0f'})

def build():
    r=json.loads(read_checked(RECEIPT,REC8));m=json.loads(read_checked(OLD/'manifest.json',MAN8));f=json.loads(read_checked(OLD/'FROZEN.json',FROZEN8))
    assert f['manifest_sha256']==MAN8 and r['ManifestSHA256']==MAN8 and r['Id']==TX8 and r['State']=='installed-and-readback-verified' and len(r['Modules'])==4
    manager=build_manager(r,m)
    op=operational(IMPL/'deploy_r8_session.ps1','e44e21d7056c2c4006ceed50e257f37dc59a31204808f41f7167190e5cf4f002',manager)
    op=one(op,"    else {Restore-R8;Stage 'r9-install-started';$null=Invoke-Manager 'Install' 'r9-install';Confirm-R9}","""    else {
        # A clean install opens just the manager and the independent final
        # inventory. The manager itself requires all four exact R8 originals
        # before staging and checks them again immediately before disabling.
        if ($current -and $current.Data.State -cne 'baseline-restored') {Restore-R8}
        Stage 'r9-install-started';$null=Invoke-Manager 'Install' 'r9-install';Confirm-R9
    }""")
    (HERE/'deploy_r9_session.ps1').write_text(op,encoding='utf-8',newline='\n')
    plan=operational(IMPL/'prepare_r8_plan.py','16f97e3e07c866b848f994281f2a97c7f2781520ce63bd13750b4ad3e007f180',manager)
    # Symbol names end in a bare version digit and are not covered by R7/R8.
    plan=map_text(plan,{'MAN7':'MAN8','FROZEN7':'FROZEN8','REC7':'REC8','TX7':'TX8'})
    (HERE/'prepare_r9_plan.py').write_text(plan,encoding='utf-8',newline='\n')
    verifier=version(read_checked(IMPL/'operator-review/verify_r8_release.py','022c0b223e3d6b31e7b51d4df9a61e02cca22f808a001019e538c69533db713a'))
    verifier=map_text(verifier,{'REC7':'REC8','earlier_chain_restores_r6_and_five_original':'earlier_chain_restores_r7_r6_and_five_original'})
    verifier=one(verifier,"'clean-hidden','clean-visible','disable-loss'","'clean-hidden','clean-visible','missing-size','valid-prefix-incomplete-copy','disable-loss'")
    verifier=one(verifier,'len(cases)==len(names)==11','len(cases)==len(names)==13')
    verifier=one(verifier,"    assert [c['Scenario']for c in cases if c['EarlierChain']]==['earlier-chain']", """    assert [c['Scenario']for c in cases if c['EarlierChain']]==['earlier-chain']
    clean=[c for c in cases if c['Scenario'] in ('clean-hidden','clean-visible')]
    assert all(c['InstallUSBOpens']==2 and c['InstallReadbacks']>0 and c['InstallPollWaits']==0 for c in clean)
    assert next(c for c in cases if c['Scenario']=='missing-size')['InstallPollWaits']>0""")
    verifier=one(verifier,'historical_reads=0,actual_device_access=False','clean_install_opens=2,clean_install_readbacks=clean[0][\'InstallReadbacks\'],historical_reads=0,actual_device_access=False')
    (HERE/'verify_r9_release.py').write_text(verifier,encoding='utf-8',newline='\n')
    print({p.name:sha(p)for p in (HERE/'manage-crm-p3.ps1',HERE/'deploy_r9_session.ps1',HERE/'prepare_r9_plan.py',HERE/'verify_r9_release.py')})

if __name__=='__main__':build()
