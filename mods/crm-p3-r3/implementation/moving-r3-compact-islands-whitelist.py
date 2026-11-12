"""Select a compact 49-slot recommendation from audited, unallocated candidates."""
from pathlib import Path
import hashlib,json
O=Path(__file__).resolve().parent
audit=json.loads((O/'moving-r3-compact-islands-audit.json').read_text())
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()==audit['original_main_sha256']
byaddr={r['start']:r for r in audit['candidates'] if r['eligible']}
offsets=sorted(byaddr)
_,index=min((offsets[i+48]-offsets[i],i) for i in range(len(offsets)-48))
selected=offsets[index:index+49]
rows=[]
for a in selected:
    r=byaddr[a]
    assert raw[a-4:a]==bytes.fromhex('c0035fd6')
    assert raw[a:a+12]==bytes(12) and (a+12)%16==0
    assert not r['hits'] and r['next_entry_reference_confirmed']
    rows.append({'flat_offset':a,'flat_hex':f'0x{a:X}','ips_offset':a+0x100,
        'bytes':12,'original_hex':raw[a:a+12].hex(),
        'original_sha256':hashlib.sha256(raw[a:a+12]).hexdigest(),
        'preceding_ret_offset':a-4,'preceding_ret_hex':raw[a-4:a].hex(),
        'next_entry':a+12,'next_entry_reference_evidence':r['entry_refs'],
        'next_instructions':r['next_instructions'],
        'context_start':a-16,'context_end':a+44,'context_hex':raw[a-16:a+44].hex(),
        'context_sha256':hashlib.sha256(raw[a-16:a+44]).hexdigest()})
out={'status':'AUDITED_CANDIDATE_WHITELIST_NOT_ALLOCATION',
     'original_main_sha256':audit['original_main_sha256'],
     'build_id':audit['build_id'],'count':49,'raw_capacity':588,
     'payload_capacity_if_two_instructions_and_B_per_slot':392,
     'first':selected[0],'last':selected[-1],'span_including_last':selected[-1]+12-selected[0],
     'offsets':selected,'slots':rows,
     'range_note':'B.cond/CBZ/CBNZ/literal ±1MiB; TBZ/TBNZ only ±32KiB. Reassemble each instruction at its physical slot PC and range-check all targets.',
     'integration_requirements':['Only selected12-byte zero intervals may be written; RET/next entry/context retained byte-exact',
       'No source instruction copied with stale PC-relative offsets; local labels/literals mapped to actual physical slot PCs',
       'Each nonterminal payload chunk requires B to next slot; do not fall into the native function after padding',
       'Final native branches/calls use true main-relative address and preserve LR according to helper ABI',
       'Ordinary UDF gaps are text bytes already in original RX segment; no segment expansion required',
       'Parent owns exact final allocation, patch conflict check, integrated real-instruction regression and rollback'],
     'limits':audit['limits']}
(O/'moving-r3-compact-islands-whitelist.json').write_text(json.dumps(out,indent=2)+'\n')
text=f'''R3 main text gap recommendation (no allocation/build/deployment here)

Full original main SHA256: {audit['original_main_sha256']}
Original text [0,0x{audit['text_size']:X}), flags0x3F; existing RX bytes.
Full Capstone pass reached0x{audit['last_capstone_end']:X}; {audit['full_text_capstone_instructions_or_data']} items,
including{audit['skipdata_items']} skipped data items. Scanned{audit['dynsym_count']} dynsym and
{audit['relocation_count']} RELA records plus all aligned u64/u32 values in full flat.
References checked: direct B/BL/conditional/test branches, ADR, literal loads,
and bounded96-byte ADRP/ADR/move/add/sub/memory propagation over entire text.

62 candidates [0x2B0000,0x2C0000) pass: exact RET followed by12 zero bytes,
next16-aligned non-UDF instruction, independent entry references, zero audited
reference intersections. Entry evidence is direct call/tail branch or original
RELATIVE relocation/vtable pointer. 35 next entries have explicit BL references;
the remaining27 have relocation/pointer/tail-branch evidence in audit JSON.

Recommend densest49 candidates: 0x{selected[0]:X}..0x{selected[-1]+12:X};588 raw bytes,
392 instruction/data payload bytes if each12-byte slot carries8 bytes+B chain.
This is a whitelist recommendation, not an allocation. Per-slot original12 bytes,
preceding RET, next32 bytes,60-byte context hash, and entry xrefs are in JSON.

{', '.join(f'0x{a:X}' for a in selected)}

Important: TBZ/TBNZ have only ±32KiB range. The49-slot span is36556 bytes, so
not every arbitrary TBZ pair fits. The ground helper's tests occur after its
prologue; actual mapped exit distances must be checked by the fragmenter.
B.cond/CBZ/CBNZ/literals ±1MiB and B/BL ±128MiB cover this region.
Do not assemble a contiguous blob then scatter raw PC-relative instruction bytes.
Every branch/literal/ADR target must be encoded against its final physical PC.

Unknown/limits: finite straight-line propagation is not whole-program proof of
every computed indirect or relative jump-table target; runtime-generated pointers
are not exhaustively excluded. Static evidence strongly identifies alignment
padding, but no hardware trace of all original routines has been collected.
No function-unwind metadata is added by this whitelist. Parent owns final code
integration and preservation tests; no package or original bytes were changed.
'''
(O/'moving-r3-compact-islands-report.txt').write_text(text)
print(json.dumps({k:v for k,v in out.items() if k not in ('slots','offsets')},indent=2))
