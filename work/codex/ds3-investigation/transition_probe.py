"""Read-only diagnostic: hand-layer weight at hook PC 0x319020 / continuation 0x319024.

Wraps the authored old fixture (probe_raise.py) without editing it. Native events are
recorded BEFORE delegating to super(), so register and memory state reflect the real
hook-time values (319024 sits AFTER the adjusted S0, 33E304 is the native pitch consumer).
No release/source patch is modified. Output is observation only, never an assertion.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
FIXTURE = Path('D:/RE4/work/codex/crm-p4-ds2/probe_raise.py')

spec = importlib.util.spec_from_file_location('probe_raise', FIXTURE)
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

HOOK_ENTRY = 0x319020   # patched B -> p4r1_hand_layer, then 319024
HOOK_CONT = 0x319024    # hook AFTER adjusted S0
NATIVE_PITCH = 0x33E304  # native common aim consumer (pitch delta in S3)
CONSUMER_ENTRY = 0x2B7E38   # native: X19 actor, X1 active context; reads context+E4
CONSUMER_EXIT = 0x2B8098    # after layer consumption
WATCHED = {HOOK_ENTRY, HOOK_CONT, NATIVE_PITCH}
JOINTS = ('right_hand', 'right_forearm', 'right_upper', 'chest', 'head')
PRODUCER_EPOCH = 0xB2C7E0  # native pitch producer epoch (read-only observation)
DT_PTR = 0xA4              # self.g+0xA4 -> float dt
instances = []
ABLATION = 'none'
BLEND_UNITS = 8.0
TRACE_FCV = False
DT = 1.0


def _smoothstep(t):
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def _f32(bits):
    return struct.unpack('<f', struct.pack('<I', bits & 0xFFFFFFFF))[0]


class TransitionAudit(p.fire.Fire):
    def __init__(self, *args, **kwargs):
        args = list(args)
        args[1] = DT
        # Constructor invokes hooks before subclass state exists; guard with collecting.
        self.collecting = False
        self.transition_events = []
        self.filter_events = []
        self.ablation_count = 0
        # Host-side diagnostic shadow state for smooth-backlog (never native state).
        self.sb_ticket = None
        self.sb_epoch = None
        self.sb_backlog = 0.0
        self.sb_age = 0.0
        self.sb_captured = False
        self.sb_finished = False
        self.sb_missed = False
        self.sb_prev_ready = False
        self.sb_applied = 0
        # smooth-consumer host shadow state (per hand ticket; observation only).
        self.sc_ticket = None
        self.sc_prev_clip = None
        self.sc_captured = False
        self.sc_backlog = 0.0
        self.sc_epoch = None
        self.sc_age = 0.0
        self.sc_restore = None           # (context, original_value) pending restore
        self.sc_applied = 0
        self.sc_calls = 0
        self.consumer_events = []
        self.fcv_reads = []
        self.fcv_contexts = set()
        self.fcv_hooks = []
        super().__init__(*args, **kwargs)
        self.arm_symbols = {}
        if ABLATION == 'arm':
            asm = p.load('ds3_assembler', p.P4/'asm_util.py')
            origin = 0x2c00000
            source = Path(__file__).with_name('consumer-smooth.S').read_text('utf-8-sig')
            code, self.arm_symbols = asm.assemble([source], origin)
            self.u.mem_map(origin, 0x4000)
            self.w(origin, code)
            for pc, label, instruction in (
                (0x2b7e38, 'ds3_weight_first', 'ldr s0,[x1,#0xe4]'),
                (0x2b7ec4, 'ds3_weight_second', 'ldr s0,[x8,#0xe4]')):
                original, _ = asm.assemble([instruction], pc)
                assert self.r(pc, 4) == original, hex(pc)
                delta = self.arm_symbols[label]-pc
                self.w(pc, struct.pack('<I',0x14000000|((delta//4)&0x3ffffff)))
            self.w(0xb2cff0, bytes(16))
            self.u.ctl_flush_tb()
        instances.append(self)

    def _extern(self, u, pc, n, d):
        if pc == getattr(self, 'arm_symbols', {}).get('ds3_weight_filter'):
            self.ablation_count += 1
        if TRACE_FCV and getattr(self, 'collecting', False) and pc == HOOK_ENTRY:
            self._watch_fcv()
        if getattr(self, 'collecting', False) and self.val(0xb2cf60, 'I'):
            if ABLATION == 'zero-layer' and pc == HOOK_CONT:
                u.reg_write(p.h.reg.UC_ARM64_REG_S0, 0)
                self.ablation_count += 1
            if ABLATION == 'no-world' and pc == self.cs['r9_apply_world']:
                # Return BEFORE the leaf routine's first instruction; it owns no stack frame.
                u.reg_write(p.h.reg.UC_ARM64_REG_PC, u.reg_read(p.h.reg.UC_ARM64_REG_LR))
                self.ablation_count += 1
                return
        if getattr(self, 'collecting', False) and ABLATION == 'smooth-backlog' \
                and pc == HOOK_CONT:
            applied = self._smooth_backlog(u)
            if applied is not None:
                row = dict(frame=self.elapsed, pc=hex(pc), **applied)
                self.filter_events.append(row)
        if getattr(self, 'collecting', False) and ABLATION == 'smooth-consumer' \
                and pc in (CONSUMER_ENTRY, CONSUMER_EXIT):
            row = self._smooth_consumer(u, pc)
            if row is not None:
                self.consumer_events.append(row)
        if getattr(self, 'collecting', False) and pc in WATCHED:
            reg = p.h.reg
            rd = u.reg_read
            s0 = rd(reg.UC_ARM64_REG_S0)
            row = dict(frame=self.elapsed, pc=hex(pc),
                       lr=hex(rd(reg.UC_ARM64_REG_LR)),
                       s0=_f32(s0),
                       x0=hex(rd(reg.UC_ARM64_REG_X0)),
                       s3_pitch_delta=_f32(rd(reg.UC_ARM64_REG_S3)) if pc == NATIVE_PITCH else None)
            try:
                row['control28'] = self.val(self.control + 0x28, 'f')
                row['saved_seed_s0_3c'] = self.val(p.h.S0 + 0x3c, 'f')
                row['layer_blend_b2cf68'] = self.val(0xb2cf68, 'f')
                row['hand_layer_ticket_b2cf60'] = self.val(0xb2cf60, 'I')
                row['phase_s0_18'] = self.val(p.h.S0 + 0x18, 'I')
                row['manual_s0_4c'] = self.val(p.h.S0 + 0x4c, 'I')
                row['owner_s0'] = self.val(p.h.S0, 'Q')
                row['quat_s0_58'] = list(struct.unpack('<4f', self.r(p.h.S0 + 0x58, 16)))
                row['state'] = list(self.r(self.p+0x114, 4))
            except Exception as exc:  # observation only, never abort the run
                raise RuntimeError('incomplete transition observation') from exc
            self.transition_events.append(row)
        # Delegate AFTER recording so native semantics are unchanged.
        return super()._extern(u, pc, n, d)

    def _watch_fcv(self):
        from unicorn import UC_HOOK_MEM_READ
        context = self.val(self.p+0x320, 'Q')
        if not context or context in self.fcv_contexts:
            return
        self.fcv_contexts.add(context)
        def read(uc, access, address, size, value, data):
            self.fcv_reads.append(dict(frame=self.elapsed,
                pc=hex(uc.reg_read(p.h.reg.UC_ARM64_REG_PC)),
                context=hex(context), address=hex(address), size=size,
                weight=self.val(context+0xe4, 'f'),
                state=list(self.r(self.p+0x114, 4)), clip_time=self.val(self.p+0x2fc, 'f')))
        self.fcv_hooks.append(self.u.hook_add(UC_HOOK_MEM_READ, read,
            begin=context+0xe4, end=context+0xe7))

    def _smooth_consumer(self, u, pc):
        """Filter the signed layer weight actually read by the native consumer.

        Host shadow only: never touches native control state or the signed weight
        at *[B27DC0]+8. Returns an observation row (or None when idle).
        """
        reg = p.h.reg
        x19 = u.reg_read(reg.UC_ARM64_REG_X19)
        if pc == CONSUMER_EXIT:
            if x19 == self.p and self.sc_restore is not None:
                ctx, orig = self.sc_restore
                self._write_f32(ctx + 0xe4, orig)
                self.sc_restore = None
            return None

        # CONSUMER_ENTRY
        if x19 != self.p:
            return None
        ctx = self.val(self.p + 0x320, 'Q')
        if not ctx or u.reg_read(reg.UC_ARM64_REG_X1) != ctx:
            return None
        ticket = self.val(p.h.S0 + 0x1c, 'I')
        owner = self.val(p.h.S0, 'Q')
        state = list(self.r(self.p + 0x114, 4))
        phase = self.val(p.h.S0 + 0x18, 'I')
        manual = self.val(p.h.S0 + 0x4c, 'I')
        if (not ticket or ticket != self.val(0xb2cf60, 'I')
                or owner != self.p or state[0:2] != [0, 6]):
            return None

        # Pending restore from a previous uncorrected entry must not leak across.
        assert self.sc_restore is None, 'double pending consumer restore'

        if ticket != self.sc_ticket:
            self.sc_ticket = ticket
            self.sc_prev_clip = None
            self.sc_captured = False
            self.sc_backlog = 0.0
            self.sc_epoch = None
            self.sc_age = 0.0

        clip = self.val(self.p + 0x2fc, 'f')
        timing = clip
        if math.isfinite(clip):
            if (self.sc_prev_clip is not None and clip < self.sc_prev_clip
                    and not self.sc_captured
                    and state[2:] == [1, 4] and phase == 4 and manual != 0):
                lwptr = self.val(0xB27DC0, 'Q')
                layer_signed = self.val(lwptr + 8, 'f') if lwptr else 0.0
                self.sc_captured = True
                self.sc_backlog = layer_signed
                self.sc_epoch = self.val(PRODUCER_EPOCH, 'I')
                self.sc_age = 0.0
            self.sc_prev_clip = clip

        self.sc_calls += 1
        input_w = self.val(ctx + 0xe4, 'f')
        event = dict(frame=self.elapsed, pc=hex(pc), ticket=ticket,
                     epoch=self.sc_epoch, age=self.sc_age,
                     backlog=self.sc_backlog, timing=timing,
                     input=input_w, output=input_w, applied=False)

        if not self.sc_captured:
            return event
        if state[2:] not in ([1, 4], [1, 0], [1, 1]):
            self.sc_age = BLEND_UNITS
            return event
        epoch = self.val(PRODUCER_EPOCH, 'I')
        if epoch != self.sc_epoch:
            dt = self.val(self.g + DT_PTR, 'f')
            if not (math.isfinite(dt) and dt > 0.0):
                dt = 0.0
            self.sc_age = min(self.sc_age + dt, BLEND_UNITS)
            self.sc_epoch = epoch
        event.update(age=self.sc_age, epoch=self.sc_epoch)
        if self.sc_age >= BLEND_UNITS:
            return event

        frac = _smoothstep(self.sc_age / BLEND_UNITS)
        layer_signed = self.val(self.val(0xB27DC0, 'Q') + 8, 'f')
        signed_input = math.copysign(input_w, layer_signed)
        # A genuine input reversal cancels the pending same-direction backlog.
        if signed_input * self.sc_backlog < 0.0:
            self.sc_backlog = 0.0
            event.update(output=input_w, abandoned=True)
            return event
        proposed = signed_input - self.sc_backlog * (1.0 - frac)
        if proposed * signed_input < 0.0:
            proposed = 0.0
        if abs(abs(proposed) - input_w) > 1e-9:
            self.sc_restore = (ctx, input_w)
            self._write_f32(ctx + 0xe4, abs(proposed))
            self.sc_applied += 1
            event.update(output=abs(proposed), applied=True)
        return event

    def _write_f32(self, addr, value):
        self.u.mem_write(addr, struct.pack('<f', value))

    def _smooth_backlog(self, u):
        """Ease ONLY the accumulated pre-ready pitch backlog at HOOK_CONT.

        Returns a dict for the filter event on calls that touched S0 (or captured),
        None when the gate was not satisfied. Native control28 / pitch state are
        never modified; only the adjusted S0 slot is rewritten after the hook.
        """
        reg = p.h.reg
        ticket = self.val(0xb2cf60, 'I')
        if not ticket:
            return None
        phase = self.val(p.h.S0 + 0x18, 'I')
        manual = self.val(p.h.S0 + 0x4c, 'I')
        state = list(self.r(self.p + 0x114, 4))
        is_ready = state[2:] == [1, 0]

        # A ticket change resets shadow state (new capture window).
        if ticket != self.sb_ticket:
            self.sb_ticket = ticket
            self.sb_epoch = None
            self.sb_backlog = 0.0
            self.sb_age = 0.0
            self.sb_captured = False
            self.sb_finished = False
            self.sb_missed = False
            self.sb_prev_ready = False

        # Detect "ready edge seen but gate missed" so we never latch late.
        if is_ready and not self.sb_prev_ready and not (
                phase == 4 and manual != 0):
            if not self.sb_captured and not self.sb_missed:
                self.sb_missed = True

        cur = _f32(u.reg_read(reg.UC_ARM64_REG_S0))
        event = dict(ticket=ticket, phase=phase, manual=manual,
                     epoch=self.sb_epoch, age=self.sb_age,
                     backlog=self.sb_backlog, input=cur,
                     captured=self.sb_captured, finished=self.sb_finished,
                     missed=self.sb_missed, applied=False)

        gate = (phase == 4 and manual != 0)
        if self.sb_missed:
            self.sb_prev_ready = is_ready
            return event if event['captured'] else None
        if not gate:
            self.sb_prev_ready = is_ready
            return None

        # Capture only on the FIRST actual rising edge of [1,0] for this ticket.
        if not self.sb_captured:
            if not (is_ready and not self.sb_prev_ready):
                self.sb_prev_ready = is_ready
                return None
            self.sb_captured = True
            self.sb_epoch = self.val(PRODUCER_EPOCH, 'I')
            self.sb_age = 0.0
            # Record current adjusted S0 as backlog. If no pending input was
            # accumulated, backlog is zero by construction (no intentional delay).
            self.sb_backlog = cur
            self.sb_prev_ready = is_ready
            event.update(epoch=self.sb_epoch, age=self.sb_age,
                         backlog=self.sb_backlog, captured=True,
                         output=cur)
            # Apply age-zero correction on THIS activation call as well.
            # Returning here would leave the very first discontinuity intact.

        # Subsequent same-epoch calls do NOT advance; new epoch advances by dt.
        if self.sb_finished:
            self.sb_prev_ready = is_ready
            return None

        epoch = self.val(PRODUCER_EPOCH, 'I')
        if epoch != self.sb_epoch:
            dt = self.val(self.g + DT_PTR, 'f')
            if not (math.isfinite(dt) and dt > 0.0):
                dt = 0.0
            self.sb_age = min(self.sb_age + dt, BLEND_UNITS)
            self.sb_epoch = epoch

        frac = _smoothstep(self.sb_age / BLEND_UNITS)
        output = cur - self.sb_backlog * (1.0 - frac)
        if abs(output - cur) > 1e-9:
            u.reg_write(reg.UC_ARM64_REG_S0,
                        struct.unpack('<I', struct.pack('<f', output))[0])
            self.sb_applied += 1
            event['applied'] = True
        if self.sb_age >= BLEND_UNITS:
            self.sb_finished = True

        self.sb_prev_ready = is_ready
        event.update(epoch=self.sb_epoch, age=self.sb_age,
                     backlog=self.sb_backlog, output=output,
                     finished=self.sb_finished)
        return event


def vector_accel(rows, joint, ready):
    """Per-joint displacement-vector acceleration; peak in ready +/-4 window."""
    series = []
    for r in rows:
        j = (r.get('joints') or {}).get(joint)
        if j:
            series.append((r['frame'], tuple(j)))
    per_frame = []
    for i in range(2, len(series)):
        (_, a), (_, b), (_, c) = series[i - 2], series[i - 1], series[i]
        d1 = [b[k] - a[k] for k in range(3)]
        d2 = [c[k] - b[k] for k in range(3)]
        per_frame.append(dict(frame=series[i][0], accel=math.dist(d1, d2)))
    if not per_frame:
        return dict(joint=joint, per_frame=[], peak=None, peak_frame=None,
                    window_defined=ready is not None, window_frames=[])
    if ready is not None:
        window = [x for x in per_frame if ready - 4 <= x['frame'] <= ready + 4]
    else:
        window = per_frame
    peak = max(window, key=lambda x: x['accel']) if window else None
    return dict(joint=joint, per_frame=per_frame,
                peak=peak['accel'] if peak else None,
                peak_frame=peak['frame'] if peak else None,
                window_defined=ready is not None,
                window_frames=[x['frame'] for x in window])


def main():
    global ABLATION, TRACE_FCV, DT
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', required=True,
                    choices=['quiet', 'up', 'down', 'right', 'late-up', 'after-ready', 'shotgun-up', 'smg-up'])
    ap.add_argument('--frames', type=int, default=26)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--bundle', default='D:/RE4/mods/crm-p4-ds2')
    ap.add_argument('--ablation',
                    choices=['none', 'zero-layer', 'no-world', 'smooth-backlog',
                             'smooth-consumer', 'arm'],
                    default='none')
    ap.add_argument('--blend-units', type=float, default=8.0)
    ap.add_argument('--trace-fcv', action='store_true')
    ap.add_argument('--dt', type=float, default=1.0)
    a = ap.parse_args()
    ABLATION = a.ablation
    TRACE_FCV = a.trace_fcv
    DT = a.dt
    if not (math.isfinite(DT) and 0 < DT <= 4):
        ap.error('--dt must be finite in (0,4]')
    p.CASES['after-ready'] = (19,24)
    global BLEND_UNITS
    BLEND_UNITS = a.blend_units
    if ABLATION in ('smooth-backlog', 'smooth-consumer'):
        if not (math.isfinite(BLEND_UNITS) and BLEND_UNITS > 0.0):
            ap.error('--blend-units must be a positive finite duration')

    mapping = {
        'quiet':      dict(case='quiet',     weapon='wep01', axis='y', direction=63),
        'up':         dict(case='sustained', weapon='wep01', axis='y', direction=63),
        'down':       dict(case='sustained', weapon='wep01', axis='y', direction=-63),
        'right':      dict(case='sustained', weapon='wep01', axis='x', direction=63),
        'late-up':    dict(case='f16-19',    weapon='wep01', axis='y', direction=63),
        'after-ready':dict(case='after-ready', weapon='wep01', axis='y', direction=63),
        'shotgun-up': dict(case='sustained', weapon='wep07', axis='y', direction=63),
        'smg-up':     dict(case='sustained', weapon='wep11', axis='y', direction=63),
    }[a.case]

    p.fire.Fire = TransitionAudit
    pkg = p.setup(Path(a.bundle))
    result = p.run(mapping['case'], pkg, weapon=mapping['weapon'],
                   direction=mapping['direction'], frames=a.frames,
                   axis=mapping['axis'])
    inst = instances[-1]
    events = inst.transition_events
    assert events, 'No native observations captured'
    filter_events = inst.filter_events
    ready = result.get('ready')
    rows = result.get('rows') or []
    metrics = {j: vector_accel(rows, j, ready) for j in JOINTS}
    pkg_meta = getattr(pkg, 'meta', None)
    out = dict(
        case=a.case, mapped=mapping,
        dt=DT, package_meta=pkg.meta,
        ablation=ABLATION, ablation_count=inst.ablation_count,
        blend_units=(BLEND_UNITS
                     if ABLATION in ('smooth-backlog', 'smooth-consumer') else None),
        smooth_backlog_applied=inst.sb_applied,
        smooth_consumer_applied=inst.sc_applied,
        smooth_consumer_calls=inst.sc_calls,
        consumer_events=inst.consumer_events,
        frames=a.frames, ready=ready, first=result.get('first'),
        meta=dict(script=str(Path(__file__).resolve()), bundle=a.bundle,
                  script_sha256=SCRIPT_SHA256,
                  bundle_manifest_sha256=hashlib.sha256((Path(a.bundle)/'manifest.json').read_bytes()).hexdigest(),
                  fixture=str(FIXTURE),
                  manifest_sha256=(pkg_meta.get('manifest_sha256')
                                   if isinstance(pkg_meta, dict) else None)),
        events=events,
        filter_events=filter_events,
        fcv_reads=inst.fcv_reads,
        joint_vector_accel=metrics,
        rows=rows,
        note='Observations only; no hardware reproduction or success is asserted.',
    )
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(out, indent=1, allow_nan=False) + '\n', encoding='utf-8')
    print(a.case, 'ready=', ready, 'first=', result.get('first'),
          'events=', len(events), 'out=', a.output)


if __name__ == '__main__':
    main()
