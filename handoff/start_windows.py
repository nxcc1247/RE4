"""First-run Windows setup. Uses the original bundled wheels and a local virtual environment."""
import os,struct,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(*args):
    subprocess.run([str(a) for a in args],cwd=ROOT,check=True)
def main():
    if os.name!='nt' or struct.calcsize('P')!=8 or sys.version_info<(3,10):
        raise SystemExit('Use 64-bit Python 3.10+ on Windows (3.12 was tested).')
    run(sys.executable,'-B',ROOT/'handoff/verify_handoff.py')
    local_temp=ROOT/'build'/'.tmp'
    local_temp.mkdir(parents=True,exist_ok=True)
    os.environ.update(TEMP=str(local_temp),TMP=str(local_temp),TMPDIR=str(local_temp),
                      PYTHONDONTWRITEBYTECODE='1')
    venv=ROOT/'.handoff-venv';python=venv/'Scripts/python.exe'
    if not python.is_file():run(sys.executable,'-m','venv',venv)
    run(python,'-m','pip','--isolated','--disable-pip-version-check','install','--no-cache-dir','--no-index',
        '--find-links',ROOT/'handoff/wheels/win64','--require-hashes','-r',ROOT/'handoff/requirements-windows.txt')
    candidate=ROOT/'build'/'baseline'
    i=1
    while candidate.exists():
        i+=1;candidate=ROOT/'build'/f'baseline-{i}'
    run(python,'-B',ROOT/'handoff/offline_build.py','--output',candidate,'--expect-baseline')
    run(python,'-B',ROOT/'handoff/test_stick.py','--candidate',candidate)
    print('OK. Your game-free baseline and SD zip:',candidate)
if __name__=='__main__':main()
