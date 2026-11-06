"""Check the delivered project and its immutable release, using only the standard library."""
from pathlib import Path,PurePosixPath
import argparse,json,sys
sys.dont_write_bytecode=True
from sdk_context import ROOT,BUNDLE,digest,load,require,trusted

def verify(strict=False):
    index=load(ROOT/'HANDOFF-FILES.json');files=index['files']
    for name,record in files.items():
        rel=PurePosixPath(name)
        require(not rel.is_absolute() and '..' not in rel.parts and '\\' not in name and ':' not in name,name)
        path=(ROOT/rel).resolve()
        require(path.is_relative_to(ROOT) and path.is_file(),'Missing: '+name)
        data=path.read_bytes()
        require(len(data)==record['bytes'] and digest(data)==record['sha256'],'File differs: '+name)
    if strict:
        actual={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()}
        expected=set(files)|{'HANDOFF-FILES.json'}
        require(actual==expected,'Unexpected or missing files: '+str(sorted(actual^expected)[:10]))
    m,ctx=trusted()
    checked=0
    for path in sorted((ROOT/'mods').glob('*/FROZEN.json')):
        f=load(path);root=path.parent
        require(digest((root/'manifest.json').read_bytes())==f['manifest_sha256'],path)
        for name,expected in f['files'].items():
            require(files[(root/name).relative_to(ROOT).as_posix()]['sha256']==expected,(root,name))
        checked+=1
    print('OK:',len(files),'files;',checked,'sealed revisions;',len(ctx['hooks']),'recorded hooks;',
          len(m['modules']),'P4R1 IPS.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--strict',action='store_true')
    try:verify(p.parse_args().strict)
    except (ValueError,OSError,KeyError) as e:p.exit(2,'Verification failed: '+str(e)+'\n')
