"""Assemble a complete P4R1-based SD patch using the recorded 1.0.2 context, without game programs."""
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
import argparse,ast,json,struct,sys,tempfile,types
from sdk_context import ROOT,WORK,BUNDLE,FORMAL,assembly_inputs,digest,load,require,trusted

def once(text,old,new):
    require(text.count(old)==1,'The audited adapter needs updating for this source: '+old[:90])
    return text.replace(old,new)

def load_module(name,path,source=None):
    mod=types.ModuleType(name);mod.__file__=str(path);sys.modules[name]=mod
    text=source if source is not None else path.read_text(encoding='utf-8-sig')
    exec(compile(text,str(path),'exec'),mod.__dict__)
    return mod

def prepare_scratch(scratch,base,ctx,overlay):
    changes=scratch/'changes';changes.mkdir(parents=True)
    src=assembly_inputs(WORK,base['assembly_sha256'])
    if overlay is not None:
        require(overlay.is_dir(),'Overlay directory does not exist')
        overrides=sorted(overlay.glob('*.S'));require(overrides,'Overlay contains no .S files')
        for path in overrides:src[path.name]=path.read_bytes()
    for n,data in src.items():
        # R9-to-P4 overlays can change files whose contents happen to match a
        # prepared P4 source. Pass the actual chosen bytes for every source.
        (changes/n).write_bytes(data)
    linker=(WORK/'changes/build_r4_islands.py').read_bytes()
    shadow=WORK/'build_r4_islands.py'
    baseline_linker=(BUNDLE/'implementation/build_r4_islands.py').read_bytes()
    if shadow.is_file() and shadow.read_bytes()!=linker:
        expanded=shadow.read_bytes()
        if linker==baseline_linker:linker=expanded
        elif expanded!=baseline_linker:raise ValueError('Conflicting edits in the two island linker files')
    (changes/'build_r4_islands.py').write_bytes(linker)
    # Use the authoritative generator and the frozen R6/R9 input checks. The
    # release-only actor/regression fixture export consumes proprietary models;
    # it does not contribute bytes to the layout or the four patch files.
    sys.path.insert(0,str(WORK))
    prep=load_module('prepare_workspace',WORK/'prepare_workspace.py')
    prep.WORK=scratch;prep.OUT=scratch/'unpublished'
    prep.regressions=lambda index:None
    for name,h in [('p4r1-state-scan.json',ctx['state_audit_sha256']),('p4r1-islands-audit.json',ctx['island_audit_sha256'])]:
        data=(WORK/name).read_bytes();require(digest(data)==h,name)
        (scratch/name).write_bytes(data)
    prep.prepare()
    for name,h in [('r4-islands-audit.json',ctx['island_audit_sha256']),('moving-r3-compact-islands-audit.json',ctx['ground_audit_sha256'])]:
        require(digest((scratch/name).read_bytes())==h,'Invalid audited data '+name)
    return src

def link(scratch):
    # Replace the original full-image reader, which is deliberately unavailable
    # here, with a reader that can only see the audited slots. The slot planner,
    # assembler, original-byte comparisons and branch disassembly remain active.
    local_dep="sys.path.insert(0,r'D:\\RE4\\work\\codex\\pydeps')"
    raw_read="raw=Path(r'D:\\RE4\\game\\main_102_flat.bin').read_bytes()"
    p=scratch/'asm_util.py'
    load_module('asm_util',p,once(p.read_text('utf-8'),local_dep,''))
    p=scratch/'build_ground_islands.py';s=once(p.read_text('utf-8'),local_dep,'')
    s=once(s,raw_read+"\n assert sha(raw)==audit['original_main_sha256']=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'",
           "from sdk_context import AuditedSlots\n raw=AuditedSlots(audit)")
    s=once(s,'original_main_sha256=sha(raw)',"original_main_sha256=audit['original_main_sha256']")
    ground_module=load_module('build_ground_islands',p,s)
    p=scratch/'build_r4_islands.py'
    s=once(p.read_text('utf-8'),raw_read+";assert sha(raw)==plan['audit']['original_main_sha256']",
           "from sdk_context import AuditedSlots\n raw=AuditedSlots(plan['audit'])")
    s=once(s,'original_main_sha256=sha(raw)',"original_main_sha256=plan['audit']['original_main_sha256']")
    load_module('build_r4_islands',p,s)
    layout=load_module('build_layout',scratch/'build_layout.py')
    ground=ground_module.build()
    budget=layout.layout()
    islands=load(scratch/'r4-islands.json')
    require(set(layout.SOURCE_FILES)==set(islands['source_files'])|set(layout.MAIN_FILES+layout.SDK_FILES+layout.SUB_FILES+layout.RTLD_FILES+['ground-main-islands.S']),'Source inventory mismatch')
    return ground,islands,budget

def hook_table(path,ctx):
    tree=ast.parse(path.read_bytes(),filename=str(path))
    code=[]
    for node in tree.body:
        if isinstance(node,ast.FunctionDef) and node.name=='branch':code.append(node)
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='HOOKS' for t in node.targets):code.append(node)
        if isinstance(node,ast.AugAssign) and isinstance(node.target,ast.Name) and node.target.id=='HOOKS':code.append(node)
    scope={'struct':struct}
    exec(compile(ast.Module(body=code,type_ignores=[]),str(path),'exec'),scope)
    hooks=scope['HOOKS'];seen=set()
    for pc,label,link,original in hooks:
        require(str(pc) in ctx['hooks'],f'No verified original instruction for {pc:#x}. Use a recorded hook or obtain new original-site evidence.')
        require(pc not in seen and pc%4==0 and ctx['hooks'][str(pc)]['original']==original,'Duplicate or mismatched hook '+hex(pc))
        seen.add(pc)
    return hooks,scope['branch']

def patch_bytes(segments):
    # Equivalent to ips_patch.make_ips on the full retail image: emit only the
    # changed runs, merging adjacent runs, using the same flat+0x100 convention.
    changed={};last=-1
    for off,old,new in sorted(segments):
        require(off>=last and off>=0 and len(old)==len(new) and old,'Overlapping or empty patch site')
        last=off+len(new)
        for j,(a,b) in enumerate(zip(old,new)):
            if a!=b:changed[off+0x100+j]=b
    require(changed,'Module has no changes')
    out=bytearray(b'IPS32');positions=sorted(changed);i=0
    while i<len(positions):
        first=positions[i];end=i+1
        while end<len(positions) and end-i<65535 and positions[end]==positions[end-1]+1:end+=1
        out.extend(struct.pack('>IH',first,end-i))
        out.extend(changed[pos] for pos in positions[i:end]);i=end
    out.extend(b'EEOF')
    from ips_patch import parse_ips
    kind,records=parse_ips(bytes(out));require(kind=='IPS32','Wrong format')
    applied={off+i:v for off,data in records for i,v in enumerate(data)}
    require(applied==changed and sum(len(b) for _,b in records)==len(applied),'IPS round trip failed')
    return bytes(out)

def archive_module(z,path,raw):
    info=ZipInfo(path,date_time=(2026,11,7,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
    z.writestr(info,raw,compress_type=ZIP_DEFLATED,compresslevel=9)

def build(out,expect_baseline,overlay):
    require(not sys.flags.optimize,'Use normal Python; do not disable assembly assertions with -O.')
    out=out.resolve()
    require(not out.exists(),'Choose a new output directory: '+str(out))
    for protected in [ROOT/'work',ROOT/'mods',ROOT/'handoff',ROOT/'tools']:
        require(not out.is_relative_to(protected),'Build outside the source/reference folders')
    base,ctx=trusted()
    sys.path.insert(0,str(ROOT/'tools'))
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.re4-link-',dir=out.parent) as t,tempfile.TemporaryDirectory(prefix='.re4-output-',dir=out.parent) as u:
        scratch=Path(t);draft=Path(u)/'candidate';draft.mkdir()
        selected=prepare_scratch(scratch,base,ctx,overlay)
        hooks,branch=hook_table(scratch/'build_patch.py',ctx)
        ground,islands,budget=link(scratch)
        require(ground['original_main_sha256']==islands['original_main_sha256']==ctx['modules']['main']['source_flat_sha256'],'Wrong original-image reference')
        require(ground['audit_sha256']==ctx['ground_audit_sha256'] and islands['audit_sha256']==ctx['island_audit_sha256'],'Wrong allocation audit')
        symbols=load(scratch/'integrated-main-symbols.json')
        symbols.update(ground['symbols']);symbols.update(islands['symbols'])
        dest=draft/'atmosphere/exefs_patches'/base['id'];dest.mkdir(parents=True)
        rows=[];payloads={}
        for row in base['modules']:
            name=row['name'];spec=ctx['modules'][name];code=(scratch/f'integrated-{name}.bin').read_bytes()
            require(0<len(code)<=spec['capacity'],'Code capacity exceeded: '+name)
            seg=[(spec['start'],bytes(len(code)),code)]
            if name=='main':
                for group in (ground,islands):
                    for c in group['chunks']:seg.append((c['offset'],bytes.fromhex(c['original_hex']),bytes.fromhex(c['new_hex'])))
                for pc,label,bl,original in hooks:
                    require(label in symbols,'Unknown hook target '+label)
                    seg.append((pc,bytes.fromhex(original),branch(pc,symbols[label],bl)))
            ips=patch_bytes(seg);file=row['patch_file'];equal=ips==(BUNDLE/file).read_bytes()
            require(not expect_baseline or equal,'Baseline comparison failed: '+name)
            (dest/file).write_bytes(ips);payloads[(dest/file).relative_to(draft).as_posix()]=ips
            rows.append(dict(name=name,filename=file,bytes=len(ips),sha256=digest(ips),same_as_installed_P4R1=equal))
        report=dict(kind='offline-development-build',title_id=ctx['title_id'],game_version=ctx['version'],release_manifest_sha256=FORMAL,
                    game_files_used=False,hardware_tested=False,hook_count=len(hooks),modules=rows,code_budget=budget,
                    source_hashes={n:digest(b) for n,b in selected.items()},edited_sources=[n for n,b in selected.items() if digest(b)!=base['assembly_sha256'].get(n)])
        (draft/'main-symbols.json').write_text(json.dumps(symbols,indent=2)+'\n',encoding='utf-8')
        report['main_symbols_sha256']=digest((draft/'main-symbols.json').read_bytes())
        (draft/'build-report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        packed=draft/'RE4-CRM-P4R1-candidate-SD.zip'
        with ZipFile(packed,'w') as z:
            for path,data in sorted(payloads.items()):archive_module(z,path,data)
        with ZipFile(packed) as z:
            require(z.testzip() is None and set(z.namelist())==set(payloads),'SD archive failed')
            for path,raw in payloads.items():require(z.read(path)==raw,path)
        draft.rename(out)
    for r in rows:print(r['name'],r['sha256'],'BASELINE' if r['same_as_installed_P4R1'] else 'CHANGED')
    print('Output:',out)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,required=True,help='New output directory for the candidate and SD zip')
    ap.add_argument('--overlay',type=Path,help='Optional directory of .S overrides or additional island sources')
    ap.add_argument('--expect-baseline',action='store_true',help='Require byte-for-byte equality with installed P4R1')
    args=ap.parse_args()
    try:build(args.output,args.expect_baseline,args.overlay)
    except (ValueError,FileNotFoundError,ImportError) as e:ap.exit(2,'Build failed: '+str(e)+'\n')
