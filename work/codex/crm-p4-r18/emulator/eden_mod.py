"""Check and install RE4-CRM-P4R2-Test into Eden's mod folder.

Eden silently drops a whole IPS file when a record runs out of bounds, and it
matches file names case-sensitively, so a bad patch looks like nothing happened.
This checks for that first. It only ever writes inside its own mod folder.

  python eden_mod.py check   <patch dir>
  python eden_mod.py install <patch dir> [--user <Eden user folder>]
  python eden_mod.py remove  [--user <Eden user folder>]
  python eden_mod.py list    [--user <Eden user folder>]

The default user folder is %APPDATA%\\eden. For a portable install, pass the
`user` folder next to Eden.exe. If the mod load root was moved in Eden's
settings, the path is read from <user>\\config\\qt-config.ini.
"""
import argparse, hashlib, os, re, shutil, sys
from pathlib import Path

TITLE_ID = '010099A00BC1E000'
MOD_NAME = 'RE4-CRM-P4R2-Test'
# Build ID file name -> (module, end of the module's patchable text tail, flat)
MODULES = {
    '82C2A04A21D3E0B850F273D4149C9003': ('main', 0x656000),
    'F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C': ('sdk', 0x4E8000),
    '2E8D3A967B3539EB77F50D1647380378CD481ACF': ('subsdk0', 0x342000),
    'E701850BDB94823AFB3C0F133137832BF0E8D666': ('rtld', 0x2000),
}
NSO_HEADER = 0x100


def parse(path):
    """Return records, or raise ValueError the way Eden would reject the file."""
    b = Path(path).read_bytes()
    if b[:5] != b'IPS32':
        raise ValueError('not IPS32')
    i, recs = 5, []
    while True:
        if b[i:i + 4] == b'EEOF':
            if i + 4 != len(b):
                raise ValueError('data after EEOF')
            return recs
        if i + 6 > len(b):
            raise ValueError('no EEOF terminator')
        off = int.from_bytes(b[i:i + 4], 'big')
        n = int.from_bytes(b[i + 4:i + 6], 'big')
        i += 6
        if n == 0:
            n = int.from_bytes(b[i:i + 2], 'big')
            i += 3
        elif i + n > len(b):
            raise ValueError(f'record at {off:#x} is cut short')
        else:
            i += n
        recs.append((off, n))


MODULE_FILES = {f'subsdk{i}' for i in range(1, 10)}   # extra code modules layered into exefs
NOT_PATCHES = {'p4r2-build.json', 'p4r3-build.json', 'p4r4-build.json'}


def check(patch_dir):
    patch_dir, problems, seen = Path(patch_dir), [], set()
    files = sorted(p for p in patch_dir.iterdir() if p.is_file() and p.name not in NOT_PATCHES and p.suffix != '.json')
    for p in files:
        stem, ext = p.stem, p.suffix
        if p.name in MODULE_FILES:
            data = p.read_bytes()
            if data[:4] != b'NSO0':
                problems.append(f'{p.name}: not an NSO')
            else:
                print(f'  {p.name:8} code module, {len(data)} bytes')
            continue
        if ext != '.ips':
            problems.append(f'{p.name}: extension must be exactly .ips')
            continue
        if stem not in MODULES:
            problems.append(f'{p.name}: not a known 1.0.2 module (names are case-sensitive)')
            continue
        module, end = MODULES[stem]
        seen.add(stem)
        try:
            recs = parse(p)
        except ValueError as e:
            problems.append(f'{p.name}: {e}')
            continue
        # IPS offset = flat + NSO header. Nothing here should pass the text tail.
        worst = max(off + n for off, n in recs) - NSO_HEADER
        low = min(off for off, _ in recs)
        if low < NSO_HEADER:
            problems.append(f'{p.name}: record inside the NSO header')
        if worst > end:
            problems.append(f'{p.name}: record ends at {worst:#x}, past {end:#x}')
        print(f'  {module:8} {len(recs):5} records, up to {worst:#x} of {end:#x}')
    missing = [MODULES[s][0] for s in MODULES if s not in seen]
    if missing:
        problems.append('missing modules: ' + ', '.join(missing))
    return problems


def load_root(user):
    """Eden lets the mod folder move (System > Filesystem > Mod load root). Follow its config."""
    ini = Path(user) / 'config' / 'qt-config.ini'
    if ini.is_file():
        for line in ini.read_text(encoding='utf-8', errors='replace').splitlines():
            if line.startswith('load_directory='):
                value = line.split('=', 1)[1].strip().strip('"')
                if value:
                    return Path(value)
    return Path(user) / 'load'


def mod_root(user):
    return load_root(user) / TITLE_ID


def others(user, name=MOD_NAME):
    """Other mods for this game that patch the same modules."""
    root, out = mod_root(user), []
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        ex = d / 'exefs'
        if d.name != name and ex.is_dir():
            hits = [p.name for p in ex.iterdir() if p.stem.upper() in MODULES]
            if hits:
                out.append((d.name, hits))
    return out


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['check', 'install', 'remove', 'list'])
    ap.add_argument('patch_dir', nargs='?')
    ap.add_argument('--user', default=os.path.join(os.environ.get('APPDATA', ''), 'eden'))
    ap.add_argument('--name', help='mod folder name; defaults to the patch folder name, else ' + MOD_NAME)
    a = ap.parse_args()
    name = a.name or (Path(a.patch_dir).name if a.patch_dir else MOD_NAME)
    target = mod_root(a.user) / name
    if a.action in ('check', 'install'):
        if not a.patch_dir:
            sys.exit('Give the folder holding the 4 .ips files.')
        problems = check(a.patch_dir)
        if problems:
            sys.exit('Problems found, nothing installed:\n  ' + '\n  '.join(problems))
        print('Patches OK.')
    if a.action == 'install':
        if not Path(a.user).is_dir():
            sys.exit(f'Eden user folder not found: {a.user}. Run Eden once, or pass --user.')
        ex = target / 'exefs'
        ex.mkdir(parents=True, exist_ok=True)
        for p in sorted(q for q in Path(a.patch_dir).iterdir() if q.suffix == '.ips' or q.name in MODULE_FILES):
            shutil.copy2(p, ex / p.name)
            if sha(p) != sha(ex / p.name):
                sys.exit(f'Copy verification failed: {p.name}')
        print('Installed to', ex)
    if a.action == 'remove':
        if target.is_dir():
            unexpected = [p for p in target.rglob('*') if p.is_file() and p.stem not in MODULES and p.name not in MODULE_FILES]
            if unexpected:
                sys.exit('Not removing, unexpected files inside: ' + ', '.join(p.name for p in unexpected))
            shutil.rmtree(target)
            print('Removed', target)
        else:
            print('Not installed.')
    if a.action in ('install', 'list'):
        if a.action == 'list':
            print('Installed' if (target / 'exefs').is_dir() else 'Not installed', '->', target)
        for other, hits in others(a.user, name):
            print(f'WARNING: mod "{other}" also patches this game ({len(hits)} files). Disable it under Configure Game > Add-Ons.')


if __name__ == '__main__':
    main()
