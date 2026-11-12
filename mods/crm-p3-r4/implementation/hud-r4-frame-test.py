"""Real primitive triple-buffer rotation, OT clear, publication and ExecOt lifetime.
This is a scheduled native-boundary test, not execution of the entire game loop.
"""
from pathlib import Path
import importlib.util,hashlib,json,struct
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('hud',O/'hud-r4-native-test.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
f=m.Fixture();f.prim=0x2140000;f.w(f.g+0x4f60,m.pack('Q',f.prim))
view=0x1272fa0;f.w(view+8,m.pack('Q',f.g+0xa8));f.w(0x124ed40,m.pack('f',100));f.w(0x124ed44,m.pack('f',100000))
f.call(0x4f50c0,view,fp=(50,16/9,100,100000));f.camera_control_stubs=True
f.w(0x21d278,m.pack('I',0x94000000|(((m.sym['reticle_camera_tail']-0x21d278)//4)&0x3ffffff)))
rows=[]
for epoch in range(7,13):
 f.call(0x4f2070);idx=f.val(0x1272ce4,'I');f.call(0x4f4270)
 assert f.val(f.g+0x4f50)==f.prim+idx*0x10000 and not f.queued()
 f.w(0xb2c7e0,m.pack('I',epoch));f.native_laser(-2000)
 saved_stop=f.stop;f.stop=0x21d27c;f.call(0x21d278);f.stop=saved_stop
 q=f.queued();assert q and f.prim+idx*0x10000<=q['payload']<f.prim+(idx+1)*0x10000
 payload=f.r(q['payload'],64)
 # Native loop polls the next input before consuming prior simulated-frame OT.
 f.w(0xb2c7e0,m.pack('I',epoch+1));f.w(0xb2cc40,bytes(48))
 assert f.r(q['payload'],64)==payload
 records=f.consume(q)
 rows.append(dict(simulation_epoch=epoch,render_input_epoch=epoch+1,buffer=idx,payload=hex(q['payload']),commands=records))
assert [r['buffer']for r in rows]==[1,2,0,1,2,0]
out=dict(passed=True,actual_ips=m.ACTUAL,artifacts=m.artifact_binding,frames=len(rows),source_sha256=hashlib.sha256((O/'reticle-r4-main.S').read_bytes()).hexdigest(),rows=rows,
 boundaries={'input':'2A1E68 -> 25FB10','render_previous_OT':'2A1E6C -> 4ECFB0; OT13 at 4ED0EC -> 4F4900','rotate_and_clear':'2A1E80 -> 4F2070; 2A1E84 -> 4F4270','game_camera':'21D278 -> FDB0; then candidate update'},
 limits=['Native boundaries are explicitly scheduled; full coroutine/game-loop/GPU hardware is not emulated',('Actual production fragments used; later payload changes require rerun'if m.ACTUAL else'Final fragmented layout still requires root integration rerun')])
m.result_path('hud-r4-frame').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items()if k!='artifacts'},indent=2))
