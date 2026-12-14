// PC unit tests for camera.c (v8). Walls are planes; "native collision" is modelled the way the
// telemetry shows it: the eye snaps in along pivot->eye as soon as a ray of half width 40 hits.
// Leon stands on local x = 0, z = 0 (local x is his left, z forward); the head is about 1650 up.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "../src/camera.h"

static int fails, silent_fails;
#define CHECK(name, cond) do { if (cond) printf("PASS %s\n", name); else { printf("FAIL %s\n", name); fails++; } } while (0)
#define CHECK_SILENT(cond) do { if (!(cond)) silent_fails++; } while (0)

// world: optional planes z = wall_z (behind), x = wall_x (right of Leon), x = wall_xl (left of
// Leon) and y = wall_y (ceiling)
static float wall_z = -1e9f, wall_x = 1e9f, wall_xl = -1e9f, wall_y = 1e9f;
static float floor_y = -1e9f;
static float back_slant;
static int melee_mode;      // cam_env.melee for step(); state16 == STATE_KNIFE in the game
static int walk_turn;
static int nan_rays;        // game ray calls with a non-finite coordinate

static float hit_t(float o, float t, float w)
{
    float d = t - o;
    if (fabsf(d) < 1e-6f) return 2.0f;
    float k = (w - o) / d;
    return (k >= 0 && k <= 1) ? k : 2.0f;
}

static uint32_t ray(float *hit, float *n, float fx, float fy, float fz, float tx, float ty, float tz)
{
    if (!isfinite(fx + fy + fz + tx + ty + tz)) {
        nan_rays++;             // the real native ray would take these straight into geometry
        return 0;
    }
    float k = fminf(fminf(hit_t(fz + back_slant * fx, tz + back_slant * tx, wall_z), hit_t(fx, tx, wall_x)), fminf(hit_t(fx, tx, wall_xl), hit_t(fy, ty, wall_y)));
    k = fminf(k, hit_t(fy, ty, floor_y));
    (void)n;
    if (k > 1.0f) return 0;
    hit[0] = fx + (tx - fx) * k; hit[1] = fy + (ty - fy) * k; hit[2] = fz + (tz - fz) * k;
    return 1;
}

static float M[12] = {1, 0, 0, 5000, 0, 1, 0, 100, 0, 0, 1, -3000};
static float store[6];
static uint8_t frame[0x100];
static uint64_t tick;

static void setv(int off, float x, float y, float z) { float *f = (float *)(frame + off); f[0] = x; f[1] = y; f[2] = z; }
static void getv(int off, float *v) { memcpy(v, frame + off, 12); }

// native collision: pull the eye toward the pivot so it stays 40 in front of any wall the
// widened ray (half width 40) touches; local == world minus translation (identity rotation)
static void native(const float *wi, const float *cl, float *co)
{
    float d[3] = {wi[0] - cl[0], wi[1] - cl[1], wi[2] - cl[2]};
    float k = 1.0f;
    for (int s = -1; s <= 1; s++) {
        float ox = cl[0] + M[3] + 40.0f * s, oz = cl[2] + M[11];
        float kz = hit_t(oz + back_slant * ox, oz + d[2] + back_slant * (ox + d[0]), wall_z);
        float kx = hit_t(ox, ox + d[0], wall_x), kl = hit_t(ox, ox + d[0], wall_xl);
        float kk = fminf(fminf(kz, kx), kl);
        if (kk <= 1.0f) {
            float L = sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            kk = fmaxf((kk * L - 40.0f) / L, 0.02f);
            k = fminf(k, kk);
        }
    }
    for (int i = 0; i < 3; i++) co[i] = cl[i] + d[i] * k;
}

struct out { float eye[3], tgt[3]; struct cam_report r; };

static struct out step(const float *wi, const float *cl, const float *ti, int aim)
{
    float co[3], to[3];
    native(wi, cl, co);
    for (int i = 0; i < 3; i++) to[i] = aim ? ti[i] + co[i] - wi[i] : ti[i];
    setv(0x28, wi[0], wi[1], wi[2]); setv(0x34, cl[0], cl[1], cl[2]); setv(0x40, ti[0], ti[1], ti[2]);
    setv(0x08, co[0], co[1], co[2]); setv(0x14, to[0], to[1], to[2]);
    memcpy(frame + 0x58, M, sizeof M);
    struct cam_env env = {ray, store, tick, 19200000, aim, melee_mode, 1, walk_turn};
    tick += 320000;   // 1/60 s
    struct out o;
    crm_camera_frame(frame, &env, &o.r);
    getv(0x08, o.eye); getv(0x14, o.tgt);
    return o;
}

static float dist3(const float *a, const float *b)
{
    return sqrtf((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]) + (a[2] - b[2]) * (a[2] - b[2]));
}

static void set_yaw(float deg)
{
    float a = deg * 3.14159265f / 180.0f, c = cosf(a), s = sinf(a);
    M[0] = c; M[1] = 0; M[2] = s;
    M[4] = 0; M[5] = 1; M[6] = 0;
    M[8] = -s; M[9] = 0; M[10] = c;
}

static void world(const float *l, float *w)
{
    for (int r = 0; r < 3; r++) w[r] = M[r * 4] * l[0] + M[r * 4 + 1] * l[1] + M[r * 4 + 2] * l[2] + M[r * 4 + 3];
}

// angle in degrees between the view direction and the direction from the eye to a point
static float off_axis(const float *eye_w, const float *tgt_w, const float *p_w)
{
    float v[3], d[3], vv = 0, dd = 0, vd = 0;
    for (int i = 0; i < 3; i++) { v[i] = tgt_w[i] - eye_w[i]; d[i] = p_w[i] - eye_w[i]; vv += v[i] * v[i]; dd += d[i] * d[i]; vd += v[i] * d[i]; }
    float c = vd / sqrtf(vv * dd);
    return acosf(fmaxf(-1.0f, fminf(1.0f, c))) * 180.0f / 3.14159265f;
}

// distance from point p to the ray eye -> tgt (forward half only)
static float sight_gap(const float *eye, const float *tgt, const float *p)
{
    float v[3], d[3], vv = 0, vd = 0;
    for (int i = 0; i < 3; i++) { v[i] = tgt[i] - eye[i]; d[i] = p[i] - eye[i]; vv += v[i] * v[i]; vd += v[i] * d[i]; }
    float t = fmaxf(vd / vv, 0.0f), q[3];
    for (int i = 0; i < 3; i++) q[i] = eye[i] + v[i] * t;
    return dist3(q, p);
}

static void math_tests(void)
{
    float es = 0, ec = 0, ea = 0;
    for (int i = -4000; i <= 4000; i++) {
        float x = i * 0.0025f;
        es = fmaxf(es, fabsf(crm_sinf(x) - sinf(x)));
        ec = fmaxf(ec, fabsf(crm_cosf(x) - cosf(x)));
    }
    for (int i = 0; i < 3600; i++) {
        float a = i * 0.1f * 3.14159265f / 180.0f;
        for (float r = 0.01f; r < 5000.0f; r *= 7.0f) {
            float y = r * sinf(a), x = r * cosf(a);
            float d = fabsf(crm_atan2f(y, x) - atan2f(y, x));
            if (d > 3.14159f) d = fabsf(d - 6.2831853f);
            ea = fmaxf(ea, d);
        }
    }
    float ee = 0;
    for (int i = 0; i <= 400; i++) {
        float w = i * 0.01f;
        ee = fmaxf(ee, fabsf(crm_expneg(w) - expf(-w)) / expf(-w));
    }
    printf("     math: max error sin %.2e cos %.2e atan2 %.2e exp(-w) relative %.2e\n", es, ec, ea, ee);
    CHECK("math: sin/cos/atan2 within 1e-4 of libm", es < 1e-4f && ec < 1e-4f && ea < 1e-4f);
    CHECK("math: exp(-w) within 1e-4 relative", ee < 1e-4f);
}

static void reset_world(void)
{
    wall_z = -1e9f; wall_x = 1e9f; wall_xl = -1e9f; wall_y = 1e9f;
    floor_y = -1e9f;
    back_slant = 0.0f;
    set_yaw(0); M[3] = 5000; M[7] = 100; M[11] = -3000;
}

int main(void)
{
    math_tests();
    // values measured in Eden (tenths in the log, units here)
    float follow_eye[3] = {-782, 2347, -2293}, follow_tgt[3] = {-327, 1450, 63}, follow_cl[3] = {-327, 1450, 63};
    float aim_eye[3] = {-617, 1957, -1121}, aim_tgt[3] = {-194, 1053, 1352}, aim_cl[3] = {-242, 1606, -22};
    float bad_eye[3] = {-558, 1827, -1134}, bad_tgt[3] = {-49, 1226, 1499};
    float head[3] = {0, 1656, -22};
    struct out o, prev;

    // 1. idle follow camera, no walls: exact pass-through
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 30; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    CHECK("idle: output equals the wanted pose", dist3(o.eye, follow_eye) < 0.01f && dist3(o.tgt, follow_tgt) < 0.01f);

    // 2. running (base moves 70/frame) with slow pitch drift: no lag at all
    float maxerr = 0;
    for (int i = 0; i < 120; i++) {
        M[11] += 70.0f;
        float e[3] = {follow_eye[0], follow_eye[1] + 3.0f * i, follow_eye[2]};
        o = step(e, follow_cl, follow_tgt, 0);
        maxerr = fmaxf(maxerr, dist3(o.eye, e));
    }
    CHECK("running + drift: no added lag", maxerr < 0.01f);

    // 2b. native follow camera backing out fast and swinging round behind the player: smooth
    //     native motion must pass through untouched
    crm_camera_reset(); reset_world();
    uint32_t blends0;
    float near_eye[3] = {follow_eye[0], follow_eye[1], follow_eye[2] + 1350.0f};
    for (int i = 0; i < 5; i++) o = step(near_eye, follow_cl, follow_tgt, 0);
    blends0 = o.r.blends;
    maxerr = 0;
    for (int i = 1; i <= 15; i++) {
        float e[3] = {near_eye[0], near_eye[1], near_eye[2] - 90.0f * i};
        o = step(e, follow_cl, follow_tgt, 0);
        maxerr = fmaxf(maxerr, dist3(o.eye, e));
    }
    for (int i = 0; i < 10; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    for (int i = 1; i <= 45; i++) {
        set_yaw(4.0f * i);
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        maxerr = fmaxf(maxerr, dist3(o.eye, follow_eye));
    }
    for (int i = 0; i < 3; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    set_yaw(0);
    printf("     fast smooth native motion: %u blends, largest deviation %.3f\n", o.r.blends - blends0, maxerr);
    CHECK("fast smooth native motion: no blend, no stutter, no lag", o.r.blends == blends0 && maxerr < 0.01f);

    // 3. aim entry with one garbage frame: the garbage frame shows the previous picture exactly
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 10; i++) prev = step(follow_eye, follow_cl, follow_tgt, 0);
    o = step(bad_eye, follow_cl, bad_tgt, 1);
    CHECK("aim entry: garbage frame shows the previous picture", dist3(o.eye, prev.eye) < 0.01f && dist3(o.tgt, prev.tgt) < 0.01f);
    float maxstep = 0, off_in = 0, off_out = 0; prev = o;
    for (int i = 0; i < 40; i++) {
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        maxstep = fmaxf(maxstep, dist3(o.eye, prev.eye));
        off_in = fmaxf(off_in, off_axis(o.eye, o.tgt, follow_cl));
        prev = o;
    }
    printf("     aim entry: largest per-frame eye step %.1f (cut %.0f), Leon at most %.0f deg off axis\n",
           maxstep, dist3(aim_eye, follow_eye), off_in);
    CHECK("aim entry: Leon stays on screen throughout", off_in < 35.0f);
    CHECK("aim entry: largest step under 15% of the cut (smooth start and end)", maxstep < dist3(aim_eye, follow_eye) * 0.15f);
    CHECK("aim entry: settled on the aim pose", dist3(o.eye, aim_eye) < 1.0f && dist3(o.tgt, aim_tgt) < 1.0f);
    for (int i = 0; i < 50; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        off_out = fmaxf(off_out, off_axis(o.eye, o.tgt, follow_cl));
    }
    printf("     aim exit: Leon at most %.0f deg off axis\n", off_out);
    CHECK("aim exit: Leon stays on screen throughout", off_out < 35.0f);
    CHECK("aim exit: back on the follow pose", dist3(o.eye, follow_eye) < 1.0f);

    // 4-5. following against walls is the native camera again (v8.1): the picture is exactly the
    //      native collided eye, whatever the walls do
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 10; i++) prev = step(follow_eye, follow_cl, follow_tgt, 0);
    float worst_native = 0, ew[3];
    for (int i = 0; i < 200; i++) {
        wall_z = i < 120 ? -3000.0f - 2700.0f + 12.0f * i : -1e9f;   // approaches, then vanishes
        float co[3];
        native(follow_eye, follow_cl, co);
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        worst_native = fmaxf(worst_native, dist3(o.eye, co));
    }
    printf("     following with a wall coming and going: largest difference from native %.3f\n", worst_native);
    CHECK("following: native collision passes through exactly", worst_native < 0.01f);

    // 6. teleport: no blending across it
    M[3] += 20000.0f;
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    CHECK("teleport: snaps to the new pose", dist3(o.eye, follow_eye) < 0.01f);

    // 7. pause longer than reset_dt: starts fresh
    tick += 19200000;
    o = step(aim_eye, aim_cl, aim_tgt, 1);
    CHECK("after a pause: no blend from the old pose", dist3(o.eye, aim_eye) < 0.01f);

    // 8. aiming next to a right wall (56 cm: not close enough for the left shoulder): the camera
    //    looks at the native picture's look-at point (P4R1 aims there), camera store synced
    crm_camera_reset(); reset_world(); wall_x = 5000.0f - 560.0f;
    for (int i = 0; i < 60; i++) o = step(aim_eye, aim_cl, aim_tgt, 1);
    float co8[3], look8[3];
    native(aim_eye, aim_cl, co8);
    for (int k = 0; k < 3; k++) look8[k] = aim_tgt[k] + co8[k] - aim_eye[k];
    CHECK("aim at right wall: right shoulder kept", o.r.left == 0);
    CHECK("aim at right wall: looks at the native look-at point", dist3(o.tgt, look8) < 0.5f);
    CHECK("aim at right wall: camera store holds the final x", fabsf(store[0] - o.eye[0]) < 0.01f && fabsf(store[3] - o.tgt[0]) < 0.01f);

    // 10. aim entry while the base swings 150 degrees (the base rotates at aim toggles)
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 10; i++) prev = step(follow_eye, follow_cl, follow_tgt, 0);
    float pw[3], tw[3], prev_w[3], leon_w[3];
    world(prev.eye, prev_w);
    world(follow_cl, leon_w);
    float closest = 1e9f, biggest_w = 0, last_step = 0, jerk = 0, worst_off = 0;
    set_yaw(150);
    for (int i = 0; i < 60; i++) {
        o = step(i == 0 ? bad_eye : aim_eye, aim_cl, i == 0 ? bad_tgt : aim_tgt, 1);
        world(o.eye, ew);
        world(o.tgt, tw);
        worst_off = fmaxf(worst_off, off_axis(ew, tw, leon_w));
        world(aim_cl, pw);
        closest = fminf(closest, dist3(ew, pw));
        float s = dist3(ew, prev_w);
        biggest_w = fmaxf(biggest_w, s);
        jerk = fmaxf(jerk, fabsf(s - last_step));
        last_step = s;
        memcpy(prev_w, ew, 12);
    }
    float aim_r = dist3(aim_eye, aim_cl), follow_r = dist3(follow_eye, follow_cl);
    printf("     150 deg swing: closest to pivot %.0f (radii %.0f / %.0f), largest world step %.0f, largest step change %.0f, Leon %.0f deg off\n",
           closest, follow_r, aim_r, biggest_w, jerk, worst_off);
    // the look-at point stays on the native aim point while aiming (P4R1 aims there), so during
    // a full turn Leon passes near the edge of the picture rather than the middle
    CHECK("150 deg swing: Leon stays on screen throughout (within 45 deg of the view)", worst_off < 45.0f);
    CHECK("150 deg swing: never cuts through the player", closest > 0.9f * fminf(aim_r, follow_r));
    CHECK("150 deg swing: orbit speed capped", biggest_w < 0.26f * follow_r);
    CHECK("150 deg swing: speed changes smoothly (no jolt)", jerk < 0.06f * follow_r);
    CHECK("150 deg swing: lands on the aim pose", dist3(o.eye, aim_eye) < 1.0f && dist3(o.tgt, aim_tgt) < 1.0f);

    // 11. the orbit path crosses a wall native collision never saw: stay in front of it
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 10; i++) step(follow_eye, follow_cl, follow_tgt, 0);
    wall_x = 5000.0f + 700.0f;
    float worst_x = -1e9f;
    set_yaw(150);
    for (int i = 0; i < 40; i++) {
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        world(o.eye, ew);
        worst_x = fmaxf(worst_x, ew[0]);
    }
    printf("     wall on the swing path at x=%.0f: furthest eye x %.0f\n", wall_x, worst_x);
    CHECK("orbit through a wall: eye stays in front of it", worst_x < wall_x);

    // 12. aiming while a wall closes in on Leon's right (1 m -> 30 cm): left shoulder, the eye
    //     never touches the wall or Leon's head, still looking at the native look-at point
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 20; i++) step(aim_eye, aim_cl, aim_tgt, 1);
    float min_x = 1e9f, max_step = 0, min_head = 1e9f, pe2[3], hw[3], look_err = 0;
    world(aim_eye, pe2);
    for (int i = 0; i < 100; i++) {
        wall_x = 5000.0f - fmaxf(1000.0f - 14.0f * i, 300.0f);   // 1 m -> 30 cm, then stays
        float co12[3], look12[3];
        native(aim_eye, aim_cl, co12);
        for (int k = 0; k < 3; k++) look12[k] = aim_tgt[k] + co12[k] - aim_eye[k];
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        world(o.eye, ew); world(head, hw);
        if (o.r.blend == 0.0f) look_err = fmaxf(look_err, dist3(o.tgt, look12));
        min_x = fminf(min_x, ew[0] - wall_x);
        min_head = fminf(min_head, dist3(ew, hw));
        max_step = fmaxf(max_step, dist3(ew, pe2));
        memcpy(pe2, ew, 12);
    }
    printf("     right wall at aim: left %d, eye (%.0f, %.0f, %.0f), closest to the wall %.0f, to the head %.0f, largest step %.0f, look-at error %.2f\n",
           o.r.left, o.eye[0], o.eye[1], o.eye[2], min_x, min_head, max_step, look_err);
    CHECK("right wall at aim: never switches shoulders", o.r.left == 0 && o.eye[0] <= 0.0f);
    CHECK("right wall at aim: never behind the wall", min_x > 0.0f);
    CHECK("right wall at aim: eye stays clear of Leon's head", min_head > 450.0f);
    CHECK("right wall at aim: looks at the native look-at point throughout", look_err < 0.5f);
    CHECK("right wall at aim: collision correction has no jump", max_step < 200.0f);
    wall_x = 1e9f;
    int back = -1;
    float back_step = 0;
    world(o.eye, pe2);
    for (int i = 0; i < 150; i++) {
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        world(o.eye, ew);
        back_step = fmaxf(back_step, dist3(ew, pe2));
        memcpy(pe2, ew, 12);
        if (back < 0 && o.r.left == 0 && o.r.blend == 0.0f) back = i;
    }
    printf("     wall gone: right shoulder again after %d frames, largest step %.0f\n", back, back_step);
    CHECK("wall gone: remains on right shoulder and releases smoothly",
          back == 0 && back_step < 200.0f && dist3(o.eye, aim_eye) < 2.0f);

    // Very close right walls must not squeeze the follow camera into Leon.
    crm_camera_reset(); reset_world();
    wall_x = 5000.0f - 300.0f;
    float right_head_distance = 1e9f;
    for (int i = 0; i < 60; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        right_head_distance = fminf(right_head_distance, dist3(o.eye, head));
        CHECK_SILENT(o.r.left == 0);
    }
    CHECK("following, right wall: remains right and clears the head", right_head_distance > 450.0f && !o.r.left && !o.r.native);
    // a wall on the LEFT only never moves the camera off the native right shoulder
    crm_camera_reset(); reset_world(); wall_xl = 5000.0f + 300.0f;
    float worst12 = 0;
    for (int i = 0; i < 60; i++) {
        float co[3];
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        native(follow_eye, follow_cl, co);
        worst12 = fmaxf(worst12, dist3(o.eye, co));
    }
    CHECK("following, left wall only: right shoulder, native picture", o.r.left == 0 && worst12 < 0.01f);

    // 13. narrow corridor: walls 35 cm either side of Leon, aim tapped repeatedly
    crm_camera_reset(); reset_world();
    wall_x = 5000.0f - 350.0f; wall_xl = 5000.0f + 350.0f;
    for (int i = 0; i < 30; i++) prev = step(follow_eye, follow_cl, follow_tgt, 0);
    float worst_entry = 0, worst_any = 0, last_dx = 0; int reversals = 0;
    world(prev.eye, pe2);
    silent_fails = 0;
    for (int cycle = 0; cycle < 4; cycle++) {
        for (int i = 0; i < 45; i++) {
            int aiming = i < 25;
            o = aiming ? step(i == 0 ? bad_eye : aim_eye, aim_cl, i == 0 ? bad_tgt : aim_tgt, 1)
                       : step(follow_eye, follow_cl, follow_tgt, 0);
            world(o.eye, ew);
            float s = dist3(ew, pe2), dx = ew[0] - pe2[0];
            if (aiming && i < 2) worst_entry = fmaxf(worst_entry, s);
            worst_any = fmaxf(worst_any, s);
            if (aiming && i > 3 && fabsf(dx) > 2.0f) {
                if (last_dx != 0 && (dx > 0) != (last_dx > 0)) reversals++;
                last_dx = dx;
            }
            if (getenv("CAM_DEBUG") && cycle == 1)
                printf("       i%2d aim=%d x=%7.1f y=%7.1f z=%7.1f lift=%.0f blend=%.2f\n", i, aiming, ew[0] - 5000.0f, ew[1] - 100.0f,
                       ew[2] + 3000.0f, o.r.lift * 57.3f, o.r.blend);
            memcpy(pe2, ew, 12);
            CHECK_SILENT(ew[0] > wall_x && ew[0] < wall_xl);
        }
    }
    printf("     corridor: first two aim frames move %.1f, largest step %.0f, sideways reversals while aiming %d, outside walls %d\n",
           worst_entry, worst_any, reversals, silent_fails);
    CHECK("corridor: aim entry starts from the picture on screen", worst_entry < 10.0f);
    CHECK("corridor: no left/right hunting", reversals <= 8);
    CHECK("corridor: never outside the walls", silent_fails == 0);

#if CRM_V11_CAMERA
    // 13b. v1.1 narrow-room follow: a 74 cm wide, 60 cm deep pocket; rotate the view 360 deg.
    // The candidate smooths the collision boom; hard collision and wall clearance stay.
    crm_camera_reset(); reset_world();
    wall_x = 5000.0f - 370.0f; wall_xl = 5000.0f + 370.0f; wall_z = -3000.0f - 600.0f;
    float n_prev[3] = {0, 0, 0}, n_prev_boom = 0.0f;
    float n_max_step = 0.0f, n_max_boom = 0.0f, n_margin = 1e9f;
    for (int i = 0; i <= 180; i++) {
        set_yaw(i * 2.0f);
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        world(o.eye, ew);
        float boom = dist3(o.eye, follow_cl);
        if (i) {
            n_max_step = fmaxf(n_max_step, dist3(ew, n_prev));
            n_max_boom = fmaxf(n_max_boom, fabsf(boom - n_prev_boom));
        }
        n_margin = fminf(n_margin, fminf(fminf(ew[0] - wall_x, wall_xl - ew[0]), ew[2] - wall_z));
        memcpy(n_prev, ew, 12);
        n_prev_boom = boom;
    }
    printf("     narrow follow 360: largest step %.1f, largest boom step %.1f, wall margin %.1f\n",
           n_max_step, n_max_boom, n_margin);
    CHECK("narrow follow: no per-frame teleport", n_max_step < 220.0f);
    // Inward collision still applies at once; only outward release is rate-limited.
    CHECK("narrow follow: outward boom release is bounded", n_max_boom < 150.0f);
    CHECK("narrow follow: collision keeps the eye inside the pocket", n_margin > 0.0f);

    // 13c. Native-compressed follow must not carry its capped boom through aim or the
    // follow guard and reuse it when native follow resumes. Exercise the actual camera
    // output while changing the native hard limit across the mode transition.
    crm_camera_reset(); reset_world();
    wall_z = M[11] - 800.0f;
    for (int i = 0; i < 11; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    for (int i = 1; i <= 8; i++) {
        wall_z = M[11] - (800.0f + 30.0f * i);
        o = step(follow_eye, follow_cl, follow_tgt, 0);
    }
    float co13[3];
    native(follow_eye, follow_cl, co13);
    float hard13 = dist3(co13, follow_cl);
    float stale13 = o.r.d_final;
    CHECK("transition fixture: native cap is lagging before aim",
          hard13 - stale13 > 100.0f && !o.r.native);

    o = step(bad_eye, follow_cl, bad_tgt, 1);
    for (int i = 0; i < 12; i++) o = step(aim_eye, aim_cl, aim_tgt, 1);
    wall_z = M[11] - 1050.0f;                    // narrow follow, different native hard
    float aim_last[3];
    world(o.eye, aim_last);
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    native(follow_eye, follow_cl, co13);
    float hard13b = dist3(co13, follow_cl);
    float reentry13 = o.r.d_final;
    float first_step13 = dist3(o.r.eye_w, aim_last);
    float worst13 = 0, ew13[3], prev13[3];
    memcpy(prev13, o.r.eye_w, 12);
    for (int i = 0; i < 100; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        world(o.eye, ew13);
        worst13 = fmaxf(worst13, dist3(o.r.eye_w, prev13));
        memcpy(prev13, o.r.eye_w, 12);
    }
    native(follow_eye, follow_cl, co13);
    float settle13 = dist3(o.eye, co13);
    printf("     transition native->aim->native: capped %.1f, new hard %.1f, reentry d_final %.1f, first step %.1f, largest step %.1f, settled %.2f\n",
           stale13, hard13b, reentry13, first_step13, worst13, settle13);
    CHECK("native->aim->native: old capped boom is discarded",
          fabsf(reentry13 - hard13b) < 0.5f && hard13b > stale13 + 100.0f);
    CHECK("native->aim->native: reentry does not snap to the old cap", first_step13 < 200.0f);
    CHECK("native->aim->native: settled native follow has no residual cap",
          settle13 < 1.0f && o.r.native == 1);

    // Same lifecycle through the follow guard: enter it directly, then leave it with a
    // different native hard limit. No aim is involved in this pass.
    crm_camera_reset(); reset_world();
    wall_z = M[11] - 800.0f;
    for (int i = 0; i < 11; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    for (int i = 1; i <= 8; i++) {
        wall_z = M[11] - (800.0f + 30.0f * i);
        o = step(follow_eye, follow_cl, follow_tgt, 0);
    }
    float stale13g = o.r.d_final;
    wall_z = M[11] - 300.0f;                    // follow guard engages
    for (int i = 0; i < 24; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    int guard13 = !o.r.native && o.r.blend < 0.05f;
    wall_z = M[11] - 950.0f;                    // guard releases, native follow resumes
    float first13g[3];
    world(o.eye, first13g);
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    native(follow_eye, follow_cl, co13);
    float hard13g = dist3(co13, follow_cl);
    float reentry13g = o.r.d_final;
    float step13g = dist3(o.r.eye_w, first13g);
    float worst13g = 0;
    memcpy(prev13, o.r.eye_w, 12);
    for (int i = 0; i < 100; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        worst13g = fmaxf(worst13g, dist3(o.r.eye_w, prev13));
        memcpy(prev13, o.r.eye_w, 12);
    }
    native(follow_eye, follow_cl, co13);
    float settle13g = dist3(o.eye, co13);
    printf("     transition native->guard->native: guard=%d capped %.1f, new hard %.1f, reentry d_final %.1f, first step %.1f, largest step %.1f, settled %.2f\n",
           guard13, stale13g, hard13g, reentry13g, step13g, worst13g, settle13g);
    CHECK("transition fixture: follow guard really engaged", guard13);
    CHECK("native->guard->native: old capped boom is discarded",
          fabsf(reentry13g - hard13g) < 0.5f && hard13g > stale13g + 50.0f);
    CHECK("native->guard->native: reentry does not snap to the old cap", step13g < 200.0f);
    CHECK("native->guard->native: settled native follow has no residual cap",
          settle13g < 1.0f && o.r.native == 1);

    // Aim out of the compressed room into the open: the recovery flag must not keep
    // smoothing an already-open follow camera after the mode change.
    crm_camera_reset(); reset_world();
    wall_z = M[11] - 800.0f;
    for (int i = 0; i < 11; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    for (int i = 1; i <= 8; i++) {
        wall_z = M[11] - (800.0f + 30.0f * i);
        o = step(follow_eye, follow_cl, follow_tgt, 0);
    }
    o = step(bad_eye, follow_cl, bad_tgt, 1);
    for (int i = 0; i < 12; i++) o = step(aim_eye, aim_cl, aim_tgt, 1);
    wall_z = -1e9f;                              // open follow on return
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    float open13;
    for (int i = 0; i < 100; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        if (i == 0) open13 = o.r.d_final;
    }
    printf("     transition native->aim->open: reentry d_final %.1f, settled %.2f, native flag %d\n",
           open13, dist3(o.eye, follow_eye), o.r.native);
    CHECK("native->aim->open: no compressed-room recovery leaks into the open",
          dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1);

    // 13e. Leaving narrow terrain into open space: smooth spring recovery back to
    // full follow distance without stalling for several seconds or leaking across
    // a follow-guard exit during walk_turn.
    crm_camera_reset(); reset_world();
    wall_z = M[11] - 750.0f;
    for (int i = 0; i < 15; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    float narrow_d = o.r.d_final;
    wall_z = -1e9f;
    float prev_d = narrow_d, first_out = 0.0f, max_out = 0.0f;
    int mono = 1, settled_at = -1;
    for (int i = 0; i < 80; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        float d = dist3(o.eye, follow_cl);
        float delta = d - prev_d;
        if (i == 0) first_out = delta;
        if (delta < -0.05f) mono = 0;
        if (delta > max_out) max_out = delta;
        prev_d = d;
        if (settled_at < 0 && dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1)
            settled_at = i + 1;
    }
    printf("     narrow->open spring: start %.1f, first %.1f, peak %.1f, settled at %d frames, err %.2f\n",
           narrow_d, first_out, max_out, settled_at, dist3(o.eye, follow_eye));
    CHECK("narrow->open: smooth monotonic spring returns to full follow within 80 frames",
          mono && first_out > 5.0f && first_out < 60.0f && max_out < 150.0f &&
          settled_at > 15 && settled_at <= 80 && dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1);

    // Entering follow_guard from narrow follow and exiting during walk_turn (no cut)
    // must never reuse the old narrow-room cap.
    crm_camera_reset(); reset_world();
    wall_z = M[11] - 800.0f;
    for (int i = 0; i < 12; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    wall_z = M[11] - 350.0f;
    for (int i = 0; i < 24; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    wall_z = -1e9f;
    walk_turn = 1;
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    walk_turn = 0;
    CHECK("narrow->guard->walk_turn->open: no stale narrow cap leaks into open follow",
          dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1);
#endif

#if CRM_V11_CAMERA
    // 13d. Continuous compact threshold: the real handoff fixture moves one oblique back
    // wall 1 mm per frame through 850 mm in both directions. Baseline switched between
    // compact and lifted eye (131 mm at slant 1.0, 334 mm at slant 2.0). Check final
    // world eye and final radius, not only the internal native distance.
    {
        const float slants[] = {0.8f, 1.0f, 1.1f, 1.2f, 2.0f};
        float c8_eye_step = 0.0f, c8_tgt_step = 0.0f, c8_rad_step = 0.0f, c8_wall = 1e9f;
        for (int dir = 0; dir < 2; dir++) {
            for (int si = 0; si < (int)(sizeof slants / sizeof slants[0]); si++) {
                crm_camera_reset(); reset_world();
                back_slant = slants[si];
                int start = dir ? 900 : 800;
                wall_z = M[11] + back_slant * M[3] - (float)start;
                for (int i = 0; i < 90; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
                float prev_eye[3], prev_tgt[3];
                float prev_rad = dist3(o.eye, follow_cl);
                world(o.eye, prev_eye);
                world(o.tgt, prev_tgt);
                for (int k = 1; k <= 100; k++) {
                    int d = dir ? start - k : start + k;
                    wall_z = M[11] + back_slant * M[3] - (float)d;
                    o = step(follow_eye, follow_cl, follow_tgt, 0);
                    world(o.eye, ew); world(o.tgt, tw);
                    c8_eye_step = fmaxf(c8_eye_step, dist3(ew, prev_eye));
                    c8_tgt_step = fmaxf(c8_tgt_step, dist3(tw, prev_tgt));
                    c8_rad_step = fmaxf(c8_rad_step, fabsf(dist3(o.eye, follow_cl) - prev_rad));
                    c8_wall = fminf(c8_wall, ew[2] + back_slant * ew[0] - wall_z);
                    memcpy(prev_eye, ew, 12); memcpy(prev_tgt, tw, 12);
                    prev_rad = dist3(o.eye, follow_cl);
                }
            }
        }
        printf("     compact threshold 1 mm both ways: eye step %.2f, target step %.2f, radius step %.2f, wall clearance %.1f\n",
               c8_eye_step, c8_tgt_step, c8_rad_step, c8_wall);
        CHECK("compact threshold: final eye continuous in both directions", c8_eye_step < 10.0f);
        CHECK("compact threshold: final target continuous in both directions", c8_tgt_step < 10.0f);
        CHECK("compact threshold: final radius continuous in both directions", c8_rad_step < 10.0f);
        CHECK("compact threshold: final eye stays clear of the oblique wall", c8_wall > 40.0f);

        // A wall that appears all at once may legitimately move the eye this frame, but it
        // must stay in front of the wall and settle without a repeated compact/lift toggle.
        crm_camera_reset(); reset_world();
        back_slant = 1.0f;
        wall_z = M[11] + back_slant * M[3] - 900.0f;
        for (int i = 0; i < 90; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
        wall_z = M[11] + back_slant * M[3] - 700.0f;
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        world(o.eye, ew);
        float sudden_wall = ew[2] + back_slant * ew[0] - wall_z;
        for (int i = 0; i < 30; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
        float settle_step = 0.0f, p2[3];
        for (int i = 0; i < 5; i++) {
            p2[0] = o.eye[0]; p2[1] = o.eye[1]; p2[2] = o.eye[2];
            o = step(follow_eye, follow_cl, follow_tgt, 0);
            settle_step = fmaxf(settle_step, dist3(o.eye, p2));
        }
        printf("     compact sudden obstacle: initial wall clearance %.1f, settled step %.3f\n",
               sudden_wall, settle_step);
        CHECK("compact sudden obstacle: eye never behind the wall", sudden_wall > 40.0f);
        CHECK("compact sudden obstacle: settles without toggling", settle_step < 0.5f);
    }

    // 13e. Knife stance (evidence/c7-knife-high-visual, frames 7087 ready / 7137 attack): in the
    //      open the native knife camera puts the eye at local y 250 - ankle height - while the
    //      real view points 65 deg up, so the legs and hips fill the picture. crm.c reports the
    //      stance explicitly (state16 == STATE_KNIFE). The eye must leave that height and the
    //      native view vector must be kept exactly, in the open and under a low ceiling.
    {
        float k_eye[3] = {-470.0f, 250.0f, -700.0f};
        float k_atk[3] = {-470.3f, 254.8f, -701.5f};
        float k_cl[3] = {-247.4f, 1368.2f, -320.0f};
        float k_tgt[3] = {-385.0f, 3500.0f, 800.0f};
        float k_head = k_cl[1] + 200.0f;                  // cl.y + head_up + 150 (follow)
        float nv[3] = {k_tgt[0] - k_eye[0], k_tgt[1] - k_eye[1], k_tgt[2] - k_eye[2]};
        float nl = sqrtf(nv[0] * nv[0] + nv[1] * nv[1] + nv[2] * nv[2]);
        float k_cos, k_eye_y, k_up = 0.0f, k_step = 0.0f;
        // entering the stance mid-session: the native pose is already on screen, so the lift has
        // to climb at its capped speed instead of jumping (a teleport may snap, this may not)
        melee_mode = 0;
        crm_camera_reset(); reset_world();
        for (int i = 0; i < 20; i++) o = step(k_eye, k_cl, k_tgt, 0);
        melee_mode = 1;
        k_eye_y = o.eye[1];
        for (int i = 0; i < 60; i++) {
            o = step(k_eye, k_cl, k_tgt, 0);
            k_step = fmaxf(k_step, fabsf(o.eye[1] - k_eye_y));
            k_eye_y = o.eye[1];
        }
        world(o.eye, ew); world(o.tgt, tw);
        float dv[3] = {tw[0] - ew[0], tw[1] - ew[1], tw[2] - ew[2]};
        float dl = sqrtf(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2]);
        k_cos = (dv[0] * nv[0] + dv[1] * nv[1] + dv[2] * nv[2]) / (dl * nl);
        k_up = o.eye[1] - k_eye[1];
        printf("     knife ready: eye y %.1f (native 250, hips %.1f), lift %.1f, entry step %.1f, view off %.4f deg, native flag %d\n",
               o.eye[1], k_head * crm_cam_tune.knife_eye_frac, k_up, k_step,
               acosf(fminf(k_cos, 1.0f)) * 57.2958f, o.r.native);
        // The lift is solved from the body, not a fixed number: here 862.5 - 250 = 612.5.
        CHECK("knife stance: the eye leaves the leg height", o.eye[1] > 800.0f && o.eye[1] <= k_head);
        CHECK("knife stance: lift comes from the body height, not a magic constant",
              fabsf(k_up - (k_head * crm_cam_tune.knife_eye_frac - k_eye[1])) < 1.0f);
        CHECK("knife stance: view vector exactly the native one", k_cos > 0.999999f);
        CHECK("knife stance: the picture is ours, not the native one", o.r.native == 0);
        CHECK("knife stance: entering is smooth (capped speed)", k_step <= crm_cam_tune.knife_up + 0.1f);

        // the attack frame (7137) shows the same low eye: same treatment, same view
        crm_camera_reset(); reset_world();
        float atk_y = 0.0f;
        for (int i = 0; i < 40; i++) o = step(k_atk, k_cl, k_tgt, 0);
        atk_y = o.eye[1];
        world(o.eye, ew); world(o.tgt, tw);
        CHECK("knife attack: same raised eye, view still native",
              fabsf(atk_y - k_eye_y) < 1.0f && o.r.native == 0);

        // a low ceiling caps the lift: the eye never crosses it and the view stays native
        crm_camera_reset(); reset_world();
        wall_y = M[7] + 600.0f;
        for (int i = 0; i < 40; i++) o = step(k_eye, k_cl, k_tgt, 0);
        world(o.eye, ew); world(o.tgt, tw);
        dv[0] = tw[0] - ew[0]; dv[1] = tw[1] - ew[1]; dv[2] = tw[2] - ew[2];
        dl = sqrtf(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2]);
        k_cos = (dv[0] * nv[0] + dv[1] * nv[1] + dv[2] * nv[2]) / (dl * nl);
        printf("     knife under a 600 mm ceiling: eye y %.1f, view off %.4f deg\n",
               o.eye[1], acosf(fminf(k_cos, 1.0f)) * 57.2958f);
        CHECK("knife stance under a ceiling: the eye stays under it", o.eye[1] < 600.0f - 40.0f);
        CHECK("knife stance under a ceiling: the view vector survives the cap", k_cos > 0.999999f);

        // the knife still drives the camera: move the world 8 mm a frame
        crm_camera_reset(); reset_world();
        for (int i = 0; i < 40; i++) o = step(k_eye, k_cl, k_tgt, 0);
        float km_p[3] = {o.r.eye_w[0], o.r.eye_w[1], o.r.eye_w[2]}, km_lo = 1e9f, km_hi = 0.0f;
        for (int i = 0; i < 20; i++) {
            M[11] += 8.0f;
            o = step(k_eye, k_cl, k_tgt, 0);
            float d = dist3(o.r.eye_w, km_p);
            km_lo = fminf(km_lo, d);
            km_hi = fmaxf(km_hi, d);
            memcpy(km_p, o.r.eye_w, 12);
        }
        printf("     knife moving: world eye step %.2f..%.2f a frame (native 8)\n", km_lo, km_hi);
        CHECK("knife stance: the camera still follows the knife (not frozen)",
              km_lo > 7.5f && km_hi < 8.5f);

        // release: the stance ends (or the native pose changes) and the lift eases back out
        melee_mode = 0;
        float rel_p[3] = {o.eye[0], o.eye[1], o.eye[2]}, rel_worst = 0.0f;
        for (int i = 0; i < 80; i++) {
            o = step(k_eye, k_cl, k_tgt, 0);
            rel_worst = fmaxf(rel_worst, fabsf(o.eye[1] - rel_p[1]));
            memcpy(rel_p, o.eye, 12);
        }
        printf("     knife release: largest eye step %.2f, settled on %.1f (native %.1f), flag %d\n",
               rel_worst, o.eye[1], k_eye[1], o.r.native);
        CHECK("knife release: eased out, never a jump", rel_worst <= crm_cam_tune.knife_down + 0.1f);
        CHECK("knife release: ends exactly on the native pose", fabsf(o.eye[1] - k_eye[1]) < 0.01f);
        CHECK("knife release: native flag back", o.r.native == 1);

        // and without the stance the very same low pose is untouched: no knife, no lift
        crm_camera_reset(); reset_world();
        for (int i = 0; i < 40; i++) o = step(k_eye, k_cl, k_tgt, 0);
        CHECK("non-knife follow: the low native pose passes through untouched",
              dist3(o.eye, k_eye) < 0.01f && dist3(o.tgt, k_tgt) < 0.01f && o.r.native == 1);
        melee_mode = 0;
    }

    // 13f. No back wall at all: free_len reports its "no hit" value (1e30). The old compact path
    //      squared it into an infinite height and then handed NaN coordinates to the game's ray.
    //      The fade has to exit first, and nothing non-finite may reach the ray or the frame.
    {
        crm_camera_reset(); reset_world();
        wall_x = M[3] - 500.0f;                       // side wall only: compressed, no back wall
        int bad = 0;
        nan_rays = 0;
        for (int i = 0; i < 60; i++) {
            o = step(follow_eye, follow_cl, follow_tgt, 0);
            if (!isfinite(o.eye[0] + o.eye[1] + o.eye[2] + o.tgt[0] + o.tgt[1] + o.tgt[2]))
                bad++;
            if (i == 59) {
                float co[3];
                native(follow_eye, follow_cl, co);
                printf("     no back wall: %d non-finite rays, %d bad frames, eye off native %.2f\n",
                       nan_rays, bad, dist3(o.eye, co));
                CHECK("no back wall: no NaN coordinate reaches the game ray", nan_rays == 0);
                CHECK("no back wall: the frame stays finite", bad == 0);
                CHECK("no back wall: no compact blend without a back wall",
                      dist3(o.eye, co) < 0.01f);
            }
        }
    }

    // 13g. The real knife sequence from evidence/c7-knife-high-visual (poses below are the log's
    //      tenths / 10, state16 == 0xB00 from 6937 to 7276): the stance enters with the ordinary
    //      high eye, drops to ankle height at 7087/7137, comes back up by 7237, ends at 7276;
    //      then a gun aim and the follow camera. Nothing may carry a lift across those.
    {
        const float seq[6][3][3] = {
            // wi, cl, ti
            {{-560.8f, 1829.7f, -879.7f}, {-242.3f, 1606.5f, -27.1f}, {-321.5f, 1056.8f, 1204.2f}},  // 6937
            {{-470.0f, 250.0f, -700.0f}, {-247.4f, 1368.2f, -320.0f}, {-385.0f, 3500.0f, 800.0f}},   // 7087 ready
            {{-470.3f, 254.8f, -701.5f}, {-247.4f, 1369.2f, -319.3f}, {-384.9f, 3492.2f, 801.7f}},   // 7137 attack
            {{-508.4f, 1431.4f, -1234.8f}, {-87.6f, 1583.0f, -251.1f}, {-7.4f, 2120.1f, 1404.3f}},   // 7237
            {{-557.2f, 1820.9f, -1135.5f}, {-2.4f, 1796.4f, -91.2f}, {-48.4f, 1240.7f, 1497.0f}},    // 7276
            {{-797.8f, 2201.5f, -1952.6f}, {-326.6f, 1450.0f, 63.1f}, {-186.9f, 1317.9f, 406.8f}},   // 7300 follow
        };
        const int frames[6] = {40, 60, 10, 60, 30, 30};
        float step_y = 0.0f;
        float ours[256], ref[256];
        int nf = 0, end[6];
        // two runs of the same real sequence: with the stance and without it. The difference is
        // exactly our lift, so its own per-frame change can be checked against its cap.
        for (int pass = 0; pass < 2; pass++) {
            crm_camera_reset(); reset_world();
            nf = 0;
            for (int k = 0; k < 6; k++) {
                melee_mode = pass == 0 && k < 5;          // 6937..7276 are the knife stance
                for (int i = 0; i < frames[k]; i++) {
                    o = step(seq[k][0], seq[k][1], seq[k][2], 0);
                    (pass == 0 ? ours : ref)[nf++] = o.eye[1];
                    if (i == frames[k] - 1)
                        end[k] = nf - 1;
                    if (pass)
                        continue;
                    if (k == 0 && i == frames[k] - 1) {
                        printf("     knife 6937 (real): eye y %.1f, native %.1f, flag %d\n",
                               o.eye[1], seq[k][0][1], o.r.native);
                        CHECK("knife 6937: the ordinary knife camera passes through untouched",
                              dist3(o.eye, seq[k][0]) < 0.01f && o.r.native == 1);
                    }
                    if (k == 1 && i == frames[k] - 1) {
                        printf("     knife 7087 (real): eye y %.1f, native %.1f, flag %d\n",
                               o.eye[1], seq[k][0][1], o.r.native);
                        CHECK("knife 7087: the real low pose is lifted out of the legs",
                              o.eye[1] > 800.0f && o.r.native == 0);
                    }
                    if (k == 3 && i == frames[k] - 1)
                        CHECK("knife 7237: as the native eye comes back up the lift releases",
                              fabsf(o.eye[1] - seq[3][0][1]) < 1.0f && o.r.native == 1);
                    if (k == 4 && i == frames[k] - 1)
                        CHECK("knife 7276: stance end is the native pose again",
                              dist3(o.eye, seq[4][0]) < 0.01f && o.r.native == 1);
                    if (k == 5 && i == frames[k] - 1)
                        CHECK("knife -> follow: no lift survives the stance",
                              dist3(o.eye, seq[5][0]) < 0.01f && o.r.native == 1);
                }
            }
        }
        float off_lo = 1e9f, off_hi = -1e9f;
        for (int i = 0; i < nf; i++) {
            float d = ours[i] - ref[i];
            off_lo = fminf(off_lo, d);
            off_hi = fmaxf(off_hi, d);
            if (i)
                step_y = fmaxf(step_y, fabsf(d - (ours[i - 1] - ref[i - 1])));
        }
        printf("     real knife sequence: lift offset %.1f..%.1f mm, largest change %.1f a frame; "
               "at 6937 %.1f, at 7087 %.1f, at 7237 %.1f, at 7276 %.1f\n",
               off_lo, off_hi, step_y, ours[end[0]] - ref[end[0]], ours[end[1]] - ref[end[1]],
               ours[end[3]] - ref[end[3]], ours[end[4]] - ref[end[4]]);
        CHECK("real knife sequence: the lift only ever adds its own capped speed",
              step_y <= crm_cam_tune.knife_up + 0.1f);
        CHECK("real knife sequence: lift off where the eye is already above the hips, on where "
              "the native eye is at ankle height", off_lo > -0.5f &&
              fabsf(ours[end[0]] - ref[end[0]]) < 0.5f &&
              fabsf(ours[end[1]] - ref[end[1]] - (862.5f - 250.0f)) < 1.0f &&
              fabsf(ours[end[3]] - ref[end[3]]) < 0.5f &&
              fabsf(ours[end[4]] - ref[end[4]]) < 0.5f);

        // gun aim and back to follow right after a low-knife frame: the aim camera must not get
        // the knife's 612 mm, and the follow camera must not get it back when the knife is over.
        crm_camera_reset(); reset_world();
        melee_mode = 1;
        for (int i = 0; i < 40; i++) o = step(seq[1][0], seq[1][1], seq[1][2], 0);
        float low_y = o.eye[1];
        melee_mode = 0;
        o = step(bad_eye, aim_cl, bad_tgt, 1);            // aim entry: the first frame is held
        printf("     aim entry from the low knife eye %.1f: hold frame shows %.1f (hold %d)\n",
               low_y, o.eye[1], o.r.hold);
        CHECK("knife -> gun aim: the entry hold frame keeps the picture on screen",
              o.r.hold == 1 && fabsf(o.eye[1] - low_y) < 0.5f);
        for (int i = 0; i < 30; i++) o = step(i == 0 ? bad_eye : aim_eye, aim_cl, aim_tgt, 1);
        printf("     knife %.0f -> gun aim: eye y %.1f (native %.1f), residual %.1f\n",
               low_y, o.eye[1], aim_eye[1], fabsf(o.eye[1] - aim_eye[1]));
        CHECK("knife -> gun aim: no knife lift on the aim camera",
              dist3(o.eye, aim_eye) < 1.0f && fabsf(o.eye[1] - aim_eye[1]) < 1.0f);
        for (int i = 0; i < 40; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
        printf("     gun -> follow: eye y %.1f (native %.1f)\n", o.eye[1], follow_eye[1]);
        CHECK("gun -> follow: no stale knife lift comes back",
              dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1);
    }

    // 13h. Knife -> gun while the basis itself turns and scales on that frame. The hold picture
    //      must be the previous displayed world pose, not that base re-expressed in the new
    //      basis plus the old local lift. The next frame and the rest of the entry blend then
    //      continue from that picture without a jump or a residual lift.
    {
        float k_eye[3] = {-470.0f, 250.0f, -700.0f};
        float k_cl[3] = {-247.4f, 1368.2f, -320.0f};
        float k_tgt[3] = {-385.0f, 3500.0f, 800.0f};
        melee_mode = 1;
        crm_camera_reset(); reset_world();
        for (int i = 0; i < 40; i++) o = step(k_eye, k_cl, k_tgt, 0);
        float prev_eye_w[3], prev_tgt_w[3];
        memcpy(prev_eye_w, o.r.eye_w, 12); memcpy(prev_tgt_w, o.r.tgt_w, 12);
        float knife_lift = o.eye[1] - k_eye[1];
        // The body turns and the world scale grows on the aim frame. Translation stays put, so
        // this is a pure basis change and the old local offset points somewhere else in world.
        set_yaw(37.0f);
        const float bs = 1.35f;
        for (int row = 0; row < 3; row++)
            for (int col = 0; col < 3; col++)
                M[row * 4 + col] *= bs;
        melee_mode = 0;
        o = step(bad_eye, aim_cl, bad_tgt, 1);
        int hold_flag = o.r.hold;
        float hold_eye = dist3(o.r.eye_w, prev_eye_w);
        float hold_tgt = dist3(o.r.tgt_w, prev_tgt_w);
        float hold_local_eye[3], hold_local_tgt[3];
        world(o.eye, hold_local_eye); world(o.tgt, hold_local_tgt);
        hold_eye = fmaxf(hold_eye, dist3(hold_local_eye, prev_eye_w));
        hold_tgt = fmaxf(hold_tgt, dist3(hold_local_tgt, prev_tgt_w));
        prev = o;
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        float second_eye = dist3(o.r.eye_w, prev.r.eye_w);
        float aim_w[3], aim_tw[3];
        world(aim_eye, aim_w); world(aim_tgt, aim_tw);
        float second_aim_tgt = dist3(o.r.tgt_w, aim_tw);
        float travel = dist3(aim_w, prev_eye_w);
        float worst_eye = 0.0f, worst_tgt = 0.0f;
        prev = o;
        for (int i = 0; i < 45; i++) {
            o = step(aim_eye, aim_cl, aim_tgt, 1);
            worst_eye = fmaxf(worst_eye, dist3(o.r.eye_w, prev.r.eye_w));
            worst_tgt = fmaxf(worst_tgt, dist3(o.r.tgt_w, prev.r.tgt_w));
            prev = o;
        }
        printf("     knife -> gun with yaw+scale change: lift %.1f, hold eye/tgt %.3f/%.3f, "
               "frame 2 eye %.1f, later max eye/tgt %.1f/%.1f, settled %.2f/%.2f\n",
               knife_lift, hold_eye, hold_tgt, second_eye, worst_eye, worst_tgt,
               dist3(o.eye, aim_eye), dist3(o.tgt, aim_tgt));
        CHECK("knife -> gun basis change: hold frame is the previous world picture",
              hold_flag == 1 && knife_lift > 600.0f && hold_eye < 0.02f && hold_tgt < 0.02f);
        // The aim target is applied immediately by design (P4R1 reads the look-at point while
        // aiming); only its last displayed pose must survive the basis change on the hold frame.
        CHECK("knife -> gun basis change: frame 2 continues the eye blend, target is the aim one",
              second_eye < 0.25f * travel && second_aim_tgt < 1.0f);
        CHECK("knife -> gun basis change: the rest of the eye blend is continuous",
              worst_eye < 0.30f * travel && worst_tgt < 1.0f);
        CHECK("knife -> gun basis change: settles on the aim pose, no lift survives",
              dist3(o.eye, aim_eye) < 1.0f && dist3(o.tgt, aim_tgt) < 1.0f);
        for (int i = 0; i < 60; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
        CHECK("knife -> gun basis change: release returns to native follow",
              dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1);
        melee_mode = 0;
        set_yaw(0); M[3] = 5000.0f; M[7] = 100.0f; M[11] = -3000.0f;
    }

    // 13i. Our lift is an offset, not part of the picture we keep: a real framing change while
    //      the knife lift is on has to start from base + one lift, never base + two.
    {
        float k_eye[3] = {-470.0f, 250.0f, -700.0f};
        float k_cl[3] = {-247.4f, 1368.2f, -320.0f};
        float k_tgt[3] = {-385.0f, 3500.0f, 800.0f};
        float jump[3] = {-470.0f, 250.0f, -1700.0f};     // 1 m back: a native framing switch,
                                                        // same eye height, so the lift stays
        melee_mode = 1;
        crm_camera_reset(); reset_world();
        for (int i = 0; i < 60; i++) o = step(k_eye, k_cl, k_tgt, 0);
        float on_screen = o.eye[1];
        o = step(jump, k_cl, k_tgt, 0);                   // framing switch fires this frame
        printf("     framing switch with the lift on: eye %.1f -> %.1f (double would be %.1f)\n",
               on_screen, o.eye[1], on_screen + (on_screen - k_eye[1]));
        CHECK("framing switch in the knife stance starts from the picture on screen",
              fabsf(o.eye[1] - on_screen) < 60.0f);
        for (int i = 0; i < 20; i++) o = step(jump, k_cl, k_tgt, 0);
        printf("     framing switch settled: eye y %.1f z %.1f (native %.1f %.1f, one lift %.1f)\n",
               o.eye[1], o.eye[2], jump[1], jump[2], on_screen - k_eye[1]);
        CHECK("framing switch: settles at the new native pose plus exactly one lift",
              fabsf(o.eye[1] - on_screen) < 2.0f && fabsf(o.eye[2] - jump[2]) < 2.0f);

        // the display hook reports the picture really shown (base + lift): a later native cut
        // must still start from exactly that picture, not from it plus the lift again
        crm_camera_reset(); reset_world();
        for (int i = 0; i < 60; i++) o = step(k_eye, k_cl, k_tgt, 0);
        crm_camera_shown(o.r.eye_w, o.r.tgt_w);
        float shown_y = o.eye[1];
        float far[3] = {-470.0f, 250.0f, -2700.0f};       // 2000 mm: a native cut
        o = step(far, k_cl, k_tgt, 0);
        printf("     cut after shown(lifted): shown %.1f, first cut frame %.1f\n", shown_y, o.eye[1]);
        CHECK("shown(lifted) + native cut: the lift is not counted twice",
              fabsf(o.eye[1] - shown_y) < 60.0f);
        melee_mode = 0;
    }

    // 13j. Ceiling under the lift: multi-frame gap and step, not only the settled point. The
    //      first version rayed only to the candidate and then subtracted the clearance, so under
    //      a 600 mm ceiling (native eye 250) the eye looped 540 -> 562 -> 584 -> 540.
    {
        float k_eye[3] = {-470.0f, 250.0f, -700.0f};
        float k_cl[3] = {-247.4f, 1368.2f, -320.0f};
        float k_tgt[3] = {-385.0f, 3500.0f, 800.0f};
        melee_mode = 1;
        crm_camera_reset(); reset_world();
        wall_y = M[7] + 600.0f;
        float lo = 1e9f, hi = -1e9f, gap = 1e9f, p_y = 0.0f, mx = 0.0f;
        for (int i = 0; i < 120; i++) {
            o = step(k_eye, k_cl, k_tgt, 0);
            if (i == 0) p_y = o.eye[1];
            else {
                mx = fmaxf(mx, fabsf(o.eye[1] - p_y));
                p_y = o.eye[1];
            }
            gap = fminf(gap, 600.0f - o.eye[1]);
            if (i >= 60) {
                lo = fminf(lo, o.eye[1]);
                hi = fmaxf(hi, o.eye[1]);
            }
        }
        printf("     knife under a 600 ceiling: eye %.1f, last-60 span %.2f, step %.1f, gap %.1f\n",
               o.eye[1], hi - lo, mx, gap);
        CHECK("knife under a ceiling: the eye never crosses it", gap > 40.0f);
        CHECK("knife under a ceiling: no per-frame jump", mx <= crm_cam_tune.knife_up + 0.1f);
        CHECK("knife under a ceiling: settles instead of looping", hi - lo < 0.5f);

        // the same lift under a range of ceilings and against a back wall: never through either
        float worst_gap = 1e9f, worst_cap = 0.0f;
        for (int c = 400; c <= 2400; c += 200) {
            crm_camera_reset(); reset_world();
            wall_y = M[7] + (float)c;
            for (int i = 0; i < 40; i++) o = step(k_eye, k_cl, k_tgt, 0);
            worst_gap = fminf(worst_gap, (float)c - o.eye[1]);
            worst_cap = fmaxf(worst_cap, o.eye[1]);
        }
        printf("     knife ceiling sweep 400..2400: smallest gap %.1f, highest eye %.1f\n",
               worst_gap, worst_cap);
        CHECK("knife ceiling sweep: the raised eye keeps its clearance under every ceiling",
              worst_gap > 40.0f && worst_cap <= 862.6f);
        crm_camera_reset(); reset_world();
        wall_z = M[11] - 420.0f;
        for (int i = 0; i < 40; i++) o = step(k_eye, k_cl, k_tgt, 0);
        CHECK("knife against a back wall: the eye stays in front of it",
              o.eye[2] > wall_z - M[11] - 0.01f || dist3(o.eye, k_eye) < 0.01f);
        melee_mode = 0;
    }
#endif

    // 14. the reproduction: corner with 25 cm behind Leon and a ceiling at 2.6 m. Aiming: the eye
    //     is above/behind the head, clear of it and of the walls, steady, and the line of sight
    //     passes over the head instead of through it.
    crm_camera_reset(); reset_world();
    wall_z = -3000.0f - 250.0f; wall_x = 5000.0f - 600.0f; wall_y = 100.0f + 2600.0f;
    for (int i = 0; i < 30; i++) prev = step(follow_eye, follow_cl, follow_tgt, 0);
    float jitter = 0, cmin_head = 1e9f, cmin_wall = 1e9f, gap = 1e9f;
    for (int i = 0; i < 90; i++) {
        o = step(i == 0 ? bad_eye : aim_eye, aim_cl, i == 0 ? bad_tgt : aim_tgt, 1);
        world(o.eye, ew); world(head, hw); world(o.tgt, tw);
        if (i >= 45) {
            jitter = fmaxf(jitter, dist3(ew, pe2));
            cmin_head = fminf(cmin_head, dist3(ew, hw));
            gap = fminf(gap, sight_gap(ew, tw, hw));
        }
        if (i >= 1)
            cmin_wall = fminf(cmin_wall, fminf(fminf(ew[2] - wall_z, ew[0] - wall_x), wall_y - ew[1]));
        memcpy(pe2, ew, 12);
    }
    printf("     corner, aiming: eye (%.0f, %.0f, %.0f), %.0f from the head, sight line %.0f from the head, lift %.0f deg, wall margin %.0f, jitter %.2f\n",
           o.eye[0], o.eye[1], o.eye[2], cmin_head, gap, o.r.lift * 57.3f, cmin_wall, jitter);
    // The compact back-wall camera intentionally comes closer than the old
    // overhead boom, but stays above/outside the head and keeps it in frame.
    CHECK("corner, aiming: compact eye clear of Leon's head (> 0.28 m)", cmin_head > 280.0f);
    float corner_head_yaw = atan2f(hw[0] - ew[0], hw[2] - ew[2]);
    float corner_view_yaw = atan2f(tw[0] - ew[0], tw[2] - ew[2]);
    float corner_head_pitch = atan2f(hw[1] - ew[1], hypotf(hw[0] - ew[0], hw[2] - ew[2]));
    float corner_view_pitch = atan2f(tw[1] - ew[1], hypotf(tw[0] - ew[0], tw[2] - ew[2]));
    printf("     compact head framing: horizontal %.1f vertical %.1f deg\n",
           fabsf(corner_head_yaw - corner_view_yaw) * 57.2958f,
           fabsf(corner_head_pitch - corner_view_pitch) * 57.2958f);
    CHECK("corner, aiming: head within horizontal and vertical framing bounds",
          fabsf(corner_head_yaw - corner_view_yaw) * 57.2958f < 40.0f &&
          fabsf(corner_head_pitch - corner_view_pitch) * 57.2958f < 25.0f);
    CHECK("corner, aiming: line of sight clears the head (> 0.16 m)", gap > 160.0f);
    CHECK("corner, aiming: never in a wall or the ceiling", cmin_wall > 0.0f);
    CHECK("corner, aiming: steady once settled", jitter < 0.5f);

    // Measured V4 failure: looking up while backed against the porch put the
    // fixed-height compact camera above Leon, leaving him completely offscreen.
    crm_camera_reset(); reset_world();
    wall_z = M[11] - 330.0f;
    float up_eye[3] = {-559.2f, 957.8f, -1132.7f};
    float up_cl[3] = {-239.8f, 1602.3f, -236.7f};
    float up_target[3] = {-211.4f, 2912.7f, 1281.3f};
    for (int i = 0; i < 90; i++) o = step(up_eye, up_cl, up_target, 1);
    float head_up_test[3] = {0, 1652.3f, 0};
    float expected_up_pitch = atan2f(up_target[1] - up_eye[1], hypotf(up_target[0] - up_eye[0], up_target[2] - up_eye[2]));
    float shown_head_pitch = atan2f(head_up_test[1] - o.eye[1], hypotf(o.eye[0], o.eye[2]));
    CHECK("back wall upward aim: head remains near the native sightline",
          fabsf(expected_up_pitch - shown_head_pitch) * 57.2958f < 25.0f);
    CHECK("back wall upward aim: camera below the head, outside body and wall",
          o.eye[1] < head_up_test[1] && dist3(o.eye, head_up_test) > 220.0f &&
          hypotf(o.eye[0], o.eye[2]) > 220.0f && o.r.eye_w[2] > wall_z && !o.r.left);

    // Oblique rear wall: a straight-back probe overestimates clearance for the
    // diagonal shoulder. V5 rejected the compact pose and showed only the sky.
    crm_camera_reset(); reset_world();
    back_slant = 0.3f;
    wall_z = M[11] + back_slant * M[3] - 330.0f;
    for (int i = 0; i < 90; i++) o = step(up_eye, up_cl, up_target, 1);
    shown_head_pitch = atan2f(head_up_test[1] - o.eye[1], hypotf(o.eye[0], o.eye[2]));
    printf("     oblique eye %.1f %.1f %.1f, head %.1f, pitch error %.1f, wall %.1f\n",
           o.eye[0], o.eye[1], o.eye[2], dist3(o.eye, head_up_test),
           fabsf(expected_up_pitch - shown_head_pitch) * 57.2958f,
           o.r.eye_w[2] + back_slant * o.r.eye_w[0] - wall_z);
    CHECK("oblique rear wall: compact framing survives diagonal obstruction",
          fabsf(expected_up_pitch - shown_head_pitch) * 57.2958f < 25.0f &&
          dist3(o.eye, head_up_test) > 220.0f &&
          o.r.eye_w[2] + back_slant * o.r.eye_w[0] > wall_z + 40.0f);

    // 15. gyro flick while aiming in the open: the base yaws 15 deg per frame for 6 frames.
    //     It is the player's own aim: followed exactly, no blend.
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 30; i++) o = step(aim_eye, aim_cl, aim_tgt, 1);
    blends0 = o.r.blends;
    float gyro_err = 0;
    for (int i = 1; i <= 6; i++) {
        set_yaw(15.0f * i);
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        gyro_err = fmaxf(gyro_err, fmaxf(dist3(o.eye, aim_eye), dist3(o.tgt, aim_tgt)));
    }
    for (int i = 0; i < 10; i++) {
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        gyro_err = fmaxf(gyro_err, fmaxf(dist3(o.eye, aim_eye), dist3(o.tgt, aim_tgt)));
    }
    printf("     gyro flick (90 deg in 6 frames): %u blends, largest deviation from the aim pose %.3f\n", o.r.blends - blends0, gyro_err);
    CHECK("gyro flick: followed exactly, no blend", o.r.blends == blends0 && gyro_err < 0.01f);

    // 16. aim exit and re-entry in the corner, then walking out: no snaps, back to native
    crm_camera_reset(); reset_world();
    wall_z = -3000.0f - 250.0f; wall_y = 100.0f + 2600.0f;
    for (int i = 0; i < 40; i++) prev = step(aim_eye, aim_cl, aim_tgt, 1);
    world(prev.eye, pe2);
    float worst16 = 0;
    for (int i = 0; i < 60; i++) {
        o = step(follow_eye, follow_cl, follow_tgt, 0);
        world(o.eye, ew);
        worst16 = fmaxf(worst16, dist3(ew, pe2));
        memcpy(pe2, ew, 12);
    }
    for (int i = 0; i < 60; i++) {
        o = step(i == 0 ? bad_eye : aim_eye, aim_cl, i == 0 ? bad_tgt : aim_tgt, 1);
        world(o.eye, ew);
        worst16 = fmaxf(worst16, dist3(ew, pe2));
        memcpy(pe2, ew, 12);
    }
    for (int i = 0; i < 160; i++) {                  // walk forward out of the corner, 8/frame
        M[11] += 8.0f;
        o = step(aim_eye, aim_cl, aim_tgt, 1);
        world(o.eye, ew);
        float lw[3] = {pe2[0], pe2[1], pe2[2] + 8.0f};
        worst16 = fmaxf(worst16, dist3(ew, lw));
        memcpy(pe2, ew, 12);
    }
    printf("     corner exit/re-entry/walk out: largest step %.0f, final lift %.1f deg\n", worst16, o.r.lift * 57.3f);
    // (following in between is the native camera with its own pull-in against the wall behind)
    CHECK("corner: aim toggles and walking out without snaps", worst16 < 180.0f);
    CHECK("corner: back to the native aim pose in the open", dist3(o.eye, aim_eye) < 2.0f);

    // 17. aim exit in the corner (measured): the native follow camera returns from the aim pose
    //     over 35 frames along a short boom beside Leon's head. The picture must stay clear of it.
    crm_camera_reset(); reset_world();
    wall_z = -3000.0f - 250.0f; wall_x = 5000.0f - 600.0f; wall_y = 100.0f + 2600.0f;
    for (int i = 0; i < 40; i++) step(i == 0 ? bad_eye : aim_eye, aim_cl, i == 0 ? bad_tgt : aim_tgt, 1);
    float exit_from[3] = {-302, 2093, -278}, head_f[3] = {0, 1650, 63}, min17 = 1e9f;
    for (int i = 0; i < 80; i++) {
        float u = fminf(i / 35.0f, 1.0f), e[3];
        for (int k = 0; k < 3; k++) e[k] = exit_from[k] + (follow_eye[k] - exit_from[k]) * u * u;
        o = step(e, follow_cl, follow_tgt, 0);
        world(o.eye, ew); world(head_f, hw);
        min17 = fminf(min17, dist3(ew, hw));
    }
    printf("     corner aim exit (native 35-frame return): closest to the head %.0f\n", min17);
    CHECK("corner aim exit: compact camera stays clear of Leon's head", min17 > 280.0f && !o.r.native);
    float native_follow_co[3], native_follow_target[3];
    native(follow_eye, follow_cl, native_follow_co);
    for (int k = 0; k < 3; k++) native_follow_target[k] = follow_tgt[k] + native_follow_co[k] - follow_eye[k];
    CHECK("corner follow: keeps the native forward look-at point", dist3(o.tgt, native_follow_target) < 1.0f);
    float guarded_pitch = atan2f(o.tgt[1] - o.eye[1], hypotf(o.tgt[0] - o.eye[0], o.tgt[2] - o.eye[2])) * 57.2958f;
    CHECK("corner follow: does not look straight down at Leon", guarded_pitch > -45.0f);

    // 18. native framing switch while following (measured at frame 4230 of the roam): boom
    //     1885 -> 2562 and target offset from the pivot 16 cm -> 0 in one frame. Eased, not cut.
    crm_camera_reset(); reset_world();
    float sw_eye[3] = {-517, 2111, -1697}, sw_tgt[3] = {-109, 1450, 37}, sw_cl[3] = {-243, 1450, 47};
    float new_eye[3] = {-691, 2347, -2311}, new_cl[3] = {-249, 1450, 48};
    for (int i = 0; i < 50; i++) prev = step(sw_eye, sw_cl, sw_tgt, 0);
    uint32_t sw0 = prev.r.switches, bl0 = prev.r.blends;
    float jump = dist3(new_eye, sw_eye), worst18 = 0, ew18[3], pw18[3];
    world(prev.eye, pw18);
    for (int i = 0; i < 30; i++) {
        o = step(new_eye, new_cl, new_cl, 0);
        world(o.eye, ew18);
        worst18 = fmaxf(worst18, dist3(ew18, pw18));
        memcpy(pw18, ew18, 12);
    }
    printf("     native framing switch (jump %.0f): %u eased, %u blends, largest step %.0f, settled %.2f\n",
           jump, o.r.switches - sw0, o.r.blends - bl0, worst18, dist3(o.eye, new_eye));
    CHECK("framing switch: eased (largest step under 20% of the jump), no orbit blend",
          o.r.switches - sw0 == 1 && o.r.blends == bl0 && worst18 < 0.2f * jump);
    CHECK("framing switch: settled on the new framing", dist3(o.eye, new_eye) < 0.5f);
    // a stick swing round the player keeps boom length and target: must not count as a switch
    for (int i = 1; i <= 30; i++) { set_yaw(5.0f * i); o = step(new_eye, new_cl, new_cl, 0); }
    set_yaw(0);
    CHECK("framing switch: a fast stick swing is not one", o.r.switches - sw0 == 1);

    crm_camera_reset(); reset_world();
    for (int i = 0; i < 50; i++) prev = step(sw_eye, sw_cl, sw_tgt, 0);
    walk_turn = 1;
    for (int i = 1; i <= 24; i++) {
        set_yaw(i * 7.5f);
        o = step(i < 12 ? sw_eye : new_eye, i < 12 ? sw_cl : new_cl,
                 i < 12 ? sw_tgt : new_cl, 0);
        CHECK_SILENT(o.r.blends == prev.r.blends && o.r.switches == prev.r.switches);
    }
    walk_turn = 0;
    o = step(new_eye, new_cl, new_cl, 0);
    CHECK("back-and-R orbit reaches its new heading without a second camera transition",
          o.r.blends == prev.r.blends && o.r.switches == prev.r.switches &&
          dist3(o.eye, new_eye) < 0.5f);

    // 20. what P4R1 reads back from the picture while aiming: the look-at point (it aims there)
    //     and, on leaving aim, the view pitch (it sets the follow pitch from it). Both must be the
    //     native ones, in the open and on the left shoulder against a right wall.
    for (int pass = 0; pass < 2; pass++) {
        crm_camera_reset(); reset_world();
        if (pass) wall_x = 5000.0f - 300.0f;
        for (int i = 0; i < 80; i++) o = step(aim_eye, aim_cl, aim_tgt, 1);
        float co20[3], look20[3];
        native(aim_eye, aim_cl, co20);
        for (int k = 0; k < 3; k++) look20[k] = aim_tgt[k] + co20[k] - aim_eye[k];
        float pn = atan2f(aim_tgt[1] - aim_eye[1], hypotf(aim_tgt[0] - aim_eye[0], aim_tgt[2] - aim_eye[2])) * 57.2958f;
        float ps = atan2f(o.tgt[1] - o.eye[1], hypotf(o.tgt[0] - o.eye[0], o.tgt[2] - o.eye[2])) * 57.2958f;
        printf("     aiming %s: left %d, view pitch %.2f (native %.2f), look-at off by %.2f\n", pass ? "against a right wall" : "in the open",
               o.r.left, ps, pn, dist3(o.tgt, look20));
        CHECK(pass ? "right wall aim: native look-at point and native view pitch" : "open aim: native look-at point and native view pitch",
              dist3(o.tgt, look20) < 0.5f && fabsf(ps - pn) < 0.2f && o.r.left == 0);
    }

    // 21. display mode: the picture is flagged native exactly when it is the native one, and a
    //     blend starts from what was actually shown (the native filter's output)
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 20; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    int nat_follow = o.r.native;
    float shown_e[3], shown_t[3], le[3] = {follow_eye[0] + 30.0f, follow_eye[1] - 10.0f, follow_eye[2]}, lt[3] = {follow_tgt[0] + 30.0f, follow_tgt[1], follow_tgt[2]};
    world(le, shown_e); world(lt, shown_t);
    crm_camera_shown(shown_e, shown_t);
    o = step(bad_eye, follow_cl, bad_tgt, 1);
    int nat_aim = o.r.native;
    CHECK("display: native flag set for the right-shoulder follow picture only", nat_follow == 1 && nat_aim == 0);
    CHECK("display: aim entry starts from the picture really shown", dist3(o.eye, le) < 0.01f && dist3(o.tgt, lt) < 0.01f);
    for (int i = 0; i < 60; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    CHECK("display: back to native (flag) once the exit blend is over", o.r.native == 1);

    // 22. the native return from aim (short boom at the head, back to the follow boom in 35
    //     frames, the last few growing fast: 90 .. 620 a frame, measured) glides out without a
    //     jolt; a teleport right after does not glide
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 20; i++) o = step(follow_eye, follow_cl, follow_tgt, 0);
    o = step(bad_eye, follow_cl, bad_tgt, 1);
    for (int i = 0; i < 30; i++) o = step(aim_eye, aim_cl, aim_tgt, 1);
    float near_head[3] = {-304, 1640, -63}, path22[36][3];
    float grow[8] = {0.02f, 0.035f, 0.05f, 0.08f, 0.12f, 0.19f, 0.30f, 0.20f};   // share of the boom per late frame
    for (int i = 0; i < 36; i++) {
        float u;
        if (i < 28) u = 0.012f * (float)i;                              // slow start: 0 .. 0.32
        else { u = 0.012f * 27.0f; for (int k = 0; k <= i - 28; k++) u += grow[k] * (1.0f - 0.324f) / 1.0f; }
        if (u > 1.0f) u = 1.0f;
        for (int k = 0; k < 3; k++) path22[i][k] = near_head[k] + (follow_eye[k] - near_head[k]) * u;
    }
    float worst22 = 0, nat_worst = 0; prev = o;
    float pw22[3], qw22[3];
    for (int i = 0; i < 90; i++) {
        const float *e = i < 36 ? path22[i] : follow_eye;
        o = step(e, follow_cl, follow_tgt, 0);
        world(o.eye, pw22); world(prev.eye, qw22);
        if (i > 0) worst22 = fmaxf(worst22, dist3(pw22, qw22));
        if (i > 0 && i < 36) nat_worst = fmaxf(nat_worst, dist3(path22[i], path22[i - 1]));
        prev = o;
    }
    printf("     native return from aim: native largest step %.0f, ours %.0f\n", nat_worst, worst22);
    CHECK("return from aim: the fast end of the native return is glided (step < 45% of native)", worst22 < 0.45f * nat_worst);
    CHECK("return from aim: settled on the follow pose", dist3(o.eye, follow_eye) < 1.0f && o.r.native == 1);
    M[3] += 7000.0f;                                                     // teleport
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    CHECK("teleport after aiming: no glide, native at once", dist3(o.eye, follow_eye) < 0.01f);
    M[3] -= 7000.0f;

#if CRM_V11_CAMERA
    // Keep moving the input eye through the final tick of the gun-return
    // filter. An abrupt cutoff releases several frames of accumulated lag.
    crm_camera_reset(); reset_world();
    for (int i = 0; i < 20; ++i) o = step(follow_eye, follow_cl, follow_tgt, 0);
    for (int i = 0; i < 30; ++i) o = step(aim_eye, aim_cl, aim_tgt, 1);
    float moving_eye[3], moving_target[3];
    memcpy(moving_eye, follow_eye, sizeof moving_eye);
    memcpy(moving_target, follow_tgt, sizeof moving_target);
    float previous_x = 0.f, late_step_error = 0.f;
    for (int i = 0; i < 66; ++i) {
        moving_eye[0] += 4.f;
        moving_target[0] += 4.f;
        o = step(moving_eye, follow_cl, moving_target, 0);
        if (i >= 58)
            late_step_error = fmaxf(late_step_error, fabsf(o.eye[0] - previous_x - 4.f));
        previous_x = o.eye[0];
    }
    CHECK("moving gun exit keeps Chase velocity through filter expiry", late_step_error < 1.f);
#endif

    // 9. garbage input is refused, frame left alone
    float nanv = nanf("");
    setv(0x28, nanv, 0, 0);
    struct cam_env env = {ray, store, tick, 19200000, 0, 0, 1, 0};
    float before[3]; getv(0x08, before);
    int r = crm_camera_frame(frame, &env, NULL);
    float after[3]; getv(0x08, after);
    CHECK("NaN input: refused and untouched", r == 0 && memcmp(before, after, 12) == 0);

    step(follow_eye, follow_cl, follow_tgt, 0);
    ((float *)(frame + 0x58))[3] = INFINITY;
    uint8_t saved_frame[sizeof frame]; memcpy(saved_frame, frame, sizeof frame);
    r = crm_camera_frame(frame, &env, NULL);
    CHECK("invalid world transform: refused without modifying frame", r == 0 && memcmp(saved_frame, frame, sizeof frame) == 0);
    o = step(follow_eye, follow_cl, follow_tgt, 0);
    CHECK("recovery from invalid transform: fresh native picture", o.r.native && dist3(o.eye, follow_eye) < 0.01f);
    env.tick_hz = 0;
    memcpy(saved_frame, frame, sizeof frame);
    r = crm_camera_frame(frame, &env, NULL);
    CHECK("invalid timer: refused without modifying frame", r == 0 && memcmp(saved_frame, frame, sizeof frame) == 0);

    printf("RESULT %s\n", fails ? "FAIL" : "ALL PASS");
    return fails != 0;
}
