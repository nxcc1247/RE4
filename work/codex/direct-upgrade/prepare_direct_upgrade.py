"""Create an identity-bound direct-upgrade installer without changing frozen bundles."""
from pathlib import Path
import argparse, hashlib, json

sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
p = argparse.ArgumentParser()
p.add_argument('--previous', type=Path, required=True)
p.add_argument('--target', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
def bundle(path):
    m = json.loads((path/'manifest.json').read_text(encoding='utf-8-sig'))
    frozen = json.loads((path/'FROZEN.json').read_text(encoding='utf-8-sig'))
    assert m['offline_verified'] and len(m['modules']) == 4
    for n,h in frozen['files'].items(): assert sha(path/n) == h, n
    assert {x['name'] for x in m['modules']} == {'main','sdk','subsdk0','rtld'}
    return m
old,new = bundle(a.previous),bundle(a.target)
assert old['id'] != new['id']
source = (a.target/'manage-crm-p3.ps1').read_text(encoding='utf-8-sig')
def q(s): return "'"+str(s).replace("'","''")+"'"
old_rows = [dict(Module=x['name'],Folder=old['id'],ActualName=x['patch_file'],SHA256=x['patch_sha256'],Bytes=x['patch_size']) for x in old['modules']]
insert = '\n# Exact reviewed predecessor: never admit arbitrary coexisting patches.\n'
for x in old_rows:
    insert += '$known['+q(x['Module']+'/'+x['SHA256'])+']='+q(old['id'])+'\n'
source = source.replace('$oldHelperHashes=@{',insert+'$oldHelperHashes=@{',1)
source = source.replace("$ManifestPath=Join-Path $PSScriptRoot 'manifest.json'",'$ManifestPath='+q(a.target/'manifest.json'),1)
start=source.index("[string]$RecordRoot='")+len("[string]$RecordRoot=")
end=source.index("'",start+1)+1
source=source[:start]+q(a.output/'transactions'/new['id'])+source[end:]
marker="$manifestHash=(Get-FileHash -LiteralPath $ManifestPath -Algorithm SHA256).Hash.ToLowerInvariant()"
assert source.count(marker)==1
source=source.replace(marker,marker+'\nif($manifestHash -cne '+q(sha(a.target/'manifest.json'))+"){throw 'Direct-upgrade target manifest changed'}",1)
guard="""
# New install accepts exactly the predecessor set; existing completed installs
# are left to the original receipt/idempotence checks below.
$directPrevious=ConvertFrom-Json @'
PREVIOUS_ROWS
'@
$directActive=@($inventory | Where-Object {$_.Active})
$directIsTarget=($directActive.Count -eq $payloads.Count -and @($directActive | Where-Object {$_.Kind -cne 'TARGET_KIND'}).Count -eq 0)
if(-not $directIsTarget){
 if($directActive.Count -ne 4){throw 'Direct upgrade requires the exact four predecessor modules'}
 foreach($e in $directPrevious){
  $matches=@($directActive | Where-Object {$_.Module -ceq $e.Module -and $_.Folder -ceq $e.Folder -and $_.ActualName -ceq $e.ActualName -and $_.SHA256 -ceq $e.SHA256 -and $_.Bytes -eq $e.Bytes})
  if($matches.Count -ne 1){throw 'Direct upgrade predecessor identity differs'}
 }
}
""".replace('PREVIOUS_ROWS',json.dumps(old_rows)).replace('TARGET_KIND',new['id'].removeprefix('RE4-'))
marker='$active=@($inventory | Where-Object {$_.Active})'
assert source.count(marker)==1
source=source.replace(marker,guard+'\n'+marker,1)
a.output.mkdir(parents=True,exist_ok=True)
out=a.output/'manage-direct.ps1'
assert not out.exists(),'Use a new output directory; do not overwrite an issued installer'
out.write_bytes(b'\xef\xbb\xbf'+source.encode('utf-8'))
record=dict(previous=old['id'],target=new['id'],previous_manifest=str(a.previous/'manifest.json'),target_manifest=str(a.target/'manifest.json'),target_manifest_sha256=sha(a.target/'manifest.json'),source_installer_sha256=sha(a.target/'manage-crm-p3.ps1'),installer=str(out),installer_sha256=sha(out),rollback='Restore exact predecessor four files, not P2 baseline',device_access=False,hardware_verified=False)
(a.output/'direct-upgrade.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record,indent=2))
