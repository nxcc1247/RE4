"""Trusted patch context and input selection. All paths are relative to this kit."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'work/codex/crm-p4-r1'
BUNDLE=ROOT/'mods/crm-p4-r1'
FORMAL='5179cb63de947adbf4988f2dec6a9145789bd95729d71088f164e4690250af4f'
FROZEN='515c12d409a44b21e579931799b24f1be86164ffc4616f2cde24f668b2f73cd9'
CONTEXT='4082603f29d5e0b4de0decd14855910861eae613879814a603dbed9b7f86a225'
def digest(data):
    return hashlib.sha256(data).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def require(ok,why):
    if not ok:
        raise ValueError(str(why))
def trusted():
    manifest=load(BUNDLE/'manifest.json')
    require(digest((BUNDLE/'manifest.json').read_bytes())==FORMAL,'Wrong P4R1 manifest')
    require(digest((BUNDLE/'FROZEN.json').read_bytes())==FROZEN,'Wrong P4R1 frozen index')
    path=ROOT/'handoff/context.json'
    require(digest(path.read_bytes())==CONTEXT,'The verified 1.0.2 context differs')
    ctx=load(path)
    require(ctx['release_manifest_sha256']==FORMAL and ctx['release_frozen_sha256']==FROZEN,'Wrong context identity')
    require(ctx['title_id']==manifest['title_id'] and ctx['version']=='1.0.2','Wrong game version')
    require(set(ctx['modules'])=={'main','sdk','subsdk0','rtld'},'Expected the four Switch modules')
    for row in manifest['modules']:
        spec=ctx['modules'][row['name']]
        require(spec['build_id']==row['module_id'] and spec['patch_file']==row['patch_file'],'Module identity differs')
        require(spec['start']==int(row['code_start'],16) and spec['capacity']==manifest['code_budget'][row['name']]['capacity'],'Code range differs')
        require(spec['original_sha256']==digest(bytes(spec['capacity'])),'Code region was not recorded as empty')
        require(digest((BUNDLE/row['patch_file']).read_bytes())==row['patch_sha256'],'Reference IPS differs')
    prev=next(r for r in manifest['modules'] if r['name']=='main')
    sites={int(c['flat'],16):c for c in prev['changes']}
    four_byte_sites={pc for pc,c in sites.items() if c['bytes']==4 and c['original_sha256']!=digest(bytes(4))}
    require({int(pc) for pc in ctx['hooks']}==four_byte_sites,'Incorrect set of game hook locations')
    for addr,h in ctx['hooks'].items():
        raw=bytes.fromhex(h['original']);require(len(raw)==4 and digest(raw)==sites[int(addr)]['original_sha256'],addr)
    require(ctx['island_audit_sha256']==manifest['r4_islands']['audit_sha256'],'Wrong main padding audit')
    require(ctx['ground_audit_sha256']==manifest['ground_islands']['audit_sha256'],'Wrong ground padding audit')
    require(ctx['state_audit_sha256']==manifest['state_audit_sha256'],'Wrong private-state audit')
    return manifest,ctx
def assembly_inputs(work,base_hashes):
    """Either prepared source or its changes/ overlay can be edited. Conflicts are explicit."""
    overlay=work/'changes'
    names=set(base_hashes)|{f.name for f in overlay.glob('*.S')}|{f.name for f in work.glob('*.S')}
    results={}
    for name in sorted(names):
        top=work/name;patch=overlay/name
        a=top.read_bytes() if top.is_file() else None
        b=patch.read_bytes() if patch.is_file() else None
        if a is None and b is None:
            raise ValueError('Missing source: '+name)
        if a is not None and b is not None and a!=b:
            known=base_hashes.get(name)
            if digest(a)==known:a=b
            elif digest(b)!=known:raise ValueError('Conflicting edits in '+name+' and changes/'+name)
        results[name]=a if a is not None else b
    return results
class AuditedSlots:
    """Only exposed bytes are the recorded instruction before a verified pad and its zero bytes."""
    def __init__(self,audit):
        self.memory={}
        eligible=set(audit['eligible_offsets'])
        require(eligible=={r['start'] for r in audit['candidates'] if r['eligible']},'Inconsistent slot index')
        for r in audit['candidates']:
            if not r['eligible']:continue
            start=r['start'];prefix=bytes.fromhex(r['ret_hex']);blank=bytes.fromhex(r['original_hex'])
            require(not r['hits'] and r['next_entry_reference_confirmed'] and r['next_entry_valid_instruction'],start)
            require(start%16==4 and len(prefix)==4 and r['size']==12 and blank==bytes(12) and r['ret_pc']==start-4 and r['next_entry']==start+12,start)
            for pos,value in enumerate(prefix+blank,start-4):
                if pos in self.memory:require(self.memory[pos]==value,pos)
                self.memory[pos]=value
    def __getitem__(self,key):
        require(isinstance(key,slice) and key.step in (None,1) and key.start is not None and key.stop is not None,'Only bounded audit slices are supported')
        try:return bytes(self.memory[i] for i in range(key.start,key.stop))
        except KeyError as err:raise ValueError('No recorded original byte at '+hex(err.args[0])) from err
