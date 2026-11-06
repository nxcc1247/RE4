"""Replay the retail two-ID poll itself, simulating only Nintendo SDK controller reads and haptics."""
import struct,json,sys
from pathlib import Path
from input_verify import TwoPads, SRC, ns, R, release, W, driver, HERE, run_set
from unicorn import UC_HOOK_CODE
start=SRC.index('    for packet in packets:')
end=SRC.index('    self.native_axes=',start)
exec(SRC[:start]+"    self.actual_poll(packets)\n"+SRC[end:],ns)
class RealPoll(TwoPads):
 input=ns['input']
 def import_call(self,u,pc,size,data):
  if getattr(self,'inside',False):
   off=pc-self.b
   def ret(v=0):
    u.reg_write(R.UC_ARM64_REG_X0,v);u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
   x0=u.reg_read(R.UC_ARM64_REG_X0);x1=u.reg_read(R.UC_ARM64_REG_X1)
   if off==0x654540:
    who=self.get(x0,'I'); row=self.rows.get(who)
    self.trace_poll.append(('style',who,None if row is None else row[0]))
    ret(1<<row[0] if row else 0);return
   if off in (0x654550,0x654560,0x654570):
    who=self.get(x1,'I');style,l,r,alive,id=self.rows[who]
    assert off==(0x654550,0x654560,0x654570)[style]
    self.trace_poll.append(('read',who,style))
    buf=bytearray(40)
    struct.pack_into('<Q',buf,0,1)
    struct.pack_into('<4i',buf,16,*l,*r)
    struct.pack_into('<I',buf,32,((0x15 if style==2 else 1) if alive else 0))
    u.mem_write(x0,bytes(buf));ret();return
   if off==0x653c90:
    n=u.reg_read(R.UC_ARM64_REG_X2)
    u.mem_write(x0,bytes(u.mem_read(x1,n)));ret(x0);return
   if off in (0x4f7da0,0x4f7d90,0x4f7f60,0x4f80a0,0x654580,0x654590,0x6545a0,0x654490,0x6545b0,0x654510):
    ret();return
   if off in (0x221040,0x2214e0,0x221980):
    self.trace_poll.append(('normalizer',u.reg_read(R.UC_ARM64_REG_X3),hex(x1-self.b)))
  super().import_call(u,pc,size,data)
 def actual_poll(self,packets):
  pad_ids=self.nnctx+0x5000;haptic=self.nnctx+0x6000
  self.put(self.b+0xb26e60,'Q',pad_ids);self.put(self.b+0xb26e08,'Q',haptic)
  self.u.mem_write(haptic,bytes(1024));self.put(haptic,'B',1);self.put(haptic+0x190,'B',1)
  self.u.mem_write(pad_ids,struct.pack('<II',0,0x20))
  self.rows={([0,0x20][p[4]]):p for p in packets}
  self.trace_poll=[];self.inside=True
  self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_LR,self.ret)
  for j,v in enumerate((self.nnctx,0,self.nnout)):
   self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{j}'),v)
  try:self.bounded(0x220b40,self.ret-self.b)
  finally:self.inside=False
if __name__=='__main__':
 build=Path(sys.argv[1]); report={}
 for fixed in [False,True]:
  s=RealPoll(release,W,address=0x7100000000,rtld=0x7000000000);s.setup(fixed,build if fixed else None)
  for a,b in [(0,1),(1,2),(2,0)]:
   case=run_set(s,fixed,a,b)
   p=(a,(0,32767),(32767,0),1,0);q=(b,(0,0),(-32767,0),1,1)
   row=s.capture([p,q])
   report[str((fixed,a,b))]={'trace':s.trace_poll,'counterexample':row,'frames':case}
   print(fixed,a,b,row['native'],row['left_result'],row['right_published'],row['yaw_delta'],s.trace_poll)
 (HERE/('poll-'+build.name+'.json')).write_text(json.dumps(report,indent=2))

