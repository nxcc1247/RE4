// Host-side tests for the display-only special aim session.
// The module and this test are built with Zig; camera.c supplies the same
// crm_atan2f/crm_sinf/crm_cosf used in the game module.
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "../src/special_view.h"

static int fails;
static void check(const char *name, int ok)
{
    printf("%s %s\n", ok ? "PASS" : "FAIL", name);
    if (!ok)
        fails++;
}
static float d2r(float d) { return d * 3.14159265f / 180.0f; }
static float r2d(float r) { return r * 57.29578f; }
static float nearf(float a, float b, float e) { return fabsf(a - b) <= e; }

static uint32_t g_ray_result;
static float g_hit[3];
static int g_ray_calls;
static uint32_t ray_stub(float *hit, float *nrm, float fx, float fy, float fz,
                         float tx, float ty, float tz)
{
    (void)nrm; (void)fx; (void)fy; (void)fz; (void)tx; (void)ty; (void)tz;
    g_ray_calls++;
    if (g_ray_result & 1u) {
        hit[0] = g_hit[0]; hit[1] = g_hit[1]; hit[2] = g_hit[2];
    }
    return g_ray_result;
}

static void snap(struct crm_sv_snapshot *s, float yaw, float pitch, float r)
{
    s->eye[0] = 0.0f; s->eye[1] = 0.0f; s->eye[2] = 0.0f;
    float cp = cosf(pitch);
    s->tgt[0] = sinf(yaw) * cp * r;
    s->tgt[1] = sinf(pitch) * r;
    s->tgt[2] = cosf(yaw) * cp * r;
}

static struct crm_sv_identity ident(int kind)
{
    struct crm_sv_identity id;
    memset(&id, 0, sizeof id);
    id.owner = 0x5000;
    id.wstate = 0x6000;
    id.gun = 0x7000;
    id.ctl = 0x8000;
    id.scene = 0;
    id.room = 0x1234;
    id.generation = 7;
    id.input_epoch = 99;
    id.kind = kind;
    return id;
}

static void input(struct crm_sv_input *in, const struct crm_sv_identity *id,
                  float yaw, float pitch, int tick)
{
    memset(in, 0, sizeof *in);
    in->id = *id;
    in->player[0] = 0.0f; in->player[1] = 0.0f; in->player[2] = 0.0f;
    in->control = 0.25f;
    in->g_eye[0] = 0.0f; in->g_eye[1] = 0.0f; in->g_eye[2] = 0.0f;
    float cp = cosf(pitch);
    in->g_tgt[0] = sinf(yaw) * cp * 1000.0f;
    in->g_tgt[1] = sinf(pitch) * 1000.0f;
    in->g_tgt[2] = cosf(yaw) * cp * 1000.0f;
    in->camera_tick = tick;
}

int main(void)
{
    struct crm_sv_identity id = ident(CRM_SV_KIND_GRENADE);
    struct crm_sv_snapshot shown, g;
    float player[3] = {0.0f, 0.0f, 0.0f};
    float tgt[3], yaw, pitch, body;
    struct crm_sv_input in;

    crm_sv_reset();
    g_ray_result = 0; /* camera-collision ABI: no hit -> far point */
    snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
    snap(&g, d2r(21.4f), d2r(17.4f), 1000.0f);
    check("begin valid prepress capture", crm_sv_begin(&id, &shown, &g, player, 0.25f, 10) == 1);
    check("seed body uses shown yaw", crm_sv_seed_for_body(&id, player, ray_stub, &body, tgt) == 1 &&
          nearf(r2d(body), 21.4f, 0.03f));
    check("seed target comes from shown ray",
          nearf(tgt[2], 50000.0f * cosf(d2r(17.4f)) * cosf(d2r(21.4f)), 2.0f) &&
          g_ray_calls == 1);
    input(&in, &id, d2r(21.4f), d2r(17.4f), 1);
    check("anchor direction equals shown", crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 1 &&
          nearf(r2d(yaw), 21.4f, 0.05f) && nearf(r2d(pitch), 17.4f, 0.05f));

    /* Native ready camera settles far away while the anchor keeps the captured view. */
    for (int f = 0; f < 8; f++) {
        input(&in, &id, d2r(36.0f), d2r(-0.5f), 1);
        check("anchor holds shown target during native settle",
              crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 1 &&
              nearf(r2d(yaw), 21.4f, 0.10f) && nearf(r2d(pitch), 17.4f, 0.10f));
    }
    input(&in, &id, d2r(36.0f), d2r(-0.5f), 0);
    (void)crm_sv_direction(&in, ray_stub, &yaw, &pitch);
    check("handoff reached relative", crm_sv_report()->phase == CRM_SV_RELATIVE);

    /* In RELATIVE, native yaw/pitch changes must pass through one-for-one. */
    input(&in, &id, d2r(41.0f), d2r(-5.5f), 1);
    check("relative yaw follows native +5 deg",
          crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 1 &&
          nearf(r2d(yaw), 26.4f, 0.10f));
    check("relative pitch follows native -5 deg",
          nearf(r2d(pitch), 12.4f, 0.10f));

    /* Scope handoff and no re-apply on chase. */
    check("scope tick keeps session but hands off",
          crm_sv_tick(&id, 1, 30) == 1 && crm_sv_report()->phase == CRM_SV_SCOPE);
    input(&in, &id, d2r(41.0f), d2r(-5.5f), 1);
    check("scope direction is not corrected", crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 0);
    check("chase after scope stays suppressed",
          crm_sv_tick(&id, 0, 31) == 1 && crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 0);
    crm_sv_cancel(8);
    check("release clears", !crm_sv_active() && crm_sv_report()->phase == CRM_SV_OFF);

    /* Full identity binding. */
    const int kinds[] = {CRM_SV_KIND_GRENADE, CRM_SV_KIND_RIFLE_A, CRM_SV_KIND_RIFLE_B};
    for (int k = 0; k < 3; k++) {
        struct crm_sv_identity ik = ident(kinds[k]);
        crm_sv_reset();
        snap(&shown, d2r(-10.0f), d2r(-20.0f), 1000.0f);
        snap(&g, d2r(-10.0f), d2r(-20.0f), 1000.0f);
        check("begin low aim kind", crm_sv_begin(&ik, &shown, &g, player, 0.0f, 1) == 1);
        input(&in, &ik, d2r(-10.0f), d2r(-20.0f), 1);
        check("low/up-down anchor", crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 1 &&
              nearf(r2d(pitch), -20.0f, 0.1f));
        struct crm_sv_identity bad = ik;
        bad.room ^= 1;
        check("room token change clears", crm_sv_tick(&bad, 0, 2) == 0 && !crm_sv_active());
        crm_sv_reset();
        crm_sv_begin(&ik, &shown, &g, player, 0.0f, 1);
        bad = ik; bad.generation++;
        check("generation change clears", crm_sv_tick(&bad, 0, 2) == 0 && !crm_sv_active());
        crm_sv_reset();
        crm_sv_begin(&ik, &shown, &g, player, 0.0f, 1);
        bad = ik; bad.gun++;
        check("heap gun change clears", crm_sv_tick(&bad, 0, 2) == 0 && !crm_sv_active());
        crm_sv_reset();
        crm_sv_begin(&ik, &shown, &g, player, 0.0f, 1);
        bad = ik; bad.ctl++;
        check("controller CODE change clears", crm_sv_tick(&bad, 0, 2) == 0 && !crm_sv_active());
        crm_sv_reset();
        crm_sv_begin(&ik, &shown, &g, player, 0.0f, 1);
        bad = ik; bad.owner++;
        check("owner change clears", crm_sv_tick(&bad, 0, 2) == 0 && !crm_sv_active());
    }

    /* Invalid kind is rejected even with a valid-looking chain. */
    crm_sv_reset();
    id = ident(CRM_SV_KIND_NONE);
    check("unknown controller kind rejected", crm_sv_begin(&id, &shown, &g, player, 0.0f, 1) == 0);

    /* Failed begin must clear the previous active session. */
    id = ident(CRM_SV_KIND_GRENADE);
    crm_sv_reset();
    crm_sv_begin(&id, &shown, &g, player, 0.0f, 1);
    struct crm_sv_snapshot badsnap = shown;
    badsnap.eye[0] = NAN;
    check("failed begin clears old session",
          crm_sv_begin(&id, &badsnap, &g, player, 0.0f, 2) == 0 && !crm_sv_active());

    /* Camera-collision ABI: bit0 means hit; bit1 alone must be treated as no hit. */
    crm_sv_reset();
    g_ray_result = 2; g_hit[0] = 0.0f; g_hit[1] = 200.0f; g_hit[2] = 1000.0f;
    snap(&shown, 0.0f, 0.0f, 1000.0f);
    snap(&g, 0.0f, 0.0f, 1000.0f);
    crm_sv_begin(&id, &shown, &g, player, 0.0f, 1);
    check("ray bit1 is not a hit (camera ABI)", crm_sv_seed_for_body(&id, player, ray_stub, &body, tgt) == 1 &&
          nearf(tgt[2], 50000.0f, 1.0f) && crm_sv_report()->ray_result == 2);
    crm_sv_reset();
    g_ray_result = 1; g_hit[0] = 0.0f; g_hit[1] = 0.0f; g_hit[2] = 1000.0f;
    crm_sv_begin(&id, &shown, &g, player, 0.0f, 1);
    check("ray bit0 uses hit", crm_sv_seed_for_body(&id, player, ray_stub, &body, tgt) == 1 &&
          nearf(tgt[2], 1000.0f, 0.1f));
    crm_sv_reset();
    g_hit[2] = -1000.0f; /* behind the torso */
    crm_sv_begin(&id, &shown, &g, player, 0.0f, 1);
    check("hit behind torso fails closed", crm_sv_seed_for_body(&id, player, ray_stub, &body, tgt) == 0);
    crm_sv_reset();

    for (int kind = CRM_SV_KIND_RIFLE_A; kind <= CRM_SV_KIND_RIFLE_B; ++kind) {
        struct crm_sv_identity rifle = ident(kind);
        for (int sign = -1; sign <= 1; sign += 2) {
            float pitch = sign * d2r(68.f);
            snap(&shown, 0.f, pitch, 1000.f);
            g_hit[2] = 1000.f;
            g_hit[1] = 1450.f + tanf(pitch) * g_hit[2];
            crm_sv_begin(&rifle, &shown, &g, player, 0.f, 1);
            check("rifle keeps steep hit height", crm_sv_seed_for_body(&rifle, player, ray_stub, &body, tgt) &&
                  nearf(tgt[1], g_hit[1], .1f));
            crm_sv_reset();
        }
    }

    /* Finite inputs fail closed. */
    g_ray_result = 0;
    snap(&shown, 0.0f, 0.0f, 1000.0f);
    badsnap = shown; badsnap.tgt[0] = INFINITY;
    check("Inf shown rejected", crm_sv_begin(&id, &badsnap, &g, player, 0.0f, 1) == 0);
    snap(&g, 0.0f, 0.0f, 1000.0f); g.eye[1] = NAN;
    check("NaN G rejected", crm_sv_begin(&id, &shown, &g, player, 0.0f, 1) == 0);
    crm_sv_reset(); snap(&g, 0.0f, 0.0f, 1000.0f);
    crm_sv_begin(&id, &shown, &g, player, 0.0f, 1);
    input(&in, &id, 0.0f, 0.0f, 1); in.g_tgt[2] = NAN;
    check("NaN native display fails closed", crm_sv_direction(&in, ray_stub, &yaw, &pitch) == 0);

    /* ---- ANCHOR takeover from the verified real right stick (C9 regression) ----
       The anchor may only hide the automatic ready camera.  The caller supplies
       in->right_stick = the shipped right_camera_vector w0 (mapped pair, native
       dead zone) for the same camera frame; native camera motion alone is never
       input:
       - native yaw moving with right_stick=0 must keep the full inherit,
       - a held stick must hand over on its first usable frame, with that frame's
         own native step already visible. */
    {
        struct crm_sv_identity ih = ident(CRM_SV_KIND_GRENADE);

        /* Native yaw moving every frame, no stick: this is the ready camera. */
        for (int dir = 0; dir < 2; dir++) {
            float step = dir ? d2r(-1.5f) : d2r(1.5f);
            crm_sv_reset();
            g_ray_result = 0;
            snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
            snap(&g, d2r(30.0f), d2r(12.0f), 1000.0f);
            check("native motion begin", crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1) == 1);
            float y = d2r(30.0f);
            int held = 0;
            for (int f = 0; f < 20; f++) {
                input(&in, &ih, y, d2r(12.0f), 1);
                in.right_stick = 0;
                if (crm_sv_direction(&in, ray_stub, &yaw, &pitch) != 1) {
                    held = -1;
                    break;
                }
                if (crm_sv_report()->phase != CRM_SV_ANCHOR || !nearf(r2d(yaw), 21.4f, 0.05f)) {
                    held = f + 1;
                    break;
                }
                y += step;
            }
            check(dir ? "native yaw motion alone is not input (-)"
                      : "native yaw motion alone is not input (+)",
                  held == 0);
        }

        /* Held stick, both directions: take over on the first usable frame. */
        for (int dir = 0; dir < 2; dir++) {
            float step = dir ? d2r(-1.5f) : d2r(1.5f);
            crm_sv_reset();
            g_ray_result = 0;
            snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
            snap(&g, d2r(30.0f), d2r(12.0f), 1000.0f);
            crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1);
            float y = d2r(30.0f);
            int took = 0;
            for (int f = 0; f < 6; f++) {
                input(&in, &ih, y, d2r(12.0f), 1);
                in.right_stick = 1;
                if (crm_sv_direction(&in, ray_stub, &yaw, &pitch) != 1) {
                    took = -1;
                    break;
                }
                if (crm_sv_report()->phase == CRM_SV_RELATIVE) {
                    took = f + 1;
                    break;
                }
                y += step;
            }
            check(dir ? "held -yaw stick leaves the anchor at once"
                      : "held +yaw stick leaves the anchor at once",
                  took == 1);
            /* Constant offset on live native yaw afterwards. */
            float a0 = 0.0f, a1 = 0.0f, b0 = 0.0f, b1 = 0.0f;
            input(&in, &ih, y, d2r(12.0f), 1);
            in.right_stick = 1;
            crm_sv_direction(&in, ray_stub, &a0, &b0);
            input(&in, &ih, y + step, d2r(12.0f), 1);
            in.right_stick = 1;
            crm_sv_direction(&in, ray_stub, &a1, &b1);
            check(dir ? "held -yaw handoff follows native 1:1"
                      : "held +yaw handoff follows native 1:1",
                  nearf(r2d(a1 - a0), r2d(step), 0.02f) && nearf(r2d(b1 - b0), 0.0f, 0.02f));
            for (int k = 0; k < 5; k++) {
                y += d2r(3.0f);
                input(&in, &ih, y, d2r(12.0f), 1);
                in.right_stick = 1;
                crm_sv_direction(&in, ray_stub, &a1, &b1);
            }
            check(dir ? "held -yaw is not pinned to the prepress target"
                      : "held +yaw is not pinned to the prepress target",
                  __builtin_fabsf(r2d(a1) - 21.4f) > 8.0f);
        }

        /* Stick already held at the press: the first camera tick still shows the
           prepress target (21.4/17.4), and only the next frame follows the real
           native delta. */
        crm_sv_reset();
        g_ray_result = 0;
        snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
        snap(&g, d2r(30.0f), d2r(12.0f), 1000.0f);
        crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1);
        input(&in, &ih, d2r(31.5f), d2r(10.5f), 1);
        in.right_stick = 1;
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        check("stick held at the press hands over on the first tick",
              crm_sv_report()->phase == CRM_SV_RELATIVE);
        check("first-tick handoff inherits the prepress view",
              nearf(r2d(yaw), 21.4f, 0.05f) &&
              nearf(r2d(pitch), 17.4f, 0.05f));
        input(&in, &ih, d2r(33.0f), d2r(10.5f), 1);
        in.right_stick = 1;
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        check("second frame follows the real native delta",
              nearf(r2d(yaw), 21.4f + 1.5f, 0.05f) &&
              nearf(r2d(pitch), 17.4f, 0.05f));

        /* Same camera frame, intermediate copy then final copy: only the final
           copy updates the frame calibration used by a later handoff. */
        crm_sv_reset();
        g_ray_result = 0;
        snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
        snap(&g, d2r(21.4f), d2r(17.4f), 1000.0f);
        crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1);
        input(&in, &ih, d2r(30.0f), d2r(17.4f), 1);
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        input(&in, &ih, d2r(40.0f), d2r(17.4f), 0);
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        input(&in, &ih, d2r(41.0f), d2r(17.4f), 1);
        in.right_stick = 1;
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        check("intermediate copy does not replace the handoff calibration",
              crm_sv_report()->phase == CRM_SV_RELATIVE &&
              nearf(r2d(yaw), 41.0f - (30.0f - 21.4f), 0.05f));

        /* Neutral stick, native yaw moving every frame past the 90-frame cap:
           the timeout frame keeps the shown view; the next frame follows. */
        crm_sv_reset();
        g_ray_result = 0;
        snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
        snap(&g, d2r(21.4f), d2r(17.4f), 1000.0f);
        crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1);
        float yt = d2r(21.4f);
        int timed = 0;
        for (int f = 0; f < 91; f++) {
            input(&in, &ih, yt, d2r(17.4f), 1);
            in.right_stick = 0;
            crm_sv_direction(&in, ray_stub, &yaw, &pitch);
            if (crm_sv_report()->phase == CRM_SV_RELATIVE) {
                timed = f + 1;
                break;
            }
            yt += d2r(1.5f);
        }
        check("neutral native motion times out at the 90-frame cap", timed == 90);
        check("timeout frame keeps the shown view",
              nearf(r2d(yaw), 21.4f, 0.05f));
        input(&in, &ih, yt + d2r(1.5f), d2r(17.4f), 1);
        in.right_stick = 0;
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        check("frame after the timeout follows native",
              nearf(r2d(yaw), 21.4f + 1.5f, 0.05f));

        /* Vertical control step: the triggering frame already shows the native
           pitch step (no swallowed first input frame). */
        crm_sv_reset();
        g_ray_result = 0;
        snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
        snap(&g, d2r(21.4f), d2r(17.4f), 1000.0f);
        crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1);
        for (int f = 0; f < 4; f++) {
            input(&in, &ih, d2r(21.4f + (float)f), d2r(17.4f), 1);
            crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        }
        check("vertical: still anchored before the control step",
              crm_sv_report()->phase == CRM_SV_ANCHOR);
        input(&in, &ih, d2r(25.4f), d2r(15.4f), 1);
        in.control = 0.25f + 0.05f;
        crm_sv_direction(&in, ray_stub, &yaw, &pitch);
        check("vertical control step leaves the anchor",
              crm_sv_report()->phase == CRM_SV_RELATIVE);
        check("vertical takeover frame shows its own native step",
              nearf(r2d(pitch), 15.4f, 0.05f) && nearf(r2d(yaw), 25.4f - 3.0f, 0.05f));

        /* Automatic ready turn: native motion with no stick is inherited, then
           the settled handoff keeps the shown direction. */
        crm_sv_reset();
        g_ray_result = 0;
        snap(&shown, d2r(21.4f), d2r(17.4f), 1000.0f);
        snap(&g, d2r(21.4f), d2r(17.4f), 1000.0f);
        crm_sv_begin(&ih, &shown, &g, player, 0.25f, 1);
        float yr = d2r(21.4f);
        const float dec[] = {3.0f, 1.5f, 0.75f, 0.38f, 0.19f, 0.09f, 0.05f, 0.02f};
        int early = 0;
        for (int f = 0; f < 8; f++) {
            input(&in, &ih, yr, d2r(17.4f), 1);
            crm_sv_direction(&in, ray_stub, &yaw, &pitch);
            if (crm_sv_report()->phase != CRM_SV_ANCHOR)
                early = f + 1;
            else if (!nearf(r2d(yaw), 21.4f, 0.05f))
                early = -(f + 1);
            yr += d2r(dec[f]);
        }
        check("decaying automatic ready turn keeps the inherit", early == 0);
        int settled = 0;
        for (int f = 0; f < 8 && !settled; f++) {
            input(&in, &ih, yr, d2r(17.4f), 1);
            crm_sv_direction(&in, ray_stub, &yaw, &pitch);
            if (crm_sv_report()->phase == CRM_SV_RELATIVE)
                settled = f + 1;
        }
        check("settled automatic ready turn hands off", settled > 0);
        check("settled handoff keeps the shown direction",
              nearf(r2d(yaw), 21.4f, 0.1f));
        crm_sv_reset();
    }

    printf("RESULT %s\n", fails ? "FAIL" : "ALL PASS");
    return fails ? 1 : 0;
}