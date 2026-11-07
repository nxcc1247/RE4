"""First live session: connect to Eden's gdbstub at boot (one connection for the whole run),
locate subsdk1 right after subsdk0, break in its _init, read back what it computed, detach.

  py probe_session.py [port]
"""
import struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import edengdb

INIT, G_BASE = 0x28, 0x20F0
port = int(sys.argv[1]) if len(sys.argv) > 1 else 6540
g = edengdb.Gdb(port=port)
print('connected, stop:', g.connect(timeout=180), flush=True)
mods, text = g.modules()
print(text.strip(), flush=True)
main = next(v for k, v in mods.items() if k.endswith('.nss') or k.lower().startswith('main'))
sub = main + 0x1CC0000 + 0x6F8000          # subsdk1 sits right after subsdk0 (unnamed modules are not listed)
head = g.read(sub, 12)
print(f'main={main:#x} subsdk1={sub:#x} head={head[8:12]}', flush=True)
assert head[8:12] == b'MOD0', 'subsdk1 not where expected'
g.break_at(sub + INIT)
stop = g.cont_wait(150)
print('stop at _init:', stop, flush=True)
if stop:
    r = g.regs()
    print(edengdb.fmt_regs(r), ' pc-sub =', hex(r['pc'] - sub), flush=True)
    g.clear(sub + INIT)
    g.break_at(r['x30'])                    # return address: _init has finished there
    stop2 = g.cont_wait(30)
    print('stop after _init:', stop2, flush=True)
    g.clear(r['x30'])
    base, ok, calls = struct.unpack('<QII', g.read(sub + G_BASE, 16))
    print(f'g_main_base={base:#x} (expected {main:#x}) g_main_ok={ok} g_init_calls={calls}', flush=True)
print('detach:', g.detach(), flush=True)
