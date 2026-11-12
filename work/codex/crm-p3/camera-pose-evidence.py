"""Reproduce P3 camera-only evidence from original flat image; no patches/device IO."""
from pathlib import Path
import hashlib, json, math, struct, sys
sys.path.insert(0, r"D:\RE4\work\codex\pydeps")
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
root=Path(__file__).parent
b=Path(r"D:\RE4\game\main_102_flat.bin").read_bytes()
sha=hashlib.sha256(b).hexdigest()
assert sha=="c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3"
cs=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
spans=[("QFPS offset output",0x188E0,0x18990),
       ("Offset and base consumption",0x18990,0x189E8),
       ("Collision query examples",0x18BA4,0x18C4C),
       ("Collision output default",0x18DB4,0x18DEC),
       ("QFPS caller",0x19CC4,0x19D88),
       ("Camera up reference",0x19F60,0x1A008),
       ("Camera mode processor",0x11F30,0x11F70),
       ("Input edge publication",0x260A98,0x260AD0),
       ("Aim yaw/body update",0x33E55C,0x33E5F0),
       ("Weapon relative angle input",0x33EC50,0x33ED10),
       ("Aim relative smoothing",0x33E69C,0x33E6B0)]
lines=["All addresses flat/module relative", "Original SHA256 "+sha]
for title,a,z in spans:
    lines += ["",title]
    for i in cs.disasm(b[a:z],a): lines.append(f"{i.address:08X} {i.bytes.hex(' '):11} {i.mnemonic:8} {i.op_str}")
(root/"camera-pose-evidence.asm.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
tables=[]
for base in (0xAE2AB0,0xAE3C38):
    for row in range(3):
        a=base+44*row
        f=list(struct.unpack_from("<11f",b,a))
        rec={"address":hex(a),"raw":b[a:a+44].hex(),"eye0":f[:3],"eye1":f[3:6],"target":f[6:9],"roll":f[9],"fovy":f[10]}
        if row==1:
            e0,e1,t=f[:3],f[3:6],f[6:9]
            new=[e1[j]+1.125*(e0[j]-e1[j])+(100 if j==1 else 0) for j in range(3)]
            rec["prototype_eye0"]=new
            rec["prototype_eye1"]=[e1[0],e1[1]+100,e1[2]]
            rec["prototype_target"]=[t[0],t[1]+100,t[2]]
            rec["neutral_table_forward_yaw"]=math.atan2(t[0]-e0[0],t[2]-e0[2])
            rec["horizontal_origin_distance_ratio"]=math.hypot(new[0],new[2])/math.hypot(e0[0],e0[2])
        tables.append(rec)
meta={"source_sha256":sha,"up_reference_6EAC6C":list(struct.unpack_from("<3f",b,0x6EAC6C)),
      "tables":tables,"hook_original_bytes":{hex(a):b[a:a+4].hex() for a in (0x19CCC,0x19CDC,0x260A9C,0x260AA0,0x11F48)}}
(root/"camera-pose-evidence.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"sha256":sha,"hooks":meta["hook_original_bytes"],"up":meta["up_reference_6EAC6C"],
                  "neutral": [r for r in tables if "prototype_eye0" in r]},indent=2))
