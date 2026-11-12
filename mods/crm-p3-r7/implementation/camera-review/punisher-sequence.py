"""Collect the actual FN57 registration, raised/ready and native release state."""
from pathlib import Path
import importlib.util
import struct

ROOT=Path(__file__).resolve().parents[2]/"crm-p3-r6"
path=ROOT/"preview-review"/"preview-r6-resource-probe.py"
sp=importlib.util.spec_from_file_location("punisher_motion_boundary",path)
model=importlib.util.module_from_spec(sp)
sp.loader.exec_module(model)
R=model.R


class Punisher(model.Ready):
    def __init__(self):
        self.key_held=True
        self.visited=set()
        super().__init__()
        self.w(self.weapon,struct.pack("<Q",0x2098800))
        self.w(0x2098800+0xa8,struct.pack("<Q",0x1e314))
        self.w(0x113176c,b"\x0a")
        self.call(0x33faf0)
        assert self.val(0x1265a28,"Q")==0x31cc60
    def _extern(self,u,pc,size,data):
        if pc in (0x33faf0,0x31cc60,0x31ce30,0x31ced8,0x31cee4,0x31dcb0,0x31dd1c,0x31dd30,
                  0x338230,0x338308,0x1e314):
            self.visited.add(pc)
        if pc==0x338230:
            return # execute the native held predicate, including object virtual read
        if pc==0x1e314 and u.reg_read(R.UC_ARM64_REG_LR) in (0x33830c,0x3382dc):
            u.reg_write(R.UC_ARM64_REG_X0,int(self.key_held))
            return
        return super()._extern(u,pc,size,data)
    def take(self,held):
        self.key_held=held
        self.w(0x124ec50,struct.pack("<Q",16 if held else 0))
        before=self.val(self.p+0x114,"I")
        self.native_hold()
        return before,self.val(self.p+0x114,"I")


def trace(frames):
    pawn=Punisher()
    states=[pawn.take(True) for _ in range(frames)]
    release=pawn.take(False)
    return dict(held=states,release=release,handlers=sorted(pawn.visited))


if __name__=="__main__":
    for n in (18,7,2):
        print(n,trace(n))
