"""Measure the real Npad normalizer and mapping output for a full angular grid."""
import math,json,sys,struct
from pathlib import Path
sys.dont_write_bytecode=True
from check_stick_pipeline import drv, package, OLD, WORK
class Sample(drv.Camera):
    snap=None
    def import_call(self,u,pc,size,data):
        if self.active_test and pc==self.b+0x260164:
            self.snap=list(struct.unpack("<2i2b",u.mem_read(self.mid,10)))
        return super().import_call(u,pc,size,data)
def main():
    s=Sample(package(OLD),WORK);rows=[]
    for style in (0,1,2):
        for radius in (0,3500,6000,10000,14500,16500,18500,20000,22500,24576,26000,27500,30000,32767):
            for deg in range(0,360,10):
                a=math.radians(deg);x,y=round(radius*math.cos(a)),round(radius*math.sin(a))
                s.command=dict(left=(x,y),raw=(x,y),style=style,invert=False,selector=0,alt=(0,0),stale=None,route="right")
                s.input()
                rows.append(dict(style=style,radius=radius,deg=deg,raw=[x,y],native=s.snap,mid=s.last_mid))
    out=Path(__file__).resolve().parent/"native-axis-grid.json";out.write_text(json.dumps(rows),encoding="utf-8")
    for radius in sorted(set(r["radius"] for r in rows)):
        rs=[r for r in rows if r["radius"]==radius and r["style"]==0]
        print(radius,"left, right, degrees: ",[(r["deg"],r["native"][:2],r["native"][2:]) for r in rs if r["deg"] in (0,30,50,90,140)],flush=True)
if __name__=="__main__":main()
