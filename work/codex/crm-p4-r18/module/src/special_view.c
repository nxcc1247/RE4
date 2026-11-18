// Display-only special-weapon aim session.  See special_view.h for the contract.
#include "special_view.h"

#define SV_PI         3.14159265f
#define SV_BEAM       50000.0f         // ordinary r8_beam_length
#define SV_TORSO      1450.0f          // ordinary r8_torso_height
#define SV_MIN_FWD    16.0f            // ordinary r8_min_forward
#define SV_LOWER_TAN  (-1.2601582f)    // tan(-0.9)
#define SV_UPPER_TAN  1.5574077f       // tan(1.0)
#define SV_PITCH_LIMIT 1.55f           // ordinary r8_view_pitch_limit
#define SV_SETTLE_EPS 0.0006f          // 0.034 deg per frame: native ready has settled
#define SV_SETTLE_MIN 3
#define SV_FRAME_MIN  6
#define SV_FRAME_MAX  90               // 1.5 s at 60 Hz: bounded short initialization
#define SV_CONTROL_EPS 0.02f           // 0.6 deg in native control: real RS/gyro input
#define SV_COORD_LIMIT 1.0e8f
#define SV_DIST_LIMIT  1.0e8f
#define SV_EPOCH_MAX   0xFFFFFFF0u

static struct {
    int active;
    int phase;
    int blocked;
    int kind;
    struct crm_sv_identity id;
    struct crm_sv_snapshot shown;
    struct crm_sv_snapshot g;
    float player[3];
    float target[3];
    float control_seed;
    int control_seeded;
    int target_ready;
    uint32_t hit_kind;
    uint32_t ray_result;
    uint32_t epoch;
    uint32_t frame;
    uint32_t frames;
    uint32_t stable;
    float prev_nat_yaw, prev_nat_pitch;
    float held_yaw, held_pitch;         // last ANCHOR calibration (previous camera tick)
    int calib_set;
    float off_yaw, off_pitch;
    float out_yaw, out_pitch;
    float nat_yaw, nat_pitch;
    uint32_t clear_reason;
} S;

static uint32_t g_epoch;
static struct crm_sv_report R;

static int sv_finite(float v)
{
    union { float f; uint32_t u; } x;
    x.f = v;
    return (x.u & 0x7F800000u) != 0x7F800000u;
}

static int sv_finite3(const float *v)
{
    return v && sv_finite(v[0]) && sv_finite(v[1]) && sv_finite(v[2]);
}

static int sv_in_bounds(const float *v)
{
    for (int k = 0; k < 3; k++)
        if (v[k] < -SV_COORD_LIMIT || v[k] > SV_COORD_LIMIT)
            return 0;
    return 1;
}

static float sv_wrap(float a)
{
    while (a > SV_PI)
        a -= 2.0f * SV_PI;
    while (a < -SV_PI)
        a += 2.0f * SV_PI;
    return a;
}

static int sv_angles(const float *e, const float *t, float *yaw, float *pitch)
{
    if (!sv_finite3(e) || !sv_finite3(t))
        return 0;
    float dx = t[0] - e[0], dy = t[1] - e[1], dz = t[2] - e[2];
    if (!sv_finite(dx) || !sv_finite(dy) || !sv_finite(dz))
        return 0;
    float h = __builtin_sqrtf(dx * dx + dz * dz);
    float l = __builtin_sqrtf(dx * dx + dy * dy + dz * dz);
    if (!sv_finite(h) || !sv_finite(l) || !(l >= 1.0f) || !(l <= SV_DIST_LIMIT))
        return 0;
    float y = crm_atan2f(dx, dz);
    float p = crm_atan2f(dy, h);
    if (!sv_finite(y) || !sv_finite(p))
        return 0;
    *yaw = y;
    *pitch = p;
    return 1;
}

static int sv_same_identity(const struct crm_sv_identity *a)
{
    return a
        && a->owner == S.id.owner
        && a->wstate == S.id.wstate
        && a->gun == S.id.gun
        && a->ctl == S.id.ctl
        && a->scene == S.id.scene
        && a->room == S.id.room
        && a->generation == S.id.generation
        && a->kind == S.id.kind;
}

static void sv_report_sync(void)
{
    R.phase = S.phase;
    R.kind = S.kind;
    R.have_target = S.target_ready;
    R.epoch = S.epoch;
    R.frames = S.frames;
    R.stable = S.stable;
    R.hit_kind = S.hit_kind;
    R.ray_result = S.ray_result;
    R.clear_reason = S.clear_reason;
    R.off_yaw = S.off_yaw;
    R.off_pitch = S.off_pitch;
    R.out_yaw = S.out_yaw;
    R.out_pitch = S.out_pitch;
    R.nat_yaw = S.nat_yaw;
    R.nat_pitch = S.nat_pitch;
}

void crm_sv_cancel(uint32_t reason)
{
    S.active = 0;
    S.phase = CRM_SV_OFF;
    S.blocked = 0;
    S.target_ready = 0;
    S.control_seeded = 0;
    S.control_seed = 0.0f;
    S.off_yaw = S.off_pitch = 0.0f;
    S.out_yaw = S.out_pitch = 0.0f;
    S.nat_yaw = S.nat_pitch = 0.0f;
    S.frames = S.stable = 0;
    S.clear_reason = reason;
    sv_report_sync();
}

void crm_sv_reset(void)
{
    crm_sv_cancel(0);
    g_epoch = 0;
    S.kind = CRM_SV_KIND_NONE;
    S.epoch = 0;
    S.hit_kind = 0;
    S.ray_result = 0;
    S.clear_reason = 0;
    R.cap_g_yaw = R.cap_g_pitch = 0.0f;
    R.cap_shown_yaw = R.cap_shown_pitch = 0.0f;
    sv_report_sync();
}

int crm_sv_active(void)
{
    return S.active;
}

const struct crm_sv_report *crm_sv_report(void)
{
    return &R;
}

int crm_sv_begin(const struct crm_sv_identity *id,
                 const struct crm_sv_snapshot *shown,
                 const struct crm_sv_snapshot *g,
                 const float player[3], float control, uint32_t frame)
{
    // A new press owns this state.  A failed begin must never leave an older
    // session active with a different identity/epoch.
    if (S.active)
        crm_sv_cancel(9);
    if (!id || !shown || !g || !player)
        return 0;
    if (id->kind < CRM_SV_KIND_GRENADE || id->kind > CRM_SV_KIND_RIFLE_B
        || !id->owner || !id->wstate || !id->gun || !id->ctl)
        return 0;
    if (!sv_finite3(shown->eye) || !sv_finite3(shown->tgt)
        || !sv_finite3(g->eye) || !sv_finite3(g->tgt)
        || !sv_finite3(player) || !sv_finite(control))
        return 0;
    if (!sv_in_bounds(shown->eye) || !sv_in_bounds(shown->tgt)
        || !sv_in_bounds(g->eye) || !sv_in_bounds(g->tgt)
        || !sv_in_bounds(player))
        return 0;
    float y, p, gy, gp;
    if (!sv_angles(shown->eye, shown->tgt, &y, &p))
        return 0;
    if (!sv_angles(g->eye, g->tgt, &gy, &gp))
        return 0;

    S.active = 1;
    S.phase = CRM_SV_ANCHOR;
    S.blocked = 0;
    S.kind = id->kind;
    S.id = *id;
    S.shown = *shown;
    S.g = *g;
    for (int k = 0; k < 3; k++)
        S.player[k] = player[k];
    S.target[0] = S.target[1] = S.target[2] = 0.0f;
    S.control_seed = control;
    S.control_seeded = 0;
    S.target_ready = 0;
    S.hit_kind = 0;
    S.ray_result = 0;
    S.epoch = (g_epoch >= SV_EPOCH_MAX) ? 1u : g_epoch + 1u;
    g_epoch = S.epoch;
    S.frame = frame;
    S.frames = 0;
    S.stable = 0;
    S.prev_nat_yaw = S.prev_nat_pitch = 0.0f;
    S.held_yaw = S.held_pitch = 0.0f;
    S.calib_set = 0;
    S.off_yaw = S.off_pitch = 0.0f;
    S.out_yaw = S.out_pitch = 0.0f;
    S.nat_yaw = S.nat_pitch = 0.0f;
    S.clear_reason = 0;

    R.cap_g_yaw = gy * 57.29578f;
    R.cap_g_pitch = gp * 57.29578f;
    R.cap_shown_yaw = y * 57.29578f;
    R.cap_shown_pitch = p * 57.29578f;
    for (int k = 0; k < 3; k++) {
        R.target[k] = 0.0f;
        R.player[k] = player[k];
    }
    sv_report_sync();
    return 1;
}

int crm_sv_tick(const struct crm_sv_identity *id, int scope, uint32_t frame)
{
    if (!S.active)
        return 0;
    if (!sv_same_identity(id)) {
        crm_sv_cancel(1);
        return 0;
    }
    S.frame = frame;
    if (scope) {
        if (S.phase != CRM_SV_SCOPE) {
            S.phase = CRM_SV_SCOPE;   // explicit handoff: scope own optics, no bias
            S.blocked = 1;
            S.off_yaw = S.off_pitch = 0.0f;
            sv_report_sync();
        }
        return 1;
    }
    if (S.blocked || S.phase == CRM_SV_SCOPE)
        return 1;                     // stays invalid until release/new press
    return 1;
}

// Select a legal display target with the camera-collision ABI used by this
// module: main+0x10940 fills hit/normal and returns a bitmask; bit0 is the
// hit flag.  This is NOT main+0x1D1980 (the ordinary r8 capture, which returns
// kind 1..3 and rewrites its `to` vector); its return must not be read as a
// kind.  A hit is used only when it is at least 16 in front of the torso,
// otherwise the 50 m far point is used.  Elevation is clamped to the ordinary
// [-0.9, +1.0] rad pose range.
static int sv_select_target(cam_ray_fn ray)
{
    float de[3] = {S.shown.tgt[0] - S.shown.eye[0],
                   S.shown.tgt[1] - S.shown.eye[1],
                   S.shown.tgt[2] - S.shown.eye[2]};
    float len = __builtin_sqrtf(de[0] * de[0] + de[1] * de[1] + de[2] * de[2]);
    if (!sv_finite(len) || !(len >= 1.0f))
        return 0;
    float dir[3] = {de[0] / len, de[1] / len, de[2] / len};
    float far[3] = {S.shown.eye[0] + dir[0] * SV_BEAM,
                    S.shown.eye[1] + dir[1] * SV_BEAM,
                    S.shown.eye[2] + dir[2] * SV_BEAM};
    float target[3];
    float hit[3] = {0.0f, 0.0f, 0.0f};
    float nrm[3] = {0.0f, 0.0f, 0.0f};
    uint32_t result = 0;
    if (ray)
        result = ray(hit, nrm, S.shown.eye[0], S.shown.eye[1], S.shown.eye[2],
                     far[0], far[1], far[2]);
    S.ray_result = result;
    if (result & 1u) {
        float fx = hit[0] - S.player[0];
        float fy = hit[1] - (S.player[1] + SV_TORSO);
        float fz = hit[2] - S.player[2];
        float dot = fx * dir[0] + fy * dir[1] + fz * dir[2];
        if (!sv_finite(dot) || !(dot >= SV_MIN_FWD))
            return 0;                 // contact behind the body: preserve the block
        target[0] = hit[0];
        target[1] = hit[1];
        target[2] = hit[2];
    } else {
        target[0] = far[0];
        target[1] = far[1];
        target[2] = far[2];
    }
    if (!sv_finite3(target) || !sv_in_bounds(target))
        return 0;
    float hx = target[0] - S.player[0];
    float hz = target[2] - S.player[2];
    float h = __builtin_sqrtf(hx * hx + hz * hz);
    if (!sv_finite(h) || !(h >= 1.0f) || !(h <= SV_DIST_LIMIT))
        return 0;
    float dy = target[1] - (S.player[1] + SV_TORSO);
    if (!sv_finite(dy))
        return 0;
    float lo = h * SV_LOWER_TAN, hi = h * SV_UPPER_TAN;
    if (dy < lo)
        dy = lo;
    if (dy > hi)
        dy = hi;
    target[1] = S.player[1] + SV_TORSO + dy;
    if (!sv_finite3(target))
        return 0;
    for (int k = 0; k < 3; k++) {
        S.target[k] = target[k];
        R.target[k] = target[k];
    }
    S.hit_kind = (result & 1u) ? 1u : 0u;
    S.target_ready = 1;
    return 1;
}

int crm_sv_seed_for_body(const struct crm_sv_identity *id, const float player_now[3],
                         cam_ray_fn ray, float *body_yaw, float target[3])
{
    if (!id || !player_now || !body_yaw || !target)
        return 0;
    if (!S.active || !S.epoch || !sv_same_identity(id))
        return 0;
    if (S.blocked || S.phase == CRM_SV_SCOPE || S.phase == CRM_SV_INVALID)
        return 0;
    if (!S.target_ready && !sv_select_target(ray))
        return 0;
    float dx = S.shown.tgt[0] - S.shown.eye[0];
    float dz = S.shown.tgt[2] - S.shown.eye[2];
    if (!sv_finite(dx) || !sv_finite(dz))
        return 0;
    float yaw = crm_atan2f(dx, dz);
    if (!sv_finite(yaw))
        return 0;
    float t[3] = {S.target[0] + (player_now[0] - S.player[0]),
                  S.target[1] + (player_now[1] - S.player[1]),
                  S.target[2] + (player_now[2] - S.player[2])};
    if (!sv_finite3(t) || !sv_in_bounds(t))
        return 0;
    *body_yaw = yaw;
    for (int k = 0; k < 3; k++)
        target[k] = t[k];
    sv_report_sync();
    return 1;
}

int crm_sv_direction(const struct crm_sv_input *in, cam_ray_fn ray,
                     float *yaw, float *pitch)
{
    if (!in || !yaw || !pitch || !S.active || S.blocked
        || S.phase == CRM_SV_SCOPE || S.phase == CRM_SV_INVALID)
        return 0;
    if (!sv_same_identity(&in->id))
        return 0;
    if (!sv_finite3(in->player) || !sv_finite(in->control)
        || !sv_finite3(in->g_eye) || !sv_finite3(in->g_tgt))
        return 0;
    if (!sv_in_bounds(in->player) || !sv_in_bounds(in->g_eye) || !sv_in_bounds(in->g_tgt))
        return 0;
    if (!S.target_ready && !sv_select_target(ray)) {
        S.phase = CRM_SV_INVALID;
        sv_report_sync();
        return 0;
    }

    float nat_y, nat_p;
    if (!sv_angles(in->g_eye, in->g_tgt, &nat_y, &nat_p)) {
        sv_report_sync();
        return 0;
    }
    float pt[3] = {S.target[0] + (in->player[0] - S.player[0]),
                   S.target[1] + (in->player[1] - S.player[1]),
                   S.target[2] + (in->player[2] - S.player[2])};
    if (!sv_finite3(pt))
        return 0;
    float des_y, des_p;
    if (!sv_angles(in->g_eye, pt, &des_y, &des_p)) {
        sv_report_sync();
        return 0;
    }
    if (des_p > SV_PITCH_LIMIT)
        des_p = SV_PITCH_LIMIT;
    else if (des_p < -SV_PITCH_LIMIT)
        des_p = -SV_PITCH_LIMIT;
    if (!sv_finite(des_y) || !sv_finite(des_p))
        return 0;

    float off_y = sv_wrap(des_y - nat_y);
    float off_p = des_p - nat_p;
    if (!sv_finite(off_y) || !sv_finite(off_p))
        return 0;
    S.nat_yaw = nat_y;
    S.nat_pitch = nat_p;

    if (S.phase == CRM_SV_ANCHOR && !in->camera_tick) {
        // An intermediate display copy of the same camera frame: keep the
        // picture pinned, but only the frame's last copy may decide the handoff
        // calibration (and therefore what a handoff freezes).
        S.off_yaw = off_y;
        S.off_pitch = off_p;
        S.out_yaw = des_y;
        S.out_pitch = des_p;
    } else if (S.phase == CRM_SV_ANCHOR) {
        // Calibrate only during the short initialization.  RELATIVE must keep
        // this frozen offset; writing desired-native every frame would pin the
        // display to desired and freeze native RS/gyro input.
        int taken = 0;
        if (!S.control_seeded) {
            S.control_seed = in->control;   // after the native 318F50 seed
            S.control_seeded = 1;
        } else if (sv_finite(S.control_seed)
                   && __builtin_fabsf(in->control - S.control_seed) > SV_CONTROL_EPS) {
            taken = 1;                      // real native vertical control (RS/gyro)
        }
        // A held horizontal stick is input too, but native yaw alone cannot prove
        // it: the automatic ready/raise camera turns the picture on its own.  The
        // caller therefore supplies the P4R1-verified mapped right-stick flag
        // (right_camera_vector, already dead-zoned and layout-mapped); 1 means the
        // player is really pushing.  Noise and native animation never set it.
        if (in->right_stick)
            taken = 1;
        if (S.frames == 0) {
            S.stable = 0;
        } else {
            float d = __builtin_fabsf(nat_y - S.prev_nat_yaw)
                    + __builtin_fabsf(nat_p - S.prev_nat_pitch);
            if (sv_finite(d) && d < SV_SETTLE_EPS)
                S.stable++;
            else
                S.stable = 0;
        }
        S.prev_nat_yaw = nat_y;
        S.prev_nat_pitch = nat_p;
        S.frames++;
        int settled = S.frames >= SV_FRAME_MIN && S.stable >= SV_SETTLE_MIN;
        if (!taken && !settled && S.frames < SV_FRAME_MAX) {
            S.off_yaw = off_y;
            S.off_pitch = off_p;
            S.held_yaw = off_y;             // handoff calibration of this frame
            S.held_pitch = off_p;
            S.calib_set = 1;
            S.out_yaw = des_y;
            S.out_pitch = des_p;
        } else {
            // Handoff.  Only a real input takeover freezes the calibration of the
            // previous camera frame, so the native step produced by the input that
            // triggered it is displayed instead of being absorbed into a fresh
            // offset (a real input step must never be swallowed).  Everything else
            // (settle, 90-frame timeout, or the very first camera tick where there
            // is no previous frame) keeps this frame's own calibration: the first
            // usable frame still shows the prepress target, and only the next
            // frame follows native motion.
            if (taken && S.calib_set) {
                S.off_yaw = S.held_yaw;
                S.off_pitch = S.held_pitch;
            } else {
                S.off_yaw = off_y;
                S.off_pitch = off_p;
            }
            S.phase = CRM_SV_RELATIVE;
            float oy = nat_y + S.off_yaw;
            float op = nat_p + S.off_pitch;
            if (op > SV_PITCH_LIMIT)
                op = SV_PITCH_LIMIT;
            else if (op < -SV_PITCH_LIMIT)
                op = -SV_PITCH_LIMIT;
            if (!sv_finite(oy) || !sv_finite(op))
                return 0;
            S.out_yaw = oy;
            S.out_pitch = op;
        }
    } else {
        float oy = nat_y + S.off_yaw;
        float op = nat_p + S.off_pitch;
        if (op > SV_PITCH_LIMIT)
            op = SV_PITCH_LIMIT;
        else if (op < -SV_PITCH_LIMIT)
            op = -SV_PITCH_LIMIT;
        if (!sv_finite(oy) || !sv_finite(op))
            return 0;
        S.out_yaw = oy;
        S.out_pitch = op;
    }
    *yaw = S.out_yaw;
    *pitch = S.out_pitch;
    sv_report_sync();
    return 1;
}

int crm_sv_compose(const struct crm_sv_input *in, float yaw, float pitch,
                   float out_tgt[3])
{
    if (!in || !out_tgt || !sv_finite(yaw) || !sv_finite(pitch))
        return 0;
    float dx = in->g_tgt[0] - in->g_eye[0];
    float dy = in->g_tgt[1] - in->g_eye[1];
    float dz = in->g_tgt[2] - in->g_eye[2];
    float len = __builtin_sqrtf(dx * dx + dy * dy + dz * dz);
    if (!sv_finite(len) || !(len >= 1.0f) || !(len <= SV_DIST_LIMIT))
        return 0;
    float cp = crm_cosf(pitch), sp = crm_sinf(pitch);
    float sy = crm_sinf(yaw), cy = crm_cosf(yaw);
    out_tgt[0] = in->g_eye[0] + len * cp * sy;
    out_tgt[1] = in->g_eye[1] + len * sp;
    out_tgt[2] = in->g_eye[2] + len * cp * cy;
    if (!sv_finite3(out_tgt) || !sv_in_bounds(out_tgt))
        return 0;
    return 1;
}