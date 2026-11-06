"""Interrupt actual final knife target writes with the original room commit."""
from pathlib import Path
import json,runpy
HERE=Path(__file__).resolve().parent
v=runpy.run_path(str(HERE/'knife-view-sequence.py'));R=v['R']
def run():
    desc=json.loads((HERE.parent/'r4-islands.json').read_bytes())
    sx=desc['symbols']
    pattern={'strd0,[x19,#0xb0]','strw8,[x19,#0xb8]','dmbish'}
    until=sx.get('p4r1_knife_revert',sx['p4r1_knife_view_not_held'])
    cuts=[r['pc'] for r in desc['listing'] if sx['p4r1_knife_build']<=r['pc']<until
          and r['source'].replace(' ','') in pattern]
    cuts=cuts[:3]
    assert len(cuts)==3,cuts
    evidence=[]
    for cut in cuts:
        obs={'context':None,'ran':False,'done':False}
        def configure(s,f,events):
            obs['initial']=s.get(s.transition+12,'I');obs['s']=s
            def interrupt(u,pc,size,unused):
                if pc==s.b+cut and events.get('i')==3 and not obs['ran']:
                    obs['ran']=True;obs['context']=u.context_save();events['room_changed']=True
                    s.put(s.g+0x30,'H',0x102);s.put(s.g+0x32,'B',2)
                    u.reg_write(R.UC_ARM64_REG_X8,s.g);u.reg_write(R.UC_ARM64_REG_PC,s.b+0x4e8b04)
                elif pc==s.b+0x4e8b20 and obs['context'] is not None:
                    assert s.get(s.transition+12,'I')==obs['initial']+1 and s.get(s.b+0xb2cfc0,'Q')==0
                    u.context_restore(obs['context']);u.reg_write(R.UC_ARM64_REG_PC,s.b+cut)
                    obs['context']=None;obs['done']=True
            for pc in (cut,0x4e8b20):s.u.hook_add(v['UC'],interrupt,begin=s.b+pc,end=s.b+pc)
        d=v['sequence']('p4r1',-34,-16,2300.,8,room=configure)
        assert obs['ran'] and obs['done'] and obs['context'] is None,cut
        candidates=d['rows'][3:6]
        assert all(r['point']==r['raw'] and not r['owner'] for r in candidates),[(r['point'],r['raw'],r['owner'])for r in candidates]
        evidence.append(dict(pc=hex(cut),generation_before=obs['initial'],generation_after=obs['s'].get(obs['s'].transition+12,'I'),
                             target_and_eye_equal_native=True,stale_ticket=False))
    return evidence
if __name__=='__main__':print(run())
