"""Run original multi-frame native lock-foot test with only owned candidate.
Does not build or write shared files. Synthetic local part pose, real engine code.
"""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
source=(ROOT/'aim-anchor-test.py').read_text()
source=source.replace("O/'moving-aim.S'", "O/'moving-r3-compact.S'")
source=source.replace("O/'aim-anchor-results.json'", "O/'moving-r3-compact-anchor-results.json'")
exec(compile(source,str(ROOT/'aim-anchor-test.py'),'exec'),
     {'__file__':str(ROOT/'aim-anchor-test.py'),'__name__':'owned_compact_anchor_test'})
