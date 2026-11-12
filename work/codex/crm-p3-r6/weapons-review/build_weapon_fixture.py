"""Rebuild the four candidate modules in an isolated directory, never touching R6 work."""
from pathlib import Path
import importlib,shutil,sys,json
O=Path(__file__).resolve().parent;ROOT=O.parent
D=O/'candidate-layout'
def build():
 D.mkdir(exist_ok=True)
 for n in ('asm_util.py','build_r4_islands.py','r4-islands-audit.json','ground-islands.json'):
  shutil.copyfile(ROOT/n,D/n)
 s=(ROOT/'build_layout.py').read_text(encoding='utf-8')
 if "'weapon-main.S'" not in s:s=s.replace('SOURCE_FILES=','ISLAND_FILES=ISLAND_FILES+["weapon-main.S"]\nSOURCE_FILES=',1)
 if "'r6_weapon_intent_delta'" not in s:s=s.replace(' sub,us=assemble(',''' ua['r6_weapon_intent_delta']=isym['r6_weapon_intent']
 sub,us=assemble(''',1)
 (D/'build_layout.py').write_text(s,encoding='utf-8');sys.path[:0]=[str(D),r'D:\RE4\work\codex\pydeps']
 import build_layout as layout
 for n in layout.SOURCE_FILES:
  src=O/n if (O/n).is_file() else ROOT/n;shutil.copyfile(src,D/n)
  if n=='camera-actions.S':
   p=D/n;s=p.read_text(encoding='utf-8').replace('ldp w10, w11, [x8, #0xc48]','ldr w10, [x8, #0xc48]\n    ldr w11, [x8, #0xc4c]');p.write_text(s,encoding='utf-8')
 return layout.layout()
if __name__=='__main__':print(json.dumps(build()))
