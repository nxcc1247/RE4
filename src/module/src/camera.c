// Smooth gameplay camera, run once per frame at the shared post-collision exit of the
// native camera (main 0x19CE0 -> P4R1 -> 0x290B1C -> module).
//
// v8, rebuilt from what Eden showed when tested directly (TAS + screen capture, docs):
//  * In a corner there is only 25-30 cm behind Leon. Every earlier version, and DS4 itself, put
//    the eye on the line from the shoulder pivot back to the wanted eye, so it ended up inside
//    Leon's jacket and flicked between "ear + gun" and "inside the sleeve" as he moved.
//    Now the boom keeps its direction round Leon (azimuth) but tilts upward, over the head,
//    until there is room for it; it comes back down slowly once the room is there.
//  * Blends happen only on events: aim on/off and teleports or pauses. Aim rotation (stick or
//    gyro) is followed exactly; the old prediction-error cut test fired on fast gyro flicks and
//    turned them into a lagging swing. Following keeps a large-break safety net.
//  * The first aim frame carries a garbage pose: the previous picture is held for it.
//
// Frame layout (native, local to the base matrix at +0x58; local x is Leon's left, z forward,
// Leon on x = 0):
//   +0x08 eye after native collision   +0x14 target out (P4R1 moves it with the eye when aiming)
//   +0x28 wanted eye                   +0x34 collision pivot   +0x40 wanted target
#include "camera.h"

#ifndef CRM_V11_CAMERA
#define CRM_V11_CAMERA 0    // candidate only: narrow-room stability changes
#endif

typedef struct { float x, y, z; } v3;

static inline v3 mk(float x, float y, float z) { v3 r = {x, y, z}; return r; }
static inline v3 add(v3 a, v3 b) { return mk(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline v3 sub(v3 a, v3 b) { return mk(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline v3 mul(v3 a, float s) { return mk(a.x * s, a.y * s, a.z * s); }
static inline float dot(v3 a, v3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline float len(v3 a) { return __builtin_sqrtf(dot(a, a)); }
static inline float minf(float a, float b) { return a < b ? a : b; }
static inline float maxf(float a, float b) { return a > b ? a : b; }
static inline float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
static inline int finite3(v3 a) { float s = a.x + a.y + a.z; return s == s && s - s == 0.0f; }

#if CRM_V11_CAMERA
static inline float smoothstep01(float u)
{
    u = clampf(u, 0.0f, 1.0f);
    return u * u * (3.0f - 2.0f * u);
}

// 1 below `full`, 0 above `zero`, C1 at both ends. Used for compact-camera gates:
// a hard Boolean here switches the whole framing when a wall crosses one millimetre.
static inline float fade_down(float v, float full, float zero)
{
    return smoothstep01((zero - v) / (zero - full));
}

// Smallest distance between the sight line (forward segment) and Leon's vertical body axis, in
// local units. The body samples run from the hips to the head, on the local origin (x = 0,
// z = 0) where the aim camera puts Leon's head too. Used by the knife stance below.
static float body_gap(v3 e, v3 t, float head_y)
{
    v3 d = sub(t, e);
    float dd = dot(d, d);
    if (!(dd > 1.0f))
        return 1e30f;
    float worst = 1e30f;
    for (int k = 0; k < 4; k++) {
        v3 p = mk(0.0f, head_y * (0.45f + 0.1833333f * (float)k), 0.0f);
        v3 v = sub(p, e);
        float u = clampf(dot(v, d) / dd, 0.0f, 1.0f);
        float g = len(sub(v, mul(d, u)));
        if (g < worst)
            worst = g;
    }
    return worst;
}
#endif

// ---- small math (no libm in the module) ----
#define PI_F 3.14159265f
static float wrap_pi(float a)
{
    while (a > PI_F) a -= 2.0f * PI_F;
    while (a < -PI_F) a += 2.0f * PI_F;
    return a;
}

float crm_sinf(float x)
{
    x = wrap_pi(x);
    // fold to [-pi/2, pi/2] where the odd polynomial is accurate
    if (x > PI_F * 0.5f) x = PI_F - x;
    else if (x < -PI_F * 0.5f) x = -PI_F - x;
    float x2 = x * x;
    return x * (1.0f + x2 * (-1.0f / 6 + x2 * (1.0f / 120 + x2 * (-1.0f / 5040 + x2 * (1.0f / 362880 - x2 / 39916800.0f)))));
}

float crm_cosf(float x) { return crm_sinf(x + PI_F * 0.5f); }

// exp(-w) for w in [0, 4]: halve until small, series, then square back
float crm_expneg(float w)
{
    int n = 0;
    while (w > 0.125f && n < 8) { w *= 0.5f; n++; }
    float r = 1.0f - w * (1.0f - w * (0.5f - w * (1.0f / 6 - w * (1.0f / 24 - w / 120.0f))));
    while (n--) r *= r;
    return r;
}

float crm_atan2f(float y, float x)
{
    float ax = x < 0 ? -x : x, ay = y < 0 ? -y : y;
    if (ax == 0.0f && ay == 0.0f)
        return 0.0f;
    float a = ax > ay ? ay / ax : ax / ay;   // in [0, 1]
    // reduce further to |t| <= tan(pi/12) for a short series: atan(a) = pi/6 + atan((a - k)/(1 + k a))
    float base = 0.0f;
    if (a > 0.267949192f) {
        const float k = 0.577350269f;          // tan(pi/6)
        a = (a - k) / (1.0f + k * a);
        base = PI_F / 6.0f;
    }
    float a2 = a * a;
    float r = base + a * (1.0f + a2 * (-1.0f / 3 + a2 * (1.0f / 5 + a2 * (-1.0f / 7 + a2 * (1.0f / 9)))));
    if (ay > ax) r = PI_F * 0.5f - r;
    if (x < 0) r = PI_F - r;
    return y < 0 ? -r : r;
}

static v3 ld(const uint8_t *p) { const float *f = (const float *)p; return mk(f[0], f[1], f[2]); }
static void st(uint8_t *p, v3 v) { float *f = (float *)p; f[0] = v.x; f[1] = v.y; f[2] = v.z; }

// 3x4 row-major, translation in column 3 (verified against native 0x279A30)
static v3 xf(const float *m, v3 v)
{
    return mk(m[0] * v.x + m[1] * v.y + m[2] * v.z + m[3],
              m[4] * v.x + m[5] * v.y + m[6] * v.z + m[7],
              m[8] * v.x + m[9] * v.y + m[10] * v.z + m[11]);
}

static v3 rot(const float *m, v3 v)
{
    return mk(m[0] * v.x + m[1] * v.y + m[2] * v.z, m[4] * v.x + m[5] * v.y + m[6] * v.z, m[8] * v.x + m[9] * v.y + m[10] * v.z);
}

static int inv_xf(const float *m, v3 w, v3 *out)
{
    float a = m[0], b = m[1], c = m[2], d = m[4], e = m[5], f = m[6], g = m[8], h = m[9], i = m[10];
    float A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g;
    float det = a * A + b * B + c * C;
    if (det > -1e-12f && det < 1e-12f)
        return 0;
    float k = 1.0f / det;
    v3 p = sub(w, mk(m[3], m[7], m[11]));
    *out = mk((A * p.x + (c * h - b * i) * p.y + (b * f - c * e) * p.z) * k,
              (B * p.x + (a * i - c * g) * p.y + (c * d - a * f) * p.z) * k,
              (C * p.x + (b * g - a * h) * p.y + (a * e - b * d) * p.z) * k);
    return finite3(*out);
}

// spherical coordinates around the up axis (y)
typedef struct { float yaw, pitch, r; } sph;

static sph to_sph(v3 v)
{
    sph s;
    float h = __builtin_sqrtf(v.x * v.x + v.z * v.z);
    s.r = len(v);
    s.yaw = crm_atan2f(v.x, v.z);
    s.pitch = crm_atan2f(v.y, h);
    return s;
}

static v3 from_sph(sph s)
{
    float cp = crm_cosf(s.pitch);
    return mk(s.r * cp * crm_sinf(s.yaw), s.r * crm_sinf(s.pitch), s.r * cp * crm_cosf(s.yaw));
}

// u = 0 -> a, u = 1 -> b; yaw along the shorter way round
static sph sph_mix(sph a, sph b, float u)
{
    sph s;
    s.yaw = a.yaw + wrap_pi(b.yaw - a.yaw) * u;
    s.pitch = a.pitch + (b.pitch - a.pitch) * u;
    s.r = a.r + (b.r - a.r) * u;
    return s;
}

static struct {
    int valid;
    uint64_t tick;
    v3 fin_eye_w, fin_tgt_w;// previous final pose (world), without the v1.1 knife offset
    v3 disp_pivot;          // pivot used for the picture last frame (world)
    int was_aim, aim_frames, pending, follow_guard;
    float pull, pull_v;
    float native_len, native_vel; // v1.1: smoothed native follow boom length and outward velocity
    int native_active;            // v1.1: recovery/hysteresis state until native_len catches up
    float lift, lift_goal;  // boom tilt above the native elevation (radians), and its goal
    int lift_hold, lift_snap;
    // orbit blend of an event: remaining weight (1 at the event, eased to 0 over `dur` frames)
    float blend, blend_t, dur;
    v3 from_pivot, from_rel, from_trel;
    // wanted pose history in world space (following only: large-break safety net)
    v3 w_eye1, w_eye2, w_tgt1, w_tgt2;
    int hist;
    // following: the native framing itself switches in one frame now and then (boom length and
    // target offset jump, e.g. when Leon stops). Ease such a switch out over a few frames.
    float last_ln;
    v3 last_toff;
    int have_last, since_aim;
    float ease, ease_t;
    v3 ease_e, ease_g;
    float free0;
    float shoulder_scale;   // compress right offset near a side wall without crossing shoulders
    float pm;               // aiming: height offset applied for the native view pitch
    v3 ret_rel, ret_trel;   // after aiming: glided eye/target relative to the pivot (world)
    int ret_on, ret_armed;
    float ret_dev;          // glided eye's distance from the native one this frame
    float knife_lift;       // v1.1: local Y added to eye and target in the knife stance
    v3 knife_off_w;         // v1.1: world vector added to fin_* to make the picture last shown
    uint32_t frames, blends, resets, switches;
} S;

struct cam_tune crm_cam_tune = {
    .enter_frames = 13.0f,    // into aim: at least 0.22 s...
    .enter_max = 21.0f,       // ...and at most 0.35 s, so aiming feels immediate
    .blend_frames = 20.0f,    // other events (breaks): at least 0.33 s
    .exit_frames = 30.0f,     // aim exit: 0.5 s, alongside the native 35-frame return from aim
    .max_frames = 36.0f,      // never longer than 0.6 s
    .avg_turn = 0.12f,        // average orbit speed, radians per frame
    .cut_eye = 1500.0f,       // following only: a one-frame break this large is a native cut
    .cut_tgt = 2000.0f,
    .switch_len = 200.0f,     // following: native boom length jumping this much in one frame...
    .switch_off = 50.0f,      // ...or the target offset from the pivot jumping this much...
    .switch_frames = 12.0f,   // ...is eased out over 0.2 s
    .switch_hold = 45.0f,     // not within this many frames after aiming (native return from aim)
    .reset_jump = 6000.0f,    // larger than this is a teleport: no blending
    .reset_dt = 0.3f,         // seconds without camera frames: start fresh
    .k_in = 0.20f,            // per frame towards a closer soft goal (hard limits apply at once)
    .out_omega = 0.20f,       // release spring: gentle start, about 0.5 s to back out fully
    .out_decay = 0.818731f,   // exp(-out_omega)
    .aim_out_omega = 0.40f,
    .aim_out_decay = 0.670320f,
    .head_up = 50.0f,         // aim pivot: Leon's head, this far above the shoulder pivot, on x = 0
    .room_aim = 850.0f,       // boom length wanted before tilting up (aiming, from the head)
    .room_follow = 1200.0f,   // following, from the native pivot
    .len_min_aim = 600.0f,    // never a shorter boom than this (from the head)...
    .len_min_follow = 1000.0f,// ...or from the follow pivot
    .lift_step = 0.1308997f,  // search the tilt in 7.5 degree steps...
    .lift_max = 1.3089969f,   // ...up to 75 degrees above the horizon
    .lift_up = 0.30f,         // per frame toward more tilt
    .lift_down = 0.06f,       // per frame back down...
    .lift_hold = 10.0f,       // ...once the room has been there this many frames
    .probe_extra = 120.0f,    // look this far past the wanted eye to start moving in early
    .probe_side = 70.0f,      // two side rays this far left/right of the centre ray (soft goal)
    .clear = 60.0f,           // stay this far in front of a hit
    .aim_ray = 30000.0f,      // aiming: how far the native view ray is followed to find the aim point
    .pitch_head = 450.0f,     // aiming: native-pitch eye height only when this far from the head...
    .pitch_rate = 40.0f,      // ...its height offset changing by at most this much per frame
    .ret_window = 60.0f,      // after aiming, glide after the native return from aim for 1 s...
    .ret_w = 0.1625f,         // ...at -ln(0.85): 15% of the remaining offset a frame
    .narrow_room = 900.0f,    // follow: a wall this close is a narrow room (head distance, mm)
    .lift_up_narrow = 0.14f,  // tilt in more gently there
    .lift_db = 0.035f,        // ~2 deg of hysteresis on the tilt goal
    .out_step = 9.0f,         // release at most 9 mm per frame (540 mm/s) in a narrow room
    // Knife stance: Leon's hips sit at about 0.55 of his head height, measured up from the
    // feet. The eye floor is that line, not a fixed height: the lift follows the body, and a
    // pose that is already above it (the ordinary knife follow camera) is left untouched.
    .knife_eye_frac = 0.55f,
    .knife_clear = 220.0f,    // keep the sight line this far off the body axis
    .knife_lift_max = 1200.0f,// no lift beyond this, whatever the geometry says
    .knife_up = 22.0f,        // mm per 60 Hz frame (1.3 m/s): a 600 mm lift takes ~0.5 s
    .knife_down = 14.0f,      // release a little slower, like the boom tilt
};

static float cast(const struct cam_env *env, v3 o, v3 to)
{
    float hit[4], nrm[4];
    if (env->ray(hit, nrm, o.x, o.y, o.z, to.x, to.y, to.z) & 1) {
        float h = len(sub(mk(hit[0], hit[1], hit[2]), o));
        if (h == h)
            return h;
    }
    return 1e30f;
}

// local boom direction from azimuth (round local y, 0 = +z) and elevation
static v3 boom_dir(float az, float el)
{
    float c = crm_cosf(el);
    return mk(c * crm_sinf(az), crm_sinf(el), c * crm_cosf(az));
}

// Free length (local units) from the pivot along a local unit direction, up to `reach` (world
// units); the centre ray only. `scale` converts local to world length.
static float free_len(const struct cam_env *env, const float *m, v3 piv_w, v3 dir_l, float reach, float scale)
{
    v3 d = mul(rot(m, dir_l), 1.0f / scale);
    return cast(env, piv_w, add(piv_w, mul(d, reach))) / scale;
}

// Distance along the boom: the goal is the hard limit itself; moving in is smoothed (k_in), the
// limit applies at once, letting go is a critically damped spring. Returns the final distance.
// (Side rays and an early-pull margin were tried: in a corner they dragged the eye into Leon.)
static float smooth_len(float L0, float hard, int snap, int aim, int narrow, float fdt, float max_out, float *d_smooth_out)
{
    struct cam_tune *T = &crm_cam_tune;
    float pull_goal = L0 - clampf(hard, 0.0f, L0);
    float prev_pull = S.pull;
    if (snap) {
        S.pull = pull_goal;
        S.pull_v = 0.0f;
    } else if (pull_goal >= S.pull) {
        float k_in = 1.0f - crm_expneg(T->k_in * fdt);
        S.pull += (pull_goal - S.pull) * k_in;
        S.pull_v = 0.0f;
    } else if (fdt > 0.0f) {
        float w = aim ? T->aim_out_omega : T->out_omega;
        float e = crm_expneg(w * fdt);
        float x = S.pull - pull_goal, v = S.pull_v, k = v + x * w;
        x = (x + k * fdt) * e;
        S.pull_v = (v - k * w * fdt) * e;
        S.pull = pull_goal + x;
        // In a narrow room the native length changes constantly; cap how fast the camera
        // backs out so small turns do not read as a near/far pump. Moving in still applies
        // at once (the hard limit below), and velocity matches the cap for a smooth handoff.
        if (narrow && S.pull < prev_pull - max_out) {
            S.pull = prev_pull - max_out;
            S.pull_v = -max_out / fdt;
        }
    }
    if (S.pull < 0.01f && S.pull_v > -0.01f && S.pull_v < 0.01f)
        S.pull = S.pull_v = 0.0f;
    float d_smooth = clampf(L0 - S.pull, 0.0f, L0);
    float d_fin = minf(d_smooth, hard);                        // never past the hard limit
    if (d_fin < d_smooth) {                                    // the memory follows what is shown,
        S.pull = L0 - d_fin;                                   // so a release starts from rest there
        S.pull_v = 0.0f;
    }
    *d_smooth_out = d_smooth;
    return d_fin;
}

int crm_camera_frame(uint8_t *frame, const struct cam_env *env, struct cam_report *rep)
{
    if (!frame || !env || !env->ray || !env->tick_hz) {
        S.valid = 0;
        return 0;
    }
    const float *m = (const float *)(frame + 0x58);
    v3 wi = ld(frame + 0x28), co = ld(frame + 0x08), cl = ld(frame + 0x34), ti = ld(frame + 0x40);
    if (!finite3(wi) || !finite3(co) || !finite3(cl) || !finite3(ti) || !finite3(ld(frame + 0x14))) {
        S.valid = 0;
        return 0;
    }
    for (int row = 0; row < 4; row++) {
        if (!finite3(mk(m[row * 3], m[row * 3 + 1], m[row * 3 + 2]))) {
            S.valid = 0;
            return 0;
        }
    }
    int aim = env->aiming;
    uint64_t now = env->tick;
    float dt = S.valid ? (float)(now - S.tick) / (float)env->tick_hz : 1e9f;
    struct cam_tune *T = &crm_cam_tune;
    float scale = len(mk(m[0], m[4], m[8]));                   // local -> world length
    if (!(scale > 1e-6f) || scale - scale != 0.0f) {
        S.valid = 0;
        return 0;
    }

    // ---- 0. events ----
    v3 w_eye = xf(m, wi), w_tgt = xf(m, ti);
    if (!finite3(w_eye) || !finite3(w_tgt)) {
        S.valid = 0;
        return 0;
    }
    int reset = !S.valid || dt > T->reset_dt || len(sub(w_eye, S.fin_eye_w)) > T->reset_jump;
    int toggle = !reset && aim != S.was_aim;
    if (aim)
        S.aim_frames = (toggle || reset) ? 1 : S.aim_frames + 1;
    else
        S.aim_frames = 0;
    // The first aim frame's pose (and base) are garbage: show the previous picture again and
    // start the blend on the next frame, from that same picture.
#ifndef CRM_TOGGLE_CUT
#define CRM_TOGGLE_CUT 0    // diagnostic: aim on/off are plain cuts like native (no hold, no blend)
#endif
    if (toggle && aim && !CRM_TOGGLE_CUT) {
        v3 fe_l, ft_l;
        // The kept pose is the base without the knife offset; the picture on screen is base plus
        // the world offset stored when that picture was made. Hold the world picture itself. In
        // particular, do not re-apply the old offset in the *new* basis: when the body turns or
        // the scale changes on the aim frame, that would move the entry picture.
        v3 held_eye_w = add(S.fin_eye_w, S.knife_off_w);
        v3 held_tgt_w = add(S.fin_tgt_w, S.knife_off_w);
        if (!inv_xf(m, held_eye_w, &fe_l) || !inv_xf(m, held_tgt_w, &ft_l))
            return 0;
        // From here the aim camera owns the pose. Keep the entry picture as the un-lifted base,
        // so the following frame's blend starts from exactly what the player saw.
        S.fin_eye_w = held_eye_w;
        S.fin_tgt_w = held_tgt_w;
        S.knife_lift = 0.0f;
        S.knife_off_w = mk(0.0f, 0.0f, 0.0f);
        st(frame + 0x08, fe_l);
        st(frame + 0x14, ft_l);
        if (env->cam_store) {
            env->cam_store[0] = fe_l.x;
            env->cam_store[3] = ft_l.x;
        }
        S.pending = 1;
        S.was_aim = 1;
        S.tick = now;
        S.frames++;
        if (rep) {
            rep->d_want = rep->d_native = rep->d_probe = rep->d_smooth = rep->d_final = 0.0f;
            rep->blend = 1.0f; rep->blends = S.blends; rep->resets = S.resets; rep->switches = S.switches; rep->aim = aim;
            rep->lift = S.lift; rep->lift_goal = S.lift_goal;
            rep->left = 0; rep->d_left = 0.0f; rep->d_right = 0.0f;
            rep->native = 0;
            rep->hold = 1;
            rep->eye[0] = fe_l.x; rep->eye[1] = fe_l.y; rep->eye[2] = fe_l.z;
            rep->tgt[0] = ft_l.x; rep->tgt[1] = ft_l.y; rep->tgt[2] = ft_l.z;
            v3 fw = S.fin_eye_w, tw = S.fin_tgt_w;
            rep->eye_w[0] = fw.x; rep->eye_w[1] = fw.y; rep->eye_w[2] = fw.z;
            rep->tgt_w[0] = tw.x; rep->tgt_w[1] = tw.y; rep->tgt_w[2] = tw.z;
        }
        return 1;
    }
    int cut = !reset && (toggle || S.pending);
    if (CRM_TOGGLE_CUT && cut) {                                // diagnostic: snap like native
        reset = 1;
        cut = 0;
    }
    S.pending = 0;
    if (!reset && !cut && !aim && !env->walk_turn && S.hist >= 2) {
        v3 pe = sub(mul(S.w_eye1, 2.0f), S.w_eye2), pt = sub(mul(S.w_tgt1, 2.0f), S.w_tgt2);
        cut = len(sub(w_eye, pe)) > T->cut_eye || len(sub(w_tgt, pt)) > T->cut_tgt;
    }
    if (reset || cut || aim) {
        S.w_eye1 = S.w_eye2 = w_eye;
        S.w_tgt1 = S.w_tgt2 = w_tgt;
        S.hist = 1;
    } else {
        S.w_eye2 = S.w_eye1; S.w_eye1 = w_eye;
        S.w_tgt2 = S.w_tgt1; S.w_tgt1 = w_tgt;
        S.hist++;
    }
    if (reset || cut)
        S.lift_snap = 1;

    // Fixed right shoulder. Obstructions only adjust boom clearance; never mirror the view.
    v3 piv, piv_w, eye_l, tgt_l;
    float Ln, L0, hard, d_smooth, d_fin;
    // Native collision can leave the follow eye inside Leon after aim release.
    // Only engage for a collision-compressed boom, not a short animation pose.
    float head_y = cl.y + T->head_up + (aim ? 0.0f : 150.0f);
    float native_room = len(sub(co, mk(0.0f, head_y, 0.0f)));
    int compressed = len(sub(wi, co)) > 150.0f;
    int native_smoothed = 0;
    int old_guard = S.follow_guard;
    if (reset || aim) S.follow_guard = 0;
    if (!aim) {
        if (compressed && native_room < 650.0f) S.follow_guard = 1;
        else if (!compressed || native_room > 950.0f) S.follow_guard = 0;
    }
    if (!reset && !aim && old_guard != S.follow_guard) {
        if (!env->walk_turn)
            cut = 1;
        S.lift_snap = 1;
    }
    if (!aim && !S.follow_guard) {
        piv = cl;
        piv_w = xf(m, piv);
        Ln = len(sub(wi, cl));
        if (Ln < 1.0f)
            return 0;
        L0 = Ln;
        eye_l = co;
        tgt_l = ti;
        hard = d_smooth = d_fin = len(sub(co, cl));
        S.free0 = hard;
#if CRM_V11_CAMERA
        // Native follow pass-through ignores the module's boom state. In a compressed
        // small room that makes the native length pump 945..2562 while panning. Smooth
        // the outward release along the already-collided native boom with a critically
        // damped spring: rate-limited while still inside narrow terrain so small turns
        // do not pump, then smoothly gliding back to full follow distance once terrain
        // opens up. Inward motion still applies at once so the eye never clips a wall.
        int want = compressed && hard < T->room_follow && native_room < T->room_follow && hard > 1.0f;
        float fdt = clampf(dt * 60.0f, 0.0f, 4.0f);
        if (reset || cut) {
            S.native_active = 0;
            S.native_len = 0.0f;
            S.native_vel = 0.0f;
        }
        if (want && !S.native_active) {
            S.native_active = 1;
            S.native_len = hard;               // enter at the native clip, no entry jump
            S.native_vel = 0.0f;
        }
        if (S.native_active && hard > 1.0f) {
            if (S.native_len <= 0.0f || S.native_len > hard) {
                S.native_len = hard;           // inward clip is immediate
                S.native_vel = 0.0f;
            } else if (S.native_len < hard && fdt > 0.0f) {
                float prev_len = S.native_len;
                float omega = want ? T->out_omega : 0.16f;
                float e = crm_expneg(omega * fdt);
                float x = S.native_len - hard;
                float a = S.native_vel + omega * x;
                x = (x + a * fdt) * e;
                S.native_vel = (S.native_vel - omega * a * fdt) * e;
                S.native_len = hard + x;
                if (want) {
                    float step = T->out_step * fdt;
                    if (S.native_len > prev_len + step) {
                        S.native_len = prev_len + step;
                        S.native_vel = T->out_step;
                    }
                }
                if (S.native_len > hard) {
                    S.native_len = hard;
                    S.native_vel = 0.0f;
                }
            }
            if (!want && S.native_len >= hard - 0.5f) {
                S.native_len = hard;
                S.native_vel = 0.0f;
                S.native_active = 0;
            }
            if (S.native_active) {
                float k = S.native_len / hard;
                if (k < 0.9999f)
                    native_smoothed = 1;
                if (k > 0.0f) {
                    eye_l = add(cl, mul(sub(co, cl), k));
                    tgt_l = add(ti, sub(eye_l, co));   // keep the native view direction
                    d_smooth = d_fin = S.native_len;
                }
            }
        } else {
            S.native_active = 0;
            S.native_len = 0.0f;
            S.native_vel = 0.0f;
        }
#endif
        S.lift = S.lift_goal = 0.0f;
        S.lift_hold = 0;
        S.lift_snap = 1;                                       // aiming starts its tilt fresh
        S.pull = S.pull_v = 0.0f;
        S.shoulder_scale = 1.0f;
    } else {
    // Discard any prior native-follow length cap when aim or follow guard takes over,
    // so leaving guard/aim without a cut (e.g. during walk_turn) never reuses a stale cap.
    S.native_active = 0;
    S.native_len = 0.0f;
    S.native_vel = 0.0f;
    // ---- 1. boom: pivot, native direction, and how far it must tilt up to have room ----
    // The native collision pivot moves fore/aft with pitch; Leon's head does not.
    piv = mk(0.0f, head_y, 0.0f);
    v3 boom = sub(wi, piv);
    // A side wall should compress the right shoulder offset before pushing the eye overhead.
    // Keep the native rear distance and the sign of the shoulder, so no left/right orbit occurs.
    // A back wall still uses the vertical clearance search below.
    piv_w = xf(m, piv);
    float original_len = len(boom), shoulder_goal = 1.0f;
    if (original_len < 1.0f)
        return 0;
    float shoulder_room = minf(original_len, T->room_aim);
    float original_free = free_len(env, m, piv_w, mul(boom, 1.0f / original_len),
                                   (original_len + T->probe_extra) * scale, scale) - T->clear;
    if (original_free < shoulder_room && boom.z < -100.0f) {
        for (int k = 1; k <= 10; k++) {
            float factor = 1.0f - 0.065f * (float)k;
            v3 candidate = mk(boom.x * factor, boom.y, boom.z);
            float candidate_len = len(candidate);
            float free = free_len(env, m, piv_w, mul(candidate, 1.0f / candidate_len),
                                  (candidate_len + T->probe_extra) * scale, scale) - T->clear;
            if (free >= minf(candidate_len, shoulder_room)) {
                shoulder_goal = factor;
                break;
            }
        }
    }
    if (reset || cut)
        S.shoulder_scale = shoulder_goal;
    else {
        float rate = shoulder_goal < S.shoulder_scale ? 0.30f : 0.08f;
        S.shoulder_scale += (shoulder_goal - S.shoulder_scale) * (1.0f - crm_expneg(rate * dt * 60.0f));
    }
    boom.x *= S.shoulder_scale;
    Ln = len(boom);
    if (Ln < 1.0f)
        return 0;
    L0 = maxf(Ln, T->len_min_aim);
    float az = crm_atan2f(boom.x, boom.z);
    float el0 = crm_atan2f(boom.y, __builtin_sqrtf(boom.x * boom.x + boom.z * boom.z));
    piv_w = xf(m, piv);
    float room = minf(L0, T->room_aim);
    // same reach as the hard limit below, so "room found" means the eye really gets that far
    float reach = (L0 + T->probe_extra) * scale;
    float f_prev = free_len(env, m, piv_w, mul(boom, 1.0f / Ln), reach, scale) - T->clear;
    S.free0 = f_prev;
    float goal = 0.0f;
    if (f_prev < room && el0 < T->lift_max) {
        float best = f_prev, best_lift = 0.0f, prev_lift = 0.0f;
        int found = 0;
        for (int k = 1; k < 16; k++) {
            float el = minf(el0 + T->lift_step * (float)k, T->lift_max);
            float lift = el - el0;
            float f = free_len(env, m, piv_w, boom_dir(az, el), reach, scale) - T->clear;
            if (f >= room) {
                float u = f > f_prev ? clampf((room - f_prev) / (f - f_prev), 0.0f, 1.0f) : 1.0f;
                goal = prev_lift + (lift - prev_lift) * u;
                found = 1;
                break;
            }
            if (f > best) { best = f; best_lift = lift; }
            f_prev = f;
            prev_lift = lift;
            if (el >= T->lift_max)
                break;
        }
        if (!found)
            goal = best_lift;
    }
    // Keep the previous tilt target inside a small hysteresis band: the clearance search
    // quantises its answer in 7.5 degree steps, and re-picking that step every frame makes the
    // camera breathe in a tight room.
    if (CRM_V11_CAMERA) {
        if (goal < 1e-4f)
            goal = 0.0f;                                 // no obstruction: always return to level
        else if (!S.lift_snap && !reset && !cut && goal > S.lift_goal - T->lift_db
                 && goal < S.lift_goal + T->lift_db)
            goal = S.lift_goal;
    }
    S.lift_goal = goal;
    // A wall that appears all at once (Leon turns to face away from it) already forces a jump
    // this frame; jump straight to the right tilt instead of climbing through Leon's head.
    if (!S.lift_snap && goal > S.lift + 1e-4f) {
        v3 cur = S.lift > 0.0f ? boom_dir(az, minf(el0 + S.lift, T->lift_max)) : mul(boom, 1.0f / Ln);
        float f_cur = S.lift > 0.0f ? free_len(env, m, piv_w, cur, reach, scale) - T->clear : S.free0;
        if (f_cur < 0.5f * room)
            S.lift_snap = 1;
    }
    float fdt = clampf(dt * 60.0f, 0.0f, 4.0f);
    if (S.lift_snap) {
        S.lift = goal;
        S.lift_hold = 0;
        S.lift_snap = 0;
    } else if (goal > S.lift + 1e-4f) {                        // tighter: tilt up promptly
        float up = (CRM_V11_CAMERA && native_room < T->narrow_room) ? T->lift_up_narrow : T->lift_up;
        S.lift += (goal - S.lift) * (1.0f - crm_expneg(up * fdt));
        S.lift_hold = 0;
    } else if (goal < S.lift - 1e-4f) {                        // freer: wait, then ease down
        int hold_limit = (!aim && goal < 1e-4f) ? 4 : (int)T->lift_hold;
        float down = (!aim && goal < 1e-4f) ? 0.10f : T->lift_down;
        if (++S.lift_hold > hold_limit)
            S.lift += (goal - S.lift) * (1.0f - crm_expneg(down * fdt));
    } else {
        S.lift_hold = 0;
    }
    if (S.lift < 1e-4f)
        S.lift = 0.0f;

    // ---- 2. length along the (tilted) boom: hard limit at once, soft goal smoothed ----
    v3 dir_l = S.lift > 0.0f ? boom_dir(az, minf(el0 + S.lift, T->lift_max)) : mul(boom, 1.0f / Ln);
    v3 dir_w = rot(m, dir_l);
    dir_w = mul(dir_w, 1.0f / len(dir_w));
    float reach2 = (L0 + T->probe_extra) * scale;
    float hc = cast(env, piv_w, add(piv_w, mul(dir_w, reach2))) / scale;
    hard = hc > 2.0f * T->clear ? hc - T->clear : hc * 0.5f;
    hard = minf(hard, L0);
    int narrow = CRM_V11_CAMERA && !aim && native_room < T->narrow_room;
    float max_out = narrow ? T->out_step * fdt / scale : 1e9f;
    d_fin = smooth_len(L0, hard, reset || cut, aim, narrow, fdt, max_out, &d_smooth);
    eye_l = add(piv, mul(dir_l, d_fin));
    // A very close back wall needs a compact shoulder view, not an overhead view.
    // Native collision already supplies a legal rear position. Place the camera
    // around the real head using the view pitch, and limit the side/rear ratio so
    // Leon remains in the horizontal field of view. Side walls alone retain the wider
    // shoulder-compression solution above.
#if CRM_V11_CAMERA
    // The old hard 850 mm gates switched the whole final eye between the compact and the lifted
    // pose when a 1 mm wall move crossed them (measured: 360 mm final eye step, while the native
    // distance stayed smooth). Every gate is a fade now, and the mixed ray keeps the hard
    // collision check below.
    if (compressed) {
        float w_native = fade_down(native_room, 650.0f, 850.0f);
        // With no back wall at all free_len reports its "no hit" value (1e30). Every coordinate
        // below is derived from back_room, so the fade runs first and a zero weight leaves
        // before z, h2 or any direction exists; nothing non-finite can reach the game's ray.
        float back_room = w_native > 0.0f
            ? free_len(env, m, piv_w, mk(0, 0, -1), 900.0f * scale, scale)
            : 1e30f;
        float w_back = fade_down(back_room, 670.0f, 850.0f);
        if (w_native > 0.0f && w_back > 0.0f) {
            float z = minf(co.z * 0.85f, -maxf(80.0f, (back_room - T->clear - 10.0f) * 0.9f));
            float x = maxf(co.x * 0.85f, -maxf(-z * 0.8f, 120.0f));
            float h2 = x * x + z * z;
            v3 native_view = sub(ti, wi);
            float pitch = crm_atan2f(native_view.y, __builtin_sqrtf(native_view.x * native_view.x + native_view.z * native_view.z));
            // Keep the head below the sightline even when aiming upward. A fixed
            // upward lift points the view at the sky with Leon entirely offscreen.
            float head_pitch = clampf(pitch - 0.35f, -1.15f, 1.0f);
            float height = -__builtin_sqrtf(h2) * crm_sinf(head_pitch) / crm_cosf(head_pitch);
            v3 compact = mk(x, piv.y + height, z);
            v3 rel = sub(compact, piv);
            float distance = len(rel);
            // Belt and braces on top of the fades: a degenerate pose is dropped, never rayed.
            if (finite3(compact) && distance > 1.0f) {
                float available = free_len(env, m, piv_w, mul(rel, 1.0f / distance),
                                           (distance + T->clear) * scale, scale);
                // The diagonal shoulder ray can meet an oblique wall sooner than
                // the straight-back probe. Shorten this compact orbit while keeping
                // its framing angle, instead of falling back to the overhead eye.
                if (available <= distance + T->clear) {
                    float shorter = maxf(0.0f, available - T->clear - 10.0f);
                    rel = mul(rel, shorter / distance);
                    distance = shorter;
                    compact = add(piv, rel);
                }
                float weight = w_native * w_back
                             * smoothstep01((distance - 180.0f) / 60.0f)
                             * smoothstep01((eye_l.y - compact.y) / 100.0f);
                if (weight > 1e-4f) {
                    v3 mixed = add(eye_l, mul(sub(compact, eye_l), weight));
                    v3 mixed_rel = sub(mixed, piv);
                    float mixed_len = len(mixed_rel);
                    if (mixed_len > 1.0f) {
                        float allowed = free_len(env, m, piv_w, mul(mixed_rel, 1.0f / mixed_len),
                                                 (mixed_len + T->clear) * scale, scale);
                        // If the full blend crosses a wall, use the largest safe fraction on the
                        // same segment. It still ends at eye_l (the hard-collided point), never
                        // past the wall and never at a discontinuous zero-weight fallback.
                        if (allowed <= mixed_len + T->clear) {
                            float lo = 0.0f, hi = weight;
                            for (int k = 0; k < 6; k++) {
                                float mid = (lo + hi) * 0.5f;
                                v3 q = add(eye_l, mul(sub(compact, eye_l), mid));
                                v3 qr = sub(q, piv);
                                float ql = len(qr);
                                float qa = ql > 1.0f
                                    ? free_len(env, m, piv_w, mul(qr, 1.0f / ql),
                                               (ql + T->clear) * scale, scale)
                                    : 0.0f;
                                if (qa > ql + T->clear)
                                    lo = mid;
                                else
                                    hi = mid;
                            }
                            weight = lo;
                        }
                    }
                    if (weight > 1e-4f) {
                        mixed = add(eye_l, mul(sub(compact, eye_l), weight));
                        eye_l = mixed;
                    }
                }
            }
        }
    }
#else
    if (compressed && native_room < 850.0f) {
        float back_room = free_len(env, m, piv_w, mk(0, 0, -1), 900.0f * scale, scale);
        if (back_room < 850.0f) {
            float z = minf(co.z * 0.85f, -maxf(80.0f, (back_room - T->clear - 10.0f) * 0.9f));
            float x = maxf(co.x * 0.85f, -maxf(-z * 0.8f, 120.0f));
            float h2 = x * x + z * z;
            v3 native_view = sub(ti, wi);
            float pitch = crm_atan2f(native_view.y, __builtin_sqrtf(native_view.x * native_view.x + native_view.z * native_view.z));
            float head_pitch = clampf(pitch - 0.35f, -1.15f, 1.0f);
            float height = -__builtin_sqrtf(h2) * crm_sinf(head_pitch) / crm_cosf(head_pitch);
            v3 compact = mk(x, piv.y + height, z);
            v3 rel = sub(compact, piv);
            float distance = len(rel);
            float available = free_len(env, m, piv_w, mul(rel, 1.0f / distance),
                                       (distance + T->clear) * scale, scale);
            if (available <= distance + T->clear) {
                float shorter = maxf(0.0f, available - T->clear - 10.0f);
                rel = mul(rel, shorter / distance);
                distance = shorter;
                compact = add(piv, rel);
            }
            if (distance > 220.0f && available > distance + T->clear && compact.y < eye_l.y) {
                // Default build: exactly the pre-v1.1 linear ramp (no smoothstep).
                float weight = clampf((850.0f - native_room) / 300.0f, 0.0f, 1.0f);
                v3 mixed = add(eye_l, mul(sub(compact, eye_l), weight));
                v3 mixed_rel = sub(mixed, piv);
                float mixed_len = len(mixed_rel);
                if (free_len(env, m, piv_w, mul(mixed_rel, 1.0f / mixed_len),
                             (mixed_len + T->clear) * scale, scale) > mixed_len + T->clear)
                    eye_l = mixed;
            }
        }
    }
#endif
    // Look at the point the native view ray would hit. P4R1 aims the gun at where the camera's
    // centre ray lands, so a camera moved parallel (same direction, raised eye) dragged the aim
    // upward every frame (measured: aim pitch -13 -> +21 deg over eight quick toggles in a
    // corner; with the native picture it stays put). The native ray starts at the native eye
    // (after its collision) and runs along wanted target - wanted eye (P4R1 moves the target
    // with the eye).
    // Measured (TAS, eight quick toggles in a corner): looking at the native picture's look-at
    // point keeps the aim pitch where the native picture keeps it (-20 deg, steady); a parallel
    // camera drifted -13 -> +21 deg and looking at the native ray's far hit still crept up 1 deg a
    // toggle. So P4R1 aims at the camera's look-at point: always show the native one, from
    // whichever collision-safe eye position is displayed.
#ifndef CRM_AIM_TARGET
#define CRM_AIM_TARGET 2    // 0: parallel, 1: native ray hit, 2: native look-at point itself
#endif
    {
        v3 dv = sub(ti, wi);
        float dl = len(dv);
        tgt_l = add(ti, sub(eye_l, wi));
        if (CRM_AIM_TARGET == 2)
            tgt_l = add(ti, sub(co, wi));                   // the native picture's look-at point
        else if (CRM_AIM_TARGET == 1 && dl > 1.0f) {
            v3 dn = mul(dv, 1.0f / dl);
            v3 o_w = xf(m, co), d_w = mul(rot(m, dn), 1.0f / scale);
            float far = T->aim_ray * scale;
            float t = minf(cast(env, o_w, add(o_w, mul(d_w, far))), far) / scale;
            v3 hit_l = add(co, mul(dn, t));
            v3 to = sub(hit_l, eye_l);
            float tl = len(to);
            if (tl > 1.0f)
                tgt_l = add(eye_l, mul(to, dl / tl));
        }
    }
    // Preserve the forward native look-at point after collision, rather than
    // pointing a raised follow camera straight down at Leon's waist.
    if (!aim) tgt_l = add(ti, sub(co, wi));
    }
    v3 eye_w = xf(m, eye_l), tgt_w = xf(m, tgt_l);

    // following: a one-frame switch of the native framing (boom length or target offset from
    // the pivot) is eased out from the picture on screen. Stick turns keep both, so they pass.
    v3 toff = sub(ti, cl);
    if (aim || reset)
        S.since_aim = 0;
    else if (S.since_aim < 1000)
        S.since_aim++;
    // the native return from the aim pose (about 35 frames) is covered by the exit blend
    // A quick-turn sweeps the boom past nearby walls. Its collision response
    // still runs, but this movement is part of the orbit, not a camera cut.
    int framing_switch = !aim && !reset && !cut && !env->walk_turn && S.have_last && S.since_aim > (int)T->switch_hold
                      && ((Ln - S.last_ln > T->switch_len || S.last_ln - Ln > T->switch_len)
                          || len(sub(toff, S.last_toff)) > T->switch_off);
    S.last_ln = Ln;
    S.last_toff = toff;
    S.have_last = !aim;
    if (framing_switch && S.blend == 0.0f) {
        S.ease_e = sub(S.fin_eye_w, eye_w);
        S.ease_g = sub(S.fin_tgt_w, tgt_w);
        S.ease = 1.0f;
        S.ease_t = 0.0f;
        S.switches++;
    } else if (aim || reset || cut || env->walk_turn) {
        S.ease = 0.0f;
    } else if (S.ease > 0.0f) {
        S.ease_t += dt * 60.0f;
        float u = S.ease_t / T->switch_frames;
        S.ease = u >= 1.0f ? 0.0f : 1.0f - u * u * u * (u * (u * 6.0f - 15.0f) + 10.0f);
    }
    if (S.ease > 0.0f) {
        eye_w = add(eye_w, mul(S.ease_e, S.ease));
        tgt_w = add(tgt_w, mul(S.ease_g, S.ease));
    }

    // following just after aiming: the native return from the aim pose (about 35 frames, from a
    // short boom at the head) ends with a fast-growing boom, up to 0.6 m a frame (measured once
    // the game camera stayed native). Glide after it: for ret_window frames the pose relative to
    // the pivot follows the native one at ret_w (about 15% a frame), starting at the exit frame.
    v3 nat_eye_w = eye_w;
    if (reset || aim)
        S.ret_armed = 0;
    if (toggle && !aim)
        S.ret_armed = 1;                                       // a real aim exit, not a reset
    int ret = S.ret_armed && !aim && !reset && S.since_aim < (int)T->ret_window;
    if (ret && S.ret_on && !cut) {
        float k = 1.0f - crm_expneg(T->ret_w * dt * 60.0f);
#if CRM_V11_CAMERA
        if (env->follow_return) {
            // A moving Chase pose has a nonzero filtering error even after
            // a full second. Reach native gain before expiring the filter.
            float tail = maxf(2.f, T->ret_window * .3f);
            float progress = (S.since_aim - (T->ret_window - tail)) / (tail - 1.f);
            k += (1.f - k) * smoothstep01(progress);
        }
#endif
        S.ret_rel = add(S.ret_rel, mul(sub(sub(eye_w, piv_w), S.ret_rel), k));
        S.ret_trel = add(S.ret_trel, mul(sub(sub(tgt_w, piv_w), S.ret_trel), k));
        eye_w = add(piv_w, S.ret_rel);
        tgt_w = add(piv_w, S.ret_trel);
    } else {
        S.ret_rel = sub(eye_w, piv_w);
        S.ret_trel = sub(tgt_w, piv_w);
    }
    S.ret_on = ret;
    S.ret_dev = len(sub(eye_w, nat_eye_w));

    // ---- 3. events: orbit from the picture on screen to the new pose ----
    if (reset) {
        S.blend = 0.0f;
        S.resets++;
    } else if (cut) {
        S.from_pivot = S.disp_pivot;                           // start from exactly what was shown
        S.from_rel = sub(S.fin_eye_w, S.from_pivot);
        S.from_trel = sub(S.fin_tgt_w, S.from_pivot);
        S.blend = 1.0f;
        S.blend_t = 0.0f;
        sph a = to_sph(sub(eye_w, piv_w)), b = to_sph(S.from_rel);
        float ye = wrap_pi(b.yaw - a.yaw), pe = b.pitch - a.pitch;
        float ang = (ye < 0 ? -ye : ye) + (pe < 0 ? -pe : pe);
        int entering = aim && S.aim_frames <= 2, leaving = toggle && !aim;
        float base = entering ? T->enter_frames : leaving ? T->exit_frames : T->blend_frames;
        float dur = maxf(base, ang / T->avg_turn);
        S.dur = minf(dur, entering ? T->enter_max : T->max_frames);
        S.blends++;
    } else if (S.blend > 0.0f) {
        // smootherstep: zero speed and zero acceleration at both ends
        S.blend_t += dt * 60.0f;
        float u = S.blend_t / S.dur;
        if (u >= 1.0f) {
            S.blend = 0.0f;
        } else {
            float s = u * u * u * (u * (u * 6.0f - 15.0f) + 10.0f);
            S.blend = 1.0f - s;
        }
    }
    v3 fe_w = eye_w, ft_w = tgt_w, shown_piv = piv_w;
    if (S.blend > 0.0f) {
        shown_piv = add(piv_w, mul(sub(S.from_pivot, piv_w), S.blend));
        v3 des_rel = sub(eye_w, piv_w), des_trel = sub(tgt_w, piv_w);
        v3 rel = from_sph(sph_mix(to_sph(des_rel), to_sph(S.from_rel), S.blend));
        // the orbit path may cross walls: ray check it from the blended pivot
        float rl = len(rel);
        if (rl > 1e-3f && S.blend < 0.999f) {
            float hh = cast(env, shown_piv, add(shown_piv, mul(rel, (rl + T->clear) / rl)));
            if (hh < rl + T->clear)
                rel = mul(rel, maxf(hh - T->clear, hh * 0.5f) / rl);
        }
        fe_w = add(shown_piv, rel);
        // The look-at point moves in a straight line from the old one to the new one. Not while
        // aiming: P4R1 aims at the camera's look-at point, so a quick tap that lives inside the
        // entry blend set the aim from an in-between point and crept 1 deg a tap (measured).
        if (!aim)
            ft_w = add(shown_piv, add(des_trel, mul(sub(S.from_trel, des_trel), S.blend)));
    }
    v3 fe_l, ft_l;
    if (!inv_xf(m, fe_w, &fe_l) || !inv_xf(m, ft_w, &ft_l))
        return 0;

    // ---- 3b. aiming: the view pitch P4R1 will read back ----
    // On leaving aim P4R1 sets the follow camera's pitch from the pitch of the picture it last
    // showed (measured: native aim -19.8, shown -18.3, follow after exit -18.3), and a quick tap
    // ends inside the entry blend. So on every aim frame, blend or not, the eye sits at the height
    // that sees the native look-at point at the native pitch, where that height is clear of walls
    // and of Leon's head (blended in and out, never a jump). Horizontally it orbits as before.
    // (P4R1 source, crm-p4-r1 aim-release.S / camera-transition-core.S: its own aim exit starts
    // from the last displayed G point and eases 18 frames; aim-view.S anchors the first sight
    // point on aim entry. Quick taps still creep; see findings.)
    if (aim && CRM_AIM_TARGET == 2) {
        v3 dv = sub(ti, wi);
        float hn = __builtin_sqrtf(dv.x * dv.x + dv.z * dv.z);
        float hx = ft_l.x - fe_l.x, hz = ft_l.z - fe_l.z, h = __builtin_sqrtf(hx * hx + hz * hz);
        int ok = 0;
        v3 e2 = fe_l;
        if (hn > 1.0f && h > 1.0f) {
            e2 = mk(fe_l.x, ft_l.y - dv.y / hn * h, fe_l.z);
            v3 rel = sub(e2, piv);
            float rl = len(rel);
            if (rl > T->pitch_head) {
                v3 rw = mul(rot(m, rel), 1.0f / (rl * scale));
                ok = cast(env, piv_w, add(piv_w, mul(rw, (rl + T->clear) * scale))) / scale > rl + T->clear;
            }
        }
        // the height offset follows its goal at a capped rate: the few centimetres a quick tap
        // needs arrive at once, a big swing's large offset glides
        float want = ok ? e2.y - fe_l.y : 0.0f;
        if (reset)
            S.pm = want;
        else if (cut && S.aim_frames <= 2)
            S.pm = 0.0f;                                       // entering: from the picture shown
        float step = T->pitch_rate * dt * 60.0f, dlt = want - S.pm;
        S.pm += clampf(dlt, -step, step);
        fe_l.y += S.pm;
        fe_w = xf(m, fe_l);
    } else {
        S.pm = 0.0f;
    }

    int knife_applied = 0;
    v3 knife_off_w = mk(0.0f, 0.0f, 0.0f);
#if CRM_V11_CAMERA
    // ---- 3c. knife stance: keep the eye out of Leon's legs ----
    // Measured (evidence/c7-knife-high-visual, frame 7087, raw state 0,11,1,1): the native knife
    // camera puts the eye at local y 250 - ankle height, while the head is at 1568 and the real
    // view points 65 deg up - so the legs and hips fill the picture. Nothing is compressed here
    // (wi == co), the native aim gate is off, and the module passed the native pose through. So
    // the stance has to come from crm.c (state16 == STATE_KNIFE); no geometry is guessed.
    // The eye is held at a body-height floor and the target is raised by the same local Y, so
    // pitch and yaw are exactly the native ones and the knife's own motion still drives x/z.
    if (aim) {
        // The aim camera owns the eye. The toggle hold above has already turned the previous
        // world picture into this frame's entry pose; clearing both offset pieces here keeps
        // the aim frame and the eventual return from applying the old lift a second time.
        S.knife_off_w = mk(0.0f, 0.0f, 0.0f);
        S.knife_lift = 0.0f;
    } else {
        float kn_head = cl.y + T->head_up + 150.0f;      // Leon's head, local (see head_y)
        float kn_floor = kn_head * T->knife_eye_frac;    // hips: the eye must not sit below this
        float goal = 0.0f;
        if (env->melee && fe_l.y < kn_floor)
            goal = kn_floor - fe_l.y;
        // Where the body can cut the sight line, raise the whole line until it clears: moving
        // both ends up by d shifts the line by d, and a body point that it passed gains exactly
        // d*cos(pitch) of clearance, so d = shortfall / cos(pitch) (the factor is floored, and
        // two passes absorb the points that are not exactly on the line). Faded in by how far
        // the eye is below the head, so the ordinary knife follow camera is never touched.
        float fade_body = smoothstep01((kn_head - fe_l.y - 50.0f) / 150.0f);
        if (env->melee && fade_body > 0.0f) {
            v3 dv = sub(ft_l, fe_l);
            float dl = len(dv);
            float cp = dl > 1.0f
                ? __builtin_sqrtf(maxf(1.0f - dv.y * dv.y / (dl * dl), 0.09f))
                : 1.0f;
            float extra = 0.0f;
            for (int it = 0; it < 2; it++) {
                float gap = body_gap(add(fe_l, mk(0.0f, goal + extra, 0.0f)),
                                     add(ft_l, mk(0.0f, goal + extra, 0.0f)), kn_head);
                float short_gap = T->knife_clear - gap;
                if (!(short_gap > 0.0f))
                    break;
                extra += short_gap / cp;
            }
            goal += extra * fade_body;
        }
        if (goal > T->knife_lift_max)
            goal = T->knife_lift_max;
        // Smooth in and out at a capped speed (dt keeps it frame-rate independent, so a 30 Hz
        // frame moves twice as far); a teleport starts at its own pose instead of carrying a
        // lift across. A capped speed rather than a fraction: the first frame of a 600 mm lift
        // must not be a 60 mm jump in the picture.
        if (reset)
            S.knife_lift = goal;
        else if (goal > S.knife_lift)
            S.knife_lift = minf(goal, S.knife_lift + T->knife_up * dt * 60.0f);
        else
            S.knife_lift = maxf(goal, S.knife_lift - T->knife_down * dt * 60.0f);
        if (S.knife_lift < 0.05f || !(S.knife_lift == S.knife_lift))
            S.knife_lift = 0.0f;
        // The lift is a vertical move, so ray the segment the eye travels *plus the clearance it
        // has to keep*. Reaching only to the candidate missed the margin: under a 600 mm ceiling
        // the eye climbed to 584, the ray then hit, the cap dropped it to 540 and it climbed
        // again - a 4-frame 540/562/584/540 loop. With the extended ray the fixed point is
        // exactly `ceiling - clear` and it stays there.
        if (S.knife_lift > 0.0f) {
            v3 e0w = xf(m, fe_l);
            v3 e1w = xf(m, add(fe_l, mk(0.0f, S.knife_lift + T->clear, 0.0f)));
            float cap = cast(env, e0w, e1w) / scale - T->clear;
            if (!(cap > 0.0f))
                cap = 0.0f;
            if (S.knife_lift > cap)
                S.knife_lift = cap;
        }
        if (S.knife_lift > 0.0f) {
            v3 off_l = mk(0.0f, S.knife_lift, 0.0f);
            fe_l = add(fe_l, off_l);
            ft_l = add(ft_l, off_l);
            fe_w = xf(m, fe_l);
            ft_w = xf(m, ft_l);
            knife_off_w = sub(xf(m, off_l), xf(m, mk(0.0f, 0.0f, 0.0f)));
            knife_applied = 1;
        }
    }
#endif

    // ---- 4. write back ----
    st(frame + 0x08, fe_l);
    st(frame + 0x14, ft_l);
    // Follow retains native smoothing; aiming owns the horizontal cache when not display-only.
    if (env->cam_store && aim) {
        env->cam_store[0] = fe_l.x;
        env->cam_store[3] = ft_l.x;
    }
    S.valid = 1;
    S.tick = now;
    // State stays in the *base* frame: the knife lift is our own offset, added once above, so
    // blends, eases and cut starts must not begin from the raised pose (that would apply it
    // twice: measured 250 + 2*612 after a framing change).
    S.fin_eye_w = sub(fe_w, knife_off_w);
    S.fin_tgt_w = sub(ft_w, knife_off_w);
    S.knife_off_w = knife_off_w;
    S.disp_pivot = shown_piv;
    S.was_aim = aim;
    S.frames++;
    if (rep) {
        rep->d_want = L0; rep->d_native = hard; rep->d_probe = S.free0; rep->d_smooth = d_smooth; rep->d_final = d_fin;
        rep->blend = S.blend > S.ease ? S.blend : S.ease;
        rep->blends = S.blends; rep->resets = S.resets; rep->switches = S.switches; rep->aim = aim;
        rep->lift = S.lift; rep->lift_goal = S.lift_goal;
        rep->left = 0; rep->d_left = 0.0f; rep->d_right = 0.0f;
        // The knife lift changes the pose on purpose: the picture is ours, not the native one,
        // so the display hook shows the raised eye.
        rep->native = !aim && !S.follow_guard && !native_smoothed && !(S.blend > 0.0f)
                    && !(S.ease > 0.0f) && !(S.ret_dev > 0.5f) && !knife_applied;
        rep->hold = 0;
        rep->eye[0] = fe_l.x; rep->eye[1] = fe_l.y; rep->eye[2] = fe_l.z;
        rep->tgt[0] = ft_l.x; rep->tgt[1] = ft_l.y; rep->tgt[2] = ft_l.z;
        rep->eye_w[0] = fe_w.x; rep->eye_w[1] = fe_w.y; rep->eye_w[2] = fe_w.z;
        rep->tgt_w[0] = ft_w.x; rep->tgt_w[1] = ft_w.y; rep->tgt_w[2] = ft_w.z;
    }
    return 1;
}

void crm_camera_reset(void)
{
    S.valid = 0;
    S.follow_guard = 0;
    S.native_active = 0;
    S.native_len = 0.0f;
    S.native_vel = 0.0f;
    S.knife_lift = 0.0f;
    S.knife_off_w = mk(0.0f, 0.0f, 0.0f);
}

void crm_camera_shown(const float *eye_w, const float *tgt_w)
{
    v3 e = mk(eye_w[0], eye_w[1], eye_w[2]), t = mk(tgt_w[0], tgt_w[1], tgt_w[2]);
    // The caller reports the picture really shown, which carries the knife offset: store the
    // base pose, so the next blend starts from it and the offset is not counted twice.
    e = sub(e, S.knife_off_w);
    t = sub(t, S.knife_off_w);
    if (S.valid && finite3(e) && finite3(t)) {
        S.fin_eye_w = e;
        S.fin_tgt_w = t;
    }
}
