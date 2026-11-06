"""Drive all three 1.0.2 normalizers with shared native output, the RPZ analog path and camera."""
from pathlib import Path
import inspect,textwrap,struct,sys,json,math,hashlib
from replay import driver, release, patches, W
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import arm64_const as R
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
HERE=Path(__file__).resolve().parent
RAM=0x30e0000
hooks=[0x22149c,0x22193c,0x221df0]
asm=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
body="\n".join(x.split("//",1)[0] for x in (HERE.parent/'input-safe.S').read_text(encoding="utf-8-sig").splitlines())
blob=bytes(asm.asm(body,addr=RAM)[0])
def pair(v):
 return tuple(v)
SRC=textwrap.dedent(inspect.getsource(driver.Camera.input))
lo=SRC.index("    self.u.mem_write(self.nn+0x10")
hi=SRC.index("    self.u.reg_write(reg.UC_ARM64_REG_X19,self.desc)",lo)
SRC=SRC[:lo]+'''    if self.scripted is None:
        packets=[(c['style'],c['left'],c['raw'],1,0)]
    else:packets=self.scripted
    for packet in packets:
        style,left,right,ok,who=packet[:5]
        output=self.nnout+(packet[5] if len(packet)>5 else 0)
        if output!=self.nnout:self.u.mem_write(output,bytes(64))
        self.u.mem_write(self.nn,bytes(64))
        self.u.mem_write(self.nn+0x10,struct.pack('<4i',*left,*right))
        self.put(self.nn+0x20,'I',(0x15 if style==2 else 1) if ok else 0)
        self.seed_registers()
        self.u.reg_write(reg.UC_ARM64_REG_LR,self.ret)
        for i,val in enumerate((self.nnctx,output,self.nn,who)):
            self.u.reg_write(getattr(reg,f'UC_ARM64_REG_X{i}'),val)
        self.bounded((0x221040,0x2214e0,0x221980)[style],self.ret-self.b)
    self.native_axes=struct.unpack('<4h',self.u.mem_read(self.nnout+0xc,8))
''' + SRC[hi:]
SRC=SRC.replace("super().input(axes,held,rx,mode,ry,invert)","driver.Camera.input(self,axes,held,rx,mode,ry,invert)")
SRC=SRC.replace("self.put(self.slot,'Q',self.desc)", "self.put(self.slot,'Q',self.desc+(0x180 if getattr(self,'foreign_slot',False) else 0))")
ns={'struct':struct,'reg':driver.reg,'driver':driver};exec(SRC,ns)
class TwoPads(driver.Camera):
 input=ns['input']
 def setup(self,fix,build=None):
  if build is None:images=patches
  else:
   import runpy
   tools=runpy.run_path(str(W.parent/'crm-p4-r2-test/prepare_external.py'))
   self._module_patches={}
   images={}
   j=json.loads((build/'manifest.json').read_bytes())
   for row in j['modules']:
    n=row['name'];data=(build/row['patch_file']).read_bytes()
    assert hashlib.sha256(data).hexdigest()==row['patch_sha256']
    images[n]=tools['patched'](release.paths[n].read_bytes(),data)
  for n,mod in [('main',self.b),('sdk',self.sdk),('subsdk0',self.sub),('rtld',self.rtld)]:
   if n=='main':self.u.mem_write(mod,bytes(images[n][:0x656000]))
   else:
    off=release.origins[n];end={'sdk':0x4e8000,'subsdk0':0x342000,'rtld':0x2000}[n]
    self.u.mem_write(mod+off,bytes(images[n][off:end]))
  if fix and build is None:
   self.u.mem_map(self.b+RAM,0x1000);self.u.mem_write(self.b+RAM,blob)
   for at in hooks:
    inst=struct.pack('<I',0x94000000|(((RAM-at)//4)&0x3ffffff))
    self.u.mem_write(self.b+at,inst)
  self.u.ctl_flush_tb()
  self.scripted=None;self.warm()
 def capture(self,packets):
  self.scripted=packets
  start=self.get(self.state+0x14,'f')
  point=self.render()
  data=bytes(self.u.mem_read(self.b+0xb2cc00,0x100))
  held=struct.unpack('<2i',self.u.mem_read(self.b+0xb2c7b0,8))
  return {'native':self.native_axes,'owner_current':struct.unpack_from('<Q',data)[0]==self.nnout,
       'descriptor_current':struct.unpack_from('<Q',data,0x10)[0]==self.desc,
       'snapshot_valid':struct.unpack_from('<I',data,0x28)[0],
       'merged_left':struct.unpack_from('<2i',data,0x20),'right_published':struct.unpack_from('<2i',data,0xe0),
       'right_raw_valid':struct.unpack_from('<I',data,0xec)[0],'epoch':struct.unpack_from('<I',data,0xc0)[0],
       'left_result':held,'yaw_delta':driver.step(self.get(self.state+0x14,'f')-start)}
def frames(s1,s2):
 def packet(style,left,right,ok,who): return (style,left,right,ok,who)
 for name,a,b in [
  ('primary_only',((9300,22800),(23300,-10900),1),None),
  ('idle',((0,0),(0,0),1),None),
  ('primary_and_inactive_other',((9300,22800),(23300,-10900),1),((1000,-7000),(-32767,0),0)),
  ('first_disconnected_second_alive',((9300,22800),(23300,-10900),0),((-9600,14000),(-19300,8000),1)),
  ('two_second_idle',((9300,22800),(23300,-10900),1),((0,0),(0,0),1)),
  ('two_right_cancel_left_moving',((0,32767),(32767,0),1),((0,0),(-32767,0),1)),
  ('two_simultaneous',((26000,-8000),(21400,-32000),1),((23000,17000),(28000,22000),1)),
  ('two_opposed',((20000,9000),(27000,-16000),1),((-20000,-9000),(-27000,16000),1)),
  ('two_idle',((0,0),(0,0),1),((0,0),(0,0),1)),
  ('disconnect_both',((32767,32767),(32767,32767),0),((-32768,-32768),(-32768,-32768),0)),
  ('unreported',None,None),
  ('reconnect',((-12000,15500),(21000,-7000),1),None),
 ]:
  reports=[]
  if a:reports.append(packet(s1,*a,0))
  if b:reports.append(packet(s2,*b,1))
  yield name,reports
def run_set(s,fix,s1,s2):
 out={}
 for name,packets in frames(s1,s2):
  row=s.capture(packets); nums=[p for p in packets if p[3]]
  if not nums:
   assert row['owner_current']==row['descriptor_current']==0 and row['snapshot_valid']==0 and row['left_result']==(0,0) and row['yaw_delta']==0,(name,row)
  elif len(nums)==1:
   assert row['owner_current'] and row['descriptor_current'] and row['snapshot_valid'] and row['merged_left']==nums[0][1] and row['right_published']==nums[0][2],(name,row)
  elif fix:
   assert row['merged_left']==row['native'][:2],(name,row)
   assert row['right_published']==tuple(max(-32767,x) for x in row['native'][2:]),(name,row)
   if name in ('two_second_idle','two_right_cancel_left_moving'): assert row['left_result']!=(0,0),(name,row)
   if name=='two_right_cancel_left_moving':assert row['yaw_delta']==0,(name,row)
   if name=='two_opposed':assert row['left_result']==(0,0) and abs(row['yaw_delta'])<1e-8,(name,row)
  out[name]=row
 return out
def owners(s,st):
 primary=(st,(0,26000),(22000,0),1,0)
 foreign=(st,(-32000,0),(-32767,0),1,1,0x100)
 other=s.capture([primary,foreign])
 assert not other['owner_current'] and not other['descriptor_current'] and not other['snapshot_valid'] and not other['right_raw_valid'],other
 s.foreign_slot=True
 descriptor=s.capture([primary])
 s.foreign_slot=False
 assert descriptor['owner_current'] and descriptor['descriptor_current'] and not descriptor['snapshot_valid'] and not descriptor['right_raw_valid'],descriptor
 fresh=s.capture([primary])
 assert fresh['snapshot_valid'] and fresh['merged_left']==(0,26000) and fresh['right_published']==(22000,0),fresh
 return {'foreign_output':other,'foreign_descriptor':descriptor,'fresh_poll':fresh}
if __name__=='__main__':
 out={'witness':{},'cases':{},'owners':{},'asm_sha256':hashlib.sha256(blob).hexdigest()}
 build=Path(sys.argv[1]) if len(sys.argv)>1 else None
 if build is not None:
  out['target_files']={row['name']:row['patch_sha256'] for row in json.loads((build/'manifest.json').read_bytes())['modules']}
 for fix in [False,True]:
  for b,rtld in [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]:
   s=TwoPads(release,W,address=b,rtld=rtld);s.setup(fix,build if fix else None)
   for st1 in range(3):
    for st2 in range(3):
     report=run_set(s,fix,st1,st2)
     out['cases'][str((fix,hex(b),st1,st2))]=report
     if (st1,st2)==(0,1) and b==0x7100000000:
      out['witness'][str(fix)]=report['two_right_cancel_left_moving']
    out['owners'][str((fix,hex(b),st1))]=owners(s,st1)
   print('passed',fix,hex(b),flush=True)
 print(json.dumps(out['witness'],indent=2))
 (HERE/(('hid-'+build.name+'.json') if build else 'hid-capture.json')).write_text(json.dumps(out,indent=2))

