// Replay a real raw-room trace through camera.c. The CSV is generated from
// logs/raw-room.json: frame, wi.xyz, cl.xyz, ti.xyz, co.xyz (local coordinates).
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "camera.h"

static uint8_t frame[0x100];
static float store[6];
static uint64_t tick;
static int fails;

static float d3(const float *a, const float *b)
{
    float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return sqrtf(x * x + y * y + z * z);
}
static void setv(int off, const float *v)
{
    float *f = (float *)(frame + off);
    f[0] = v[0]; f[1] = v[1]; f[2] = v[2];
}
static uint32_t noray(float *hit, float *n, float a, float b, float c, float d, float e, float f)
{
    (void)hit; (void)n; (void)a; (void)b; (void)c; (void)d; (void)e; (void)f;
    return 0;
}
static void check(int ok, const char *what, int frame_no)
{
    if (!ok) {
        printf("FAIL %s at frame %d\n", what, frame_no);
        fails++;
    }
}

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    FILE *f = fopen(argv[1], "r");
    if (!f) return 2;
    crm_camera_reset();
    float m[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
    memcpy(frame + 0x58, m, sizeof m);
    int n = 0, native = 0, compressed = 0, small = 0, modified = 0;
    float max_boom_step = 0, max_native_step = 0, prev_boom = 0, prev_native = 0;
    float max_out = 0, max_native_out = 0, max_mod_out = 0;
    int fr;
    float w[3], l[3], t[3], c[3];
    while (fscanf(f, "%d,%f,%f,%f,%f,%f,%f,%f,%f,%f,%f,%f,%f", &fr,
                  &w[0], &w[1], &w[2], &l[0], &l[1], &l[2], &t[0], &t[1], &t[2],
                  &c[0], &c[1], &c[2]) == 13) {
        setv(0x28, w); setv(0x34, l); setv(0x40, t); setv(0x08, c); setv(0x14, t);
        struct cam_env env = {noray, store, tick, 19200000, 0, 0, 1, 0};
        struct cam_report r;
        tick += 320000;
        crm_camera_frame(frame, &env, &r);
        float e[3], tg[3];
        memcpy(e, frame + 0x08, 12);
        memcpy(tg, frame + 0x14, 12);
        float hard = d3(c, l);
        float head_y = l[1] + 50.0f + 150.0f;
        float room = sqrtf(c[0] * c[0] + (c[1] - head_y) * (c[1] - head_y) + c[2] * c[2]);
        int comp = d3(w, c) > 150.0f;
        if (comp)
            compressed++;
        int is_small = comp && hard < 1200.0f && room < 1200.0f;
        if (is_small)
            small++;
        if (r.native) {
            native++;
            check(d3(e, c) < 0.05f, "native frame must pass through", fr);
        }
        // Audit EVERY modified frame, not only a room threshold subset. This includes
        // the recovery frames just outside room_follow that the old harness missed.
        int moved = d3(e, c) > 0.01f;
        if (moved) {
            modified++;
            check(isfinite(e[0]) && isfinite(e[1]) && isfinite(e[2]) &&
                  isfinite(tg[0]) && isfinite(tg[1]) && isfinite(tg[2]),
                  "smoothed eye/target finite", fr);
            float v1[3] = {c[0] - l[0], c[1] - l[1], c[2] - l[2]};
            float v2[3] = {e[0] - l[0], e[1] - l[1], e[2] - l[2]};
            float cr[3] = {v1[1] * v2[2] - v1[2] * v2[1], v1[2] * v2[0] - v1[0] * v2[2],
                           v1[0] * v2[1] - v1[1] * v2[0]};
            float cross = sqrtf(cr[0] * cr[0] + cr[1] * cr[1] + cr[2] * cr[2]);
            check(cross < hard * 1.0f + 0.5f, "smoothed eye stays on native boom", fr);
            check(d3(e, l) <= hard + 0.5f, "smoothed eye never passes native collision", fr);
            float nv[3] = {t[0] - c[0], t[1] - c[1], t[2] - c[2]};
            float ov[3] = {tg[0] - e[0], tg[1] - e[1], tg[2] - e[2]};
            float nn = sqrtf(nv[0]*nv[0]+nv[1]*nv[1]+nv[2]*nv[2]);
            float oo = sqrtf(ov[0]*ov[0]+ov[1]*ov[1]+ov[2]*ov[2]);
            float dot = (nv[0]*ov[0]+nv[1]*ov[1]+nv[2]*ov[2]) / (nn * oo + 1e-9f);
            check(dot > 0.999f, "smoothed view direction is preserved", fr);
        }
        float boom = d3(e, l);
        if (n) {
            max_boom_step = fmaxf(max_boom_step, fabsf(boom - prev_boom));
            max_native_step = fmaxf(max_native_step, fabsf(hard - prev_native));
            if (hard > prev_native) {
                max_out = fmaxf(max_out, boom - prev_boom);
                max_native_out = fmaxf(max_native_out, hard - prev_native);
                if (moved)
                    max_mod_out = fmaxf(max_mod_out, boom - prev_boom);
            }
        }
        prev_boom = boom; prev_native = hard; n++;
    }
    fclose(f);
    printf("frames %d, native pass-through %d, compressed %d, small %d, modified %d\n",
           n, native, compressed, small, modified);
    printf("max candidate boom step %.1f, max native boom step %.1f\n", max_boom_step, max_native_step);
    printf("max outward candidate %.1f, max outward native %.1f, max outward modified %.1f\n",
           max_out, max_native_out, max_mod_out);
#if CRM_V11_CAMERA
    check(max_out <= fmaxf(max_native_out, 9.05f) + 0.1f,
          "candidate positive boom step never exceeds native or the release cap", 0);
    check(max_mod_out < 12.0f, "modified-frame outward release is capped", 0);
#endif
    printf("RESULT %s\n", fails ? "FAIL" : "ALL PASS");
    return fails ? 1 : 0;
}
