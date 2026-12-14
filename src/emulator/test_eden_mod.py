"""Tests for eden_mod.py using temporary folders only."""
import shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / 'eden_mod.py'
fails = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout + r.stderr


good = HERE.parent / 'dist' / 'RE4-CRM-P4R2-Test' / 'atmosphere' / 'exefs_patches' / 'RE4-CRM-P4R2-Test'
MAIN = '82C2A04A21D3E0B850F273D4149C9003.ips'
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    code, out = run('check', good)
    check('real package passes', code == 0 and 'Patches OK' in out, out)

    def variant(name, change):
        d = t / name
        shutil.copytree(good, d)
        change(d)
        return run('check', d)

    code, out = variant('lower', lambda d: (d / MAIN).rename(d / (MAIN[:-4].lower() + '.ips')))
    check('lowercase build ID rejected', code != 0 and 'case-sensitive' in out, out)
    code, out = variant('ext', lambda d: (d / MAIN).rename(d / (MAIN[:-4] + '.IPS')))
    check('uppercase extension rejected', code != 0 and 'exactly .ips' in out, out)
    code, out = variant('gone', lambda d: (d / MAIN).unlink())
    check('missing module rejected', code != 0 and 'missing modules: main' in out, out)

    def cut(d):
        b = (d / MAIN).read_bytes()
        (d / MAIN).write_bytes(b[:-4])
    code, out = variant('noeof', cut)
    check('missing EEOF rejected', code != 0 and MAIN in out, out)

    def far(d):
        b = (d / MAIN).read_bytes()
        rec = (0x00700000).to_bytes(4, 'big') + (4).to_bytes(2, 'big') + b'\x01\x02\x03\x04'
        (d / MAIN).write_bytes(b[:-4] + rec + b'EEOF')
    code, out = variant('far', far)
    check('record past the text tail rejected', code != 0 and 'past' in out, out)

    user = t / 'eden'
    code, out = run('install', good, '--user', user)
    check('missing user folder refused', code != 0 and 'not found' in out, out)
    user.mkdir()
    other = user / 'load' / '010099A00BC1E000' / 'RE4-CRM-P4R1' / 'exefs'
    other.mkdir(parents=True)
    (other / MAIN).write_bytes(b'x')
    code, out = run('install', good, '--user', user)
    ex = user / 'load' / '010099A00BC1E000' / 'RE4-CRM-P4R2-Test' / 'exefs'
    check('install copies 4 files', code == 0 and len(list(ex.glob('*.ips'))) == 4, out)
    check('install warns about another mod', 'RE4-CRM-P4R1' in out and 'Add-Ons' in out, out)
    check('installed bytes match', (ex / MAIN).read_bytes() == (good / MAIN).read_bytes())
    code, out = run('list', '--user', user)
    check('list reports installed', code == 0 and out.startswith('Installed'), out)
    (ex.parent / 'note.txt').write_text('mine')
    code, out = run('remove', '--user', user)
    check('remove refuses unexpected files', code != 0 and (ex / MAIN).exists(), out)
    (ex.parent / 'note.txt').unlink()
    code, out = run('remove', '--user', user)
    check('remove deletes only its own folder', code == 0 and not ex.parent.exists() and (other / MAIN).exists(), out)

    custom = t / 'custom_load'
    (user / 'config').mkdir()
    (user / 'config' / 'qt-config.ini').write_text(
        '[Data%20Storage]\nload_directory\\default=false\nload_directory=' + custom.as_posix() + '/\n', encoding='utf-8')
    code, out = run('install', good, '--user', user)
    cex = custom / '010099A00BC1E000' / 'RE4-CRM-P4R2-Test' / 'exefs'
    check('install follows load_directory in Eden config', code == 0 and len(list(cex.glob('*.ips'))) == 4, out)
    check('custom root leaves default load folder alone', not ex.parent.exists())
    code, out = run('list', '--user', user)
    check('list reports the custom location', code == 0 and 'custom_load' in out, out)

    withmod = t / 'withmod' / 'RE4-CRM-X'
    shutil.copytree(good, withmod)
    (withmod / 'subsdk1').write_bytes(b'NSO0' + bytes(0x100))
    code, out = run('install', withmod, '--user', user)
    mex = custom / '010099A00BC1E000' / 'RE4-CRM-X' / 'exefs'
    check('install carries a subsdk code module', code == 0 and (mex / 'subsdk1').exists() and len(list(mex.glob('*.ips'))) == 4, out)
    (withmod / 'subsdk2').write_bytes(b'junk')
    code, out = run('check', withmod)
    check('a module file that is not an NSO is rejected', code != 0 and 'not an NSO' in out, out)

print('RESULT', 'FAIL ' + str(fails) if fails else 'ALL PASS')
sys.exit(1 if fails else 0)
