// RE4 CRM code module (subsdk1).
// rtld calls _init (DT_INIT) after relocating every module. It finds main through the one
// symbol this module imports (nnMain, exported by main), checks a known instruction there,
// and reports the result with svcOutputDebugString (Eden prints it as Debug.Emulated).
// Every symbol is hidden: an exported name could interpose on sdk functions for main.
#include <stdint.h>
#include <stddef.h>
#include "camera.h"
#include "campaign.h"
#include "locomotion.h"
#if CRM_SPECIAL_VIEW
#include "special_view.h"
#endif
#if !defined(CRM_TELEMETRY) || CRM_TELEMETRY
#include "pose_probe.h"
#endif

#ifndef CRM_CAMERA
#define CRM_CAMERA 1        // 1: smooth camera in this module; 0: P4R2 slide in subsdk0 (P4R4 behaviour)
#endif
#ifndef CRM_STORE_SYNC
#define CRM_STORE_SYNC 1    // write our aim eye/target x into the native camera cache (main+1132A30)
#endif
#ifndef CRM_PASSTHROUGH
#define CRM_PASSTHROUGH 0   // 1: diagnostic, camera computed and logged on a copy, game frame untouched
#endif
#ifndef CRM_DISPLAY
// 1: the game camera stays native (frame untouched, as CRM_PASSTHROUGH); our picture replaces
// only the view matrix when main copies the CAMERA into G (main+1209C). P4R1 seeds its aim and
// its own aim entry/exit transitions from G's Eye/Target, which therefore stay native.
#define CRM_DISPLAY 1
#endif
#ifndef CRM_TELEMETRY
#define CRM_TELEMETRY 1     // one log line per camera frame (Eden only: debug output)
#endif
#ifndef CRM_SPECIAL_POSE
#define CRM_SPECIAL_POSE 0  // C6 special controller call-boundary seed (candidate only)
#endif
#ifndef CRM_C7_CLEAR
#define CRM_C7_CLEAR 0      // C7 post-clear one-shot restore (candidate only)
#endif
#ifndef CRM_C8_CONTROL
#define CRM_C8_CONTROL 0    // C8 one-shot native weapon+0x28 control seed (candidate only)
#endif
#ifndef CRM_TELEMETRY_ALL
#define CRM_TELEMETRY_ALL 0 // diagnostic: log every camera frame, not only interesting ones
#endif
#ifndef CRM_SPECIAL_SEED
#define CRM_SPECIAL_SEED 0  // candidate only: explicit rifle/grenade aim-entry seeding
#endif
#ifndef CRM_SPECIAL_VIEW
#define CRM_SPECIAL_VIEW 0  // candidate only: independent display-only special aim session
#endif
#ifndef CRM_V11_GYRO
#define CRM_V11_GYRO 0      // v1.1: runtime gyro aiming switch (replaces the blanket NoGyro build)
#endif

#define NNMAIN_OFFSET  0x4F8300u        // nnMain in RE4 1.0.2 main
#define CHECK_OFFSET   0x19CC8u         // native "mov x0, x19" in the aim camera
#define CHECK_WORD     0xAA1303E0u
#define RAY_OFFSET     0x10940u         // native camera ray cast
#define GATE_OFFSET    0x5A1B28u        // P4R1: returns the player while aiming, else 0
#define AIM_REL_YAW    0x524u           // player: aim yaw relative to the body (native 0x33DF80)
#define BODY_YAW       0xB4u            // player: body yaw
#define CAM_MODE       0x113176Cu       // camera mode byte (0xA chase)
#define HELD_NOW       0x124EC50u       // button state (bit 4: aim held)
#define HELD_PREV      0x124EC48u       // previous button state
#define RAISE_PENDING  0x1131C34u       // native raise: deferred body-yaw turn (P4R1 zeroes it on a seed)
// QFPS camera (CamCtrl main+0x1131718 + 0x2A8, native 0x19B20): +0x270 vertical value p. Aiming:
// p = aim vertical (main+0x1265A08, other weapons main+0x12661C4, via 0x33CB00); following: right
// stick, else p *= 0.9 per frame. (+0x274 is RAISE_PENDING above.)
#define QFPS_VERT      0x1131C30u
#define G_PTR          0xB1AE08u        // -> G (camera object): Eye +0x14C, Target +0x158
#ifndef CRM_RAISE_FIX
// 1: on the aim press, once P4R1 has turned the body to the camera view (aim_produce), clear the
// native raise's deferred body turn (main+1131C34 = QFPS+0x274). P4R1 clears it itself, but the
// camera update later in the same frame writes it again from the right stick (x -60 deg), and
// the raise then turns the body 40-60 deg away from the view the display stays anchored on
// (measured: the turn equals that value every time).
#define CRM_RAISE_FIX 1
#endif
#define AIM_VERT       0x1265A08u
#define AIM_VERT2      0x12661C4u
#define GUN_CTL        0x1265A28u   // current gun controller (P4R1 r6_weapon_intent uses the same)
#define STATE_GUN      0x600
#define STATE_KNIFE    0xB00
#define AIM_MODE_CHASE 0x0Au
#define AIM_MODE_SCOPE 0x11u
#define GUN_GRENADE    0x31B9F0u   // raw-grenade gc 0x805919f0 with main 0x80276000
#define GUN_RIFLE_A    0x332CC0u
#define GUN_RIFLE_B    0x333DF0u
#define WEAPON_STATE   0x938u      // P+0x938: native weapon/state object (wstate)
#define WEAPON_OBJECT  0x38u       // wstate+0x38: heap gun object
#define WEAPON_OWNER   0x3F8u      // gun+0x3F8: native owner player
#define WEAPON_CONTROL 0x28u       // wstate+0x28: native control accumulator (radians)
#define TORSO_HEIGHT   1450.0f     // ordinary-gun target torso offset (r8_torso_height)
#define CONTROL_LIMIT  1.5707964f  // original normalized +/-1 maps to +/-pi/2
#define C8_COORD_LIMIT 1.0e8f      // reject non-finite or implausible game coordinates
#define C8_DIST_LIMIT  1.0e8f
#define R8_STATE       0xB2CD20u   // R8 capture: +AC fire epoch, +6C fire pose ran, +50 chest part, +58 quat
#define INPUT_EPOCH    0xB2C7E0u
#define FIRE_EPOCH_OFF 0xACu
#define FIRE_RAN_OFF   0x6Cu
#define CHEST_PART_OFF 0x50u
#define CHEST_QUAT_OFF 0x58u

// The compiler may emit these for struct copies; keep them local (hidden) to this module.
void *memcpy(void *d, const void *s, size_t n) { uint8_t *a = d; const uint8_t *b = s; while (n--) *a++ = *b++; return d; }
void *memset(void *d, int c, size_t n) { uint8_t *a = d; while (n--) *a++ = (uint8_t)c; return d; }
void *memmove(void *d, const void *s, size_t n)
{
    uint8_t *a = d; const uint8_t *b = s;
    if (a < b) while (n--) *a++ = *b++;
    else { a += n; b += n; while (n--) *--a = *--b; }
    return d;
}

extern char nnMain[] __attribute__((visibility("default")));
extern char __module_start[];

// volatile so the stores survive optimisation and a debugger can read them back
#if defined(CRM_V11_QTE) && CRM_V11_QTE
volatile uintptr_t g_main_base;
#else
static volatile uintptr_t g_main_base;
#endif
static volatile int g_main_ok;
static volatile uint32_t g_init_calls;
static volatile uint32_t g_wall_calls;

#if CRM_V11_GYRO
#ifndef CRM_V11_MENU
#define CRM_V11_MENU 0
#endif
// Bit 0 enables gyro aim. Bits 1–3 enable scene, grab and boss QTE assistance.
// Bit 4 selects the gameplay mapping beneath user-defined buttons.
__attribute__((section(".data.crm_settings"), used))
uint32_t crm_settings_word = CRM_V11_MENU ? 0x11u : 1u;
void crm_gyro_report(float result[3]);
int crm_gyro_aim_active(uintptr_t main);
int crm_knife_owner(uintptr_t main, const uint8_t *player, const uint8_t *game);
int crm_knife_aim_camera(uintptr_t main, const uint8_t *player);
int crm_bow_aim_camera(uintptr_t main, const uint8_t *player);
float crm_knife_draw_basis_yaw(uintptr_t main, const uint8_t *player);

void crm_aim_camera_basis(uintptr_t camera, float *basis, uintptr_t main)
{
    ((void (*)(uintptr_t, float *))(main + 0x17f40))(camera, basis);

    uintptr_t player = *(const uintptr_t *)(main + 0x113b398);
    const void *game = *(const void *const *)(main + G_PTR);
    if (!player || *(const uint8_t *)(main + CAM_MODE) != AIM_MODE_CHASE ||
        !crm_gun_playable_rig(game))
        return;
    // Turn the camera basis with the current aim. Its position, native pitch
    // and local shoulder offsets still go through the regular camera solver.
    float yaw;
    if (*(const uint8_t *)(player + 0x116) == 0) {
        yaw = crm_knife_draw_basis_yaw(main, (const uint8_t *)player);
    } else {
        int gun = (*(const uint64_t *)(main + HELD_NOW) & *(const uint64_t *)(main + HELD_PREV) & 0x10u) &&
                  *(const uint16_t *)(player + 0x114) == STATE_GUN;
        if (!gun && !crm_knife_aim_camera(main, (const uint8_t *)player))
            return;
        yaw = *(const float *)(player + AIM_REL_YAW);
        if (!(yaw >= -0.8f && yaw <= 0.8f))
            return;
    }
    if (yaw == 0.f)
        return;
    float sine = crm_sinf(yaw), cosine = crm_cosf(yaw);
    for (int axis = 0; axis < 3; ++axis) {
        float x = basis[axis], z = basis[8 + axis];
        basis[axis] = cosine * x + sine * z;
        basis[8 + axis] = cosine * z - sine * x;
    }
}
#endif

#if CRM_TELEMETRY
// svcOutputDebugString: Eden prints it (Debug.Emulated). Debug builds only; release builds
// (CRM_TELEMETRY=0) never make this call.
static void out(const char *s, size_t n)
{
    register const char *x0 __asm__("x0") = s;
    register size_t x1 __asm__("x1") = n;
    __asm__ volatile("svc 0x27" : "+r"(x0), "+r"(x1) : : "memory");
}

static size_t put_str(char *b, size_t i, const char *s)
{
    while (*s)
        b[i++] = *s++;
    return i;
}

static size_t put_hex(char *b, size_t i, uint64_t v)
{
    b[i++] = '0';
    b[i++] = 'x';
    for (int k = 60; k >= 0; k -= 4)
        b[i++] = "0123456789abcdef"[(v >> k) & 15];
    return i;
}
#endif

// lld records the function named _init as DT_INIT.
void _init(void)
{
    uintptr_t main_base = (uintptr_t)nnMain - NNMAIN_OFFSET;
    int ok = (main_base & 0xFFF) == 0 && *(volatile uint32_t *)(main_base + CHECK_OFFSET) == CHECK_WORD;
    g_main_base = main_base;
    g_main_ok = ok;
    g_init_calls = g_init_calls + 1;
#if CRM_TELEMETRY
    char b[160];
    size_t i = 0;
    i = put_str(b, i, "[CRM] subsdk1 init: self=");
    i = put_hex(b, i, (uintptr_t)__module_start);
    i = put_str(b, i, " main=");
    i = put_hex(b, i, main_base);
    i = put_str(b, i, ok ? " check=OK" : " check=FAIL");
    out(b, i);
#endif
}

#if CRM_TELEMETRY
static size_t put_dec(char *b, size_t i, int32_t v)
{
    char t[12];
    int n = 0;
    uint32_t u = v < 0 ? (uint32_t)(-(int64_t)v) : (uint32_t)v;
    if (v < 0)
        b[i++] = '-';
    do {
        t[n++] = (char)('0' + u % 10);
        u /= 10;
    } while (u);
    while (n)
        b[i++] = t[--n];
    return i;
}

static size_t put_vec(char *b, size_t i, const char *tag, const float *v)
{
    // tenths of a game unit, enough to see jumps without float formatting
    i = put_str(b, i, tag);
    for (int k = 0; k < 3; k++) {
        if (k)
            b[i++] = ',';
        float f = v[k] * 10.0f;
        i = put_dec(b, i, f > 2e9f ? 2000000000 : f < -2e9f ? -2000000000 : (int32_t)f);
    }
    return i;
}

// Raw integer fields (state bytes, flags, seed count) are printed unscaled so a log
// reader cannot confuse them with the tenths convention of put_vec.
static size_t put_ints(char *b, size_t i, const char *tag, const int32_t *v, int n)
{
    i = put_str(b, i, tag);
    for (int k = 0; k < n; k++) {
        if (k)
            b[i++] = ',';
        i = put_dec(b, i, v[k]);
    }
    return i;
}
#endif

#define CAM_STORE 0x1132A30u    // native camera cache: eye +0, target +0xC (local space)
#define VIEW_FN   0x19F60u      // native: CAMERA view basis/matrix from Eye +0xA4, Target +0xB0, roll +0xBC
#define CAMERA_SIZE 0xF8u

// Display handoff from the camera hook to the display copy of the same frame.
// state: 0 = no camera frame since the last copy, 1 = ours equals native, 2 = ours differs
static int g_disp_state, g_disp_aim, g_disp_hold;
static float g_disp_eye[3], g_disp_tgt[3];
#if CRM_TELEMETRY
static float g_nat_eye[3], g_nat_tgt[3];      // native frame result in world space (for telemetry)
static float g_disp_dev[3];                   // last copy: state, native display vs native frame eye/target
static float g_va[3], g_vp[3];                // last copy: view yaw/pitch (deg) of native frame, P4R1 display, shown
#endif
static float g_raise_cleared;                 // last deferred raise turn cleared on an aim press (rad)
static uint32_t g_raise_count;
static uint32_t g_frame_starts;               // frame-start display copies, used for capture freshness

#if CRM_SPECIAL_VIEW
// Display-only special state, defined before the C6/C8 call boundary so a
// press-first frame can defer session initialization to the first legal
// crm_special_before boundary (player state is still 0x000 at the pad copy).
static struct crm_sv_snapshot g_shown_ray;
static struct crm_sv_identity g_shown_id;
static uint32_t g_shown_frame;
static int g_shown_valid;
static int g_sv_block, g_sv_was_held, g_sv_press_pending;
#if CRM_TELEMETRY
static int g_sv_log_phase;
#endif
#endif

// Native aim intent (diagnostic). P4R1's r8_view_identity is the
// authority while its supported gun session is alive; it can drop for a frame when the gun
// switches to a fire FCV, which used to end the aim camera and snap the picture back.
static uintptr_t g_owner, g_gun_ctl, g_weapon;
static uint32_t g_state4[4], g_held_now, g_held_prev, g_cam_mode;
static uint32_t g_native_aim, g_intent;
__attribute__((unused)) static uint32_t g_seed_count;
__attribute__((unused)) static uint32_t g_reseed_count;               // C7 post-zero reseeds
static float g_body, g_pos[3];
__attribute__((unused)) static int g_special_armed;                   // C6 special aim session
__attribute__((unused)) static uintptr_t g_special_owner, g_special_ctl;

#if CRM_TELEMETRY
static void view_angles(const float *e, const float *t, float *yaw, float *pitch)
{
    float dx = t[0] - e[0], dy = t[1] - e[1], dz = t[2] - e[2];
    *yaw = crm_atan2f(dx, dz) * 57.29578f;
    *pitch = crm_atan2f(dy, __builtin_sqrtf(dx * dx + dz * dz)) * 57.29578f;
}
#endif
// Knife-only phase-0 trampoline. Entered from subsdk0+0x34191c with aim_gate's original
// ABI (w0 mode, x1 main, x2 player). x17 is preserved; it branches back to the real
// phase_ok/fail path so every common gate check still runs. See patch_knife_phase0.py.
__attribute__((naked, used, noinline))
static void crm_phase0_bridge(void)
{
    __asm__ volatile(
        "str x17, [sp, #-16]!\n\t"
        "cmp w0, #2\n\t"
        "b.ne 1f\n\t"
        "ldrb w10, [x2, #0x117]\n\t"
        "cmp w10, #3\n\t"
        "b.hi 2f\n\t"
        "b 3f\n"
        "1:\n\t"
        "ldrb w10, [x2, #0x115]\n\t"
        "cmp w10, #0x0B\n\t"
        "b.ne 2f\n\t"
        "ldrb w10, [x2, #0x117]\n\t"
        "cmp w10, #4\n\t"
        "b.hi 2f\n"
        "3:\n\t"
        "movz x16, #0x1CC, lsl #16\n\t"
        "add x16, x1, x16\n\t"
        "movz x17, #0x34, lsl #16\n\t"
        "movk x17, #0x19BC\n\t"
        "add x16, x16, x17\n\t"
        "ldr x17, [sp], #16\n\t"
        "br x16\n"
        "2:\n\t"
        "movz x16, #0x1CC, lsl #16\n\t"
        "add x16, x1, x16\n\t"
        "movz x17, #0x34, lsl #16\n\t"
        "movk x17, #0x1AAC\n\t"
        "add x16, x16, x17\n\t"
        "ldr x17, [sp], #16\n\t"
        "br x16\n");
}

// C6 special call-boundary seed. 31BFD4 calls native 318F50 with x1=P. The wrapper
// captures the real pre-native camera view, runs the complete original 318F50 call,
// then seeds AIM_VERT/AIM_VERT2 and body/relative yaw once per aim session.
#if CRM_SPECIAL_POSE
static int g_special_pending;
static uint32_t g_probe_count, g_probe_isplayer;
static uintptr_t g_probe_receiver;
__attribute__((unused)) static uint32_t g_probe_raw[4];
static uintptr_t g_special_seed_owner, g_special_seed_ctl;
static float g_special_seed_pitch, g_special_seed_yaw;
#if CRM_C8_CONTROL
static int g_c8_pending;
static uintptr_t g_c8_wstate, g_c8_gun;
static float g_c8_control;
static volatile uint32_t g_c8_count;
#endif
#if CRM_C7_CLEAR
static int g_c7_pending, g_c7_site;   // site 1=grenade 31BFD4, 2=rifle 33448C
static uintptr_t g_c7_owner, g_c7_ctl;
static float g_c7_pitch;
#endif

#if CRM_C8_CONTROL
static int crm_c8_finite(float v)
{
    union { float f; uint32_t u; } x;
    x.f = v;
    return (x.u & 0x7F800000u) != 0x7F800000u;
}

static void crm_c8_cancel(void)
{
    g_c8_pending = 0;
    g_c8_wstate = 0;
    g_c8_gun = 0;
}

// Mirror the ordinary-gun r8_pose_init_seed. The object chain is:
//   P+0x938 -> wstate; wstate+0x38 -> heap gun; gun+0x3F8 -> P.
// The controller CODE function (main+1265A28, e.g. main+31B9F0) is checked
// separately by crm_special_ok; it is never this heap gun pointer.
// Return the same angle in both native units: weapon+0x28 is radians after
// gain/clamp; AIM_VERT is that value times 2/pi.
static int crm_c8_prepare(uintptr_t P, float tx, float ty, float tz,
                          float *aim_normalized)
{
    g_c8_pending = 0;
    g_c8_wstate = g_c8_gun = 0;
    if (!P || !g_main_ok || !aim_normalized)
        return 0;
    uintptr_t wstate = *(const volatile uintptr_t *)(P + WEAPON_STATE);
    if (!wstate || (wstate & 3u))
        return 0;
    uintptr_t gun = *(const volatile uintptr_t *)(wstate + WEAPON_OBJECT);
    if (!gun || (gun & 3u)
        || *(const volatile uintptr_t *)(gun + WEAPON_OWNER) != P)
        return 0;
    const volatile float *p = (const volatile float *)(P + 0xA4);
    float px = p[0], py = p[1], pz = p[2];
    float dx = tx - px, dz = tz - pz;
    float h = __builtin_sqrtf(dx * dx + dz * dz);
    if (!crm_c8_finite(px) || !crm_c8_finite(py) || !crm_c8_finite(pz)
        || !crm_c8_finite(tx) || !crm_c8_finite(ty) || !crm_c8_finite(tz)
        || px < -C8_COORD_LIMIT || px > C8_COORD_LIMIT
        || py < -C8_COORD_LIMIT || py > C8_COORD_LIMIT
        || pz < -C8_COORD_LIMIT || pz > C8_COORD_LIMIT
        || tx < -C8_COORD_LIMIT || tx > C8_COORD_LIMIT
        || ty < -C8_COORD_LIMIT || ty > C8_COORD_LIMIT
        || tz < -C8_COORD_LIMIT || tz > C8_COORD_LIMIT
        || !crm_c8_finite(h) || !(h >= 1.0f) || !(h <= C8_DIST_LIMIT))
        return 0;
    float angle = crm_atan2f(ty - (py + TORSO_HEIGHT), h);
    if (!crm_c8_finite(angle) || angle < -CONTROL_LIMIT || angle > CONTROL_LIMIT)
        return 0;
    float control = angle * CRM_AIM_CONTROL_GAIN;
    if (control > CONTROL_LIMIT)
        control = CONTROL_LIMIT;
    else if (control < -CONTROL_LIMIT)
        control = -CONTROL_LIMIT;
    if (!crm_c8_finite(control) || !crm_c8_finite(control * 0.63661977f))
        return 0;
    g_c8_wstate = wstate;
    g_c8_gun = gun;
    g_c8_control = control;
    *aim_normalized = control * 0.63661977f;
    g_c8_pending = 1;
    return 1;
}

static int crm_c8_apply(uintptr_t P)
{
    if (!g_c8_pending)
        return 0;
    if (!crm_c8_finite(g_c8_control)) {
        crm_c8_cancel();
        return 0;
    }
    uintptr_t wstate = *(const volatile uintptr_t *)(P + WEAPON_STATE);
    if (!wstate || wstate != g_c8_wstate) {
        crm_c8_cancel();
        return 0;
    }
    uintptr_t gun = *(const volatile uintptr_t *)(wstate + WEAPON_OBJECT);
    if (!gun || gun != g_c8_gun
        || *(const volatile uintptr_t *)(gun + WEAPON_OWNER) != P) {
        crm_c8_cancel();
        return 0;
    }
    *(volatile float *)(wstate + WEAPON_CONTROL) = g_c8_control;
    g_c8_count = g_c8_count + 1;
    g_c8_pending = 0;
    return 1;
}
#endif

// Always-running display/pad callback (main+25FB74) calls this every frame.
// It clears a scope session even when the camera callback is skipped in scope.
__attribute__((used, noinline))
static void crm_special_session_tick(void)
{
    if (!g_main_ok)
        return;
    uint64_t keys = *(const volatile uint64_t *)(g_main_base + 0x124EC50);
    uintptr_t gc = *(const volatile uintptr_t *)(g_main_base + GUN_CTL);
    uintptr_t owner = *(const volatile uintptr_t *)(g_main_base + 0x113B398);
    int special = gc == g_main_base + GUN_GRENADE || gc == g_main_base + GUN_RIFLE_A
               || gc == g_main_base + GUN_RIFLE_B;
    if (!(keys & 0x10) || !special
        || (owner && g_special_armed && owner != g_special_owner)) {
        g_special_armed = 0;
        g_special_pending = 0;
#if CRM_C8_CONTROL
        crm_c8_cancel();
#endif
#if CRM_C7_CLEAR
        g_c7_pending = 0;
#endif
    }
}

static int crm_special_ok(uintptr_t P, uintptr_t *gc_out)
{
    if (!P || !g_main_ok)
        return 0;
    uintptr_t gc = *(const volatile uintptr_t *)(g_main_base + GUN_CTL);
    *gc_out = gc;
    if (gc != g_main_base + GUN_GRENADE && gc != g_main_base + GUN_RIFLE_A
        && gc != g_main_base + GUN_RIFLE_B)
        return 0;
    if (*(const volatile uint8_t *)(P + 0x115) != 6)
        return 0;
    if (!(*(const volatile uint64_t *)(g_main_base + 0x124EC50) & 0x10))
        return 0;
    if (*(const volatile uintptr_t *)(g_main_base + 0x113B398) != P)
        return 0;
    return 1;
}

#if CRM_SPECIAL_VIEW
static void crm_special_seed_fail(void)
{
    g_special_pending = 0;
#if CRM_C8_CONTROL
    crm_c8_cancel();
#endif
#if CRM_C7_CLEAR
    g_c7_pending = 0;
#endif
}
#endif

#if CRM_SPECIAL_VIEW
static int crm_sv_identity_ok(uintptr_t P, uintptr_t G, uintptr_t gc,
                              struct crm_sv_identity *id);
static int crm_sv_begin_from_shown(uintptr_t P, uintptr_t G, uintptr_t gc, int held);
#endif

__attribute__((used, noinline))
static void crm_special_before(uintptr_t P)
{
    uintptr_t gc;
    g_probe_count++;
    g_probe_receiver = P;
    g_probe_isplayer = (P && g_main_ok
                        && *(const volatile uintptr_t *)(g_main_base + 0x113B398) == P);
    if (!crm_special_ok(P, &gc)) {
        g_special_pending = 0;
        g_special_armed = 0;   // release/controller change even if camera callback is absent
#if CRM_C8_CONTROL
        crm_c8_cancel();
#endif
#if CRM_C7_CLEAR
        g_c7_pending = 0;
#endif
        return;
    }
    if (g_special_armed && (g_special_owner != P || g_special_ctl != gc)) {
        g_special_armed = 0;
        g_special_pending = 0;
    }
    if (g_special_armed) {
        g_special_pending = 0;
#if CRM_C8_CONTROL
        crm_c8_cancel();
#endif
        return;
    }
    uintptr_t G = *(const volatile uintptr_t *)(g_main_base + 0xB1AE08);
    if (!G) {
        g_special_pending = 0;
#if CRM_C8_CONTROL
        crm_c8_cancel();
#endif
        return;
    }
    #if CRM_SPECIAL_VIEW
    // At the pad copy of the press frame the player may still be 0x000; the
    // state becomes 0x600 later.  This is the first legal boundary where the
    // deferred press can start from the already-recorded prepress shown ray.
    if (!crm_sv_active()) {
        if (!g_sv_press_pending || !crm_sv_begin_from_shown(P, G, gc, 1)) {
            crm_special_seed_fail();
            return;
        }
        g_sv_press_pending = 0;
    }
    struct crm_sv_identity sv_id;
    if (!crm_sv_identity_ok(P, G, gc, &sv_id)) {
        crm_special_seed_fail();
        return;
    }
    const volatile float *pp = (const volatile float *)(P + 0xA4);
    float player[3] = {pp[0], pp[1], pp[2]};
    float shown_yaw, seed_target[3];
    if (!crm_sv_seed_for_body(&sv_id, player,
                              (cam_ray_fn)(g_main_base + RAY_OFFSET),
                              &shown_yaw, seed_target)) {
        crm_special_seed_fail();
        return;
    }
    g_special_seed_yaw = shown_yaw;
    g_special_seed_owner = P;
    g_special_seed_ctl = gc;
#if CRM_C8_CONTROL
    // One seed, two units, from the prepress selected world target.  The live
    // wstate/gun/owner chain is revalidated after the native call in apply.
    if (!crm_c8_prepare(P, seed_target[0], seed_target[1], seed_target[2],
                        &g_special_seed_pitch)) {
        crm_special_seed_fail();
        return;
    }
#else
    g_special_seed_pitch = crm_sv_report()->cap_shown_pitch * (0.63661977f / 57.29578f);
#endif
    g_special_pending = 1;
#if CRM_TELEMETRY
    {
        const struct crm_sv_report *sr = crm_sv_report();
        char b[256];
        size_t i = put_str(b, 0, "[CRM] sv seed e=");
        i = put_dec(b, i, (int32_t)sr->epoch);
        i = put_str(b, i, " f=");
        i = put_dec(b, i, (int32_t)g_frame_starts);
        float yv[3] = {shown_yaw, 0.0f, 0.0f};
        i = put_vec(b, i, " y=", yv);
        i = put_vec(b, i, " t=", seed_target);
        i = put_str(b, i, " rr=");
        i = put_hex(b, i, (uint64_t)sr->ray_result);
        out(b, i);
    }
#endif
#else
    const float *e = (const float *)(G + 0x14C), *t = (const float *)(G + 0x158);
    float dx = t[0] - e[0], dy = t[1] - e[1], dz = t[2] - e[2];
    float h = __builtin_sqrtf(dx * dx + dz * dz);
    if (!(dx == dx && dy == dy && dz == dz) || h < 1.0f) {
        g_special_pending = 0;
#if CRM_C8_CONTROL
        crm_c8_cancel();
#endif
        return;
    }
    // Native AIM_VERT is normalized by r8_norm_scale = 2/pi (0x3f22f983),
    // not radians. P+0xB4/0x524 remain radians.
    g_special_seed_yaw = crm_atan2f(dx, dz);
    g_special_seed_owner = P;
    g_special_seed_ctl = gc;
#if CRM_C8_CONTROL
    (void)dy;   // C8 uses target-torso geometry, not the pre-entry view pitch
    // One seed, two units: the native control accumulator gets radians, AIM
    // gets the same angle times 2/pi. If the live wstate/gun/owner chain is
    // invalid, do not publish a mismatched C6 AIM seed either.
    if (!crm_c8_prepare(P, t[0], t[1], t[2], &g_special_seed_pitch)) {
        g_special_pending = 0;
#if CRM_C7_CLEAR
        g_c7_pending = 0;
#endif
        return;
    }
#else
    g_special_seed_pitch = crm_atan2f(dy, h) * 0.63661977f;
#endif
    g_special_pending = 1;
#endif
}

__attribute__((used, noinline))
static void crm_special_after(uintptr_t P, uintptr_t lr)
{
    uintptr_t gc;
    if (!g_special_pending || !crm_special_ok(P, &gc)
        || gc != g_special_seed_ctl || P != g_special_seed_owner) {
        g_special_pending = 0;
#if CRM_C8_CONTROL
        crm_c8_cancel();
#endif
#if CRM_C7_CLEAR
        g_c7_pending = 0;
#endif
        return;
    }
#if CRM_C8_CONTROL
    // Validate the same wstate/gun/owner chain after the complete native 318F50
    // call. A miss publishes neither the native control nor an AIM seed, and it
    // must not leave a stale special/C7 pending token behind.
    if (!crm_c8_apply(P)) {
        g_special_pending = 0;
#if CRM_C7_CLEAR
        g_c7_pending = 0;
#endif
        return;
    }
#endif
    *(volatile float *)(g_main_base + AIM_VERT) = g_special_seed_pitch;
    *(volatile float *)(g_main_base + AIM_VERT + 4) = g_special_seed_pitch;
    *(volatile float *)(g_main_base + AIM_VERT2) = g_special_seed_pitch;
    *(volatile float *)(P + BODY_YAW) = g_special_seed_yaw;
    *(volatile float *)(P + AIM_REL_YAW) = 0.0f;
    g_special_armed = 1;
    g_special_owner = P;
    g_special_ctl = gc;
    g_special_pending = 0;
    g_seed_count++;
#if CRM_C7_CLEAR
    g_c7_pending = 0;
    g_c7_site = 0;
    if (lr == g_main_base + 0x31BFD8u) {
        g_c7_pending = 1;
        g_c7_site = 1;
    } else if (lr == g_main_base + 0x334490u) {
        g_c7_pending = 1;
        g_c7_site = 2;
    }
    if (g_c7_pending) {
        g_c7_owner = P;
        g_c7_ctl = gc;
        g_c7_pitch = g_special_seed_pitch;
    }
#endif
}

#if CRM_C7_CLEAR
// Called by the C7 save-all trampoline at the confirmed clear store, before the
// original store executes. Return 1 means the seed was restored and the original
// clear must be skipped; return 0 means the trampoline must execute it exactly.
__attribute__((used, noinline))
uintptr_t crm_c7_resume(uintptr_t offset)
{
    return g_main_base + offset;
}

uintptr_t crm_c7_clear(uintptr_t ptr, uintptr_t site)
{
    uintptr_t gc;
#if CRM_V11_GYRO
    if (g_main_ok && site == 1 && ptr == g_main_base+AIM_VERT) {
        uintptr_t p = *(const uintptr_t *)(g_main_base+0x113b398);
        float pitch;
        if (crm_take_throw_pitch(g_main_base, p, &pitch)) {
            // C8 may also have captured a different point during the same
            // frame. The player-facing draw is owned by the shoulder camera.
            uintptr_t ws = *(const uintptr_t *)(p+WEAPON_STATE);
            *(float *)(ws+WEAPON_CONTROL) = pitch * 1.57079633f;
            *(float *)ptr = *(float *)(ptr+4) = pitch;
            g_c7_pending = 0;
            return 1;
        }
    }
#endif
    if (!g_c7_pending || !g_main_ok)
        return 0;
    if ((g_c7_site != 1 && g_c7_site != 2) || site != (uintptr_t)g_c7_site
        || !crm_special_ok(g_c7_owner, &gc) || gc != g_c7_ctl
        || ptr != g_main_base + AIM_VERT) {
        g_c7_pending = 0;
        return 0;
    }
    *(volatile float *)ptr = g_c7_pitch;
    *(volatile float *)(ptr + 4) = g_c7_pitch;
    g_c7_pending = 0;   // only the post-clear token; armed remains the held-session one-shot
    return 1;
}
#endif

// CALL-boundary wrapper. It uses a per-call stack frame, saves x0..x8/d0..d3/x30,
// and copies the caller's 32-byte stack-argument window to the native call SP.
// It always calls native 318F50, even when hook initialization failed; seed
// helpers fail closed on their own.
__attribute__((naked, used, noinline))
static uintptr_t crm_special_318f50(void)
{
    __asm__ volatile(
        // Per-call frame. Copy the caller's stack-argument window (32 bytes) to the
        // native call SP; save x0..x8, x30, d0..d3 and the P/result slots.
        "sub sp, sp, #0x100\n\t"
        "ldp x9, x10, [sp, #0x100]\n\t"
        "ldp x11, x12, [sp, #0x110]\n\t"
        "stp x9, x10, [sp, #0x00]\n\t"
        "stp x11, x12, [sp, #0x10]\n\t"
        "stp x0, x1, [sp, #0x20]\n\t"
        "stp x2, x3, [sp, #0x30]\n\t"
        "stp x4, x5, [sp, #0x40]\n\t"
        "stp x6, x7, [sp, #0x50]\n\t"
        "stp x8, x30, [sp, #0x60]\n\t"
        "stp d0, d1, [sp, #0x70]\n\t"
        "stp d2, d3, [sp, #0x80]\n\t"
        "str x1, [sp, #0x90]\n\t"
        "mov x0, x1\n\t"
        "bl crm_special_before\n\t"
        "ldp x0, x1, [sp, #0x20]\n\t"
        "ldp x2, x3, [sp, #0x30]\n\t"
        "ldp x4, x5, [sp, #0x40]\n\t"
        "ldp x6, x7, [sp, #0x50]\n\t"
        "ldr x8, [sp, #0x60]\n\t"
        "ldr x30, [sp, #0x68]\n\t"
        "ldp d0, d1, [sp, #0x70]\n\t"
        "ldp d2, d3, [sp, #0x80]\n\t"
        "adrp x16, g_main_base\n\t"
        "ldr x16, [x16, #:lo12:g_main_base]\n\t"
        "movz x17, #0x31, lsl #16\n\t"
        "movk x17, #0x8F50\n\t"
        "add x16, x16, x17\n\t"
        "blr x16\n\t"
        "str x0, [sp, #0x98]\n\t"
        "ldr x0, [sp, #0x90]\n\t"
        "ldr x1, [sp, #0x68]\n\t"
        "bl crm_special_after\n\t"
        "ldr x0, [sp, #0x98]\n\t"
        "ldr x30, [sp, #0x68]\n\t"
        "add sp, sp, #0x100\n\t"
        "ret\n");
}

#endif /* CRM_SPECIAL_POSE */

#if CRM_SPECIAL_VIEW
// Display-only special-weapon aim session.  It is deliberately independent of
// the ordinary R8/P4R1 optical chain and of camera_r5_classify: no shared
// action gate is widened and no player/weapon/camera control field is written.

static int crm_sv_finite(float v)
{
    union { float f; uint32_t u; } x;
    x.f = v;
    return (x.u & 0x7F800000u) != 0x7F800000u;
}

static int crm_sv_kind(uintptr_t gc)
{
    if (!g_main_ok)
        return CRM_SV_KIND_NONE;
    if (gc == g_main_base + GUN_GRENADE)
        return CRM_SV_KIND_GRENADE;
    if (gc == g_main_base + GUN_RIFLE_A)
        return CRM_SV_KIND_RIFLE_A;
    if (gc == g_main_base + GUN_RIFLE_B)
        return CRM_SV_KIND_RIFLE_B;
    return CRM_SV_KIND_NONE;
}

// Narrow equivalent of the safety prerequisites in the CURRENT patched
// camera_r5_classify (crm-p4-r1/camera-transition-wrappers.S:6-165) and
// r8_view_identity (crm-p4-r1/aim-view.S:348-394).  It is a separate special
// whitelist; the shared classifier is never called with a widened gun set.
//
// The two identities stay distinct: wstate is P+0x938, gun is wstate+0x38,
// and ctl is the controller CODE function at main+0x1265A28.  The heap gun is
// never substituted for the controller code.
static int crm_sv_scene_ok(uintptr_t P)
{
    // P+0x668 is an extra scene pointer, not the room token.  Only when it is
    // non-zero does r8_view_identity require main+B25DA0 -> ptr -> ptr and
    // bit5 of ptr+3 clear.
    uintptr_t scene = *(const volatile uintptr_t *)(P + 0x668);
    if (!scene)
        return 1;
    uintptr_t p = *(const volatile uintptr_t *)(g_main_base + 0xB25DA0u);
    if (!p)
        return 0;
    p = *(const volatile uintptr_t *)p;
    if (!p)
        return 0;
    return (*(const volatile uint8_t *)(p + 3) & 0x20u) == 0;
}

static int crm_sv_identity_fill(uintptr_t P, uintptr_t G, uintptr_t gc,
                                struct crm_sv_identity *id)
{
    if (!id)
        return 0;
    memset(id, 0, sizeof *id);
    if (!P || !G || !g_main_ok)
        return 0;
    if (*(const volatile uint8_t *)(G + 0x28) != 3)
        return 0;                                  // normal-loop camera only
    if (*(const volatile uint32_t *)(P + 0x544) & 2u)
        return 0;                                  // owner/event flag
    uint32_t w9 = crm_field_status0((const uint8_t *)G);
    uint32_t w10 = *(const volatile uint32_t *)(G + 0x5094);
    uint32_t w13 = *(const volatile uint32_t *)(G + 0x5098);
    uint32_t w14 = *(const volatile uint32_t *)(G + 0x509Cu);
    if (w9 & 0x14108060u)
        return 0;
    if (w10 & 0x0064A000u)
        return 0;
    if (w13 & 0x40008000u)
        return 0;
    if (w14 & 0x00000800u)
        return 0;
    // The original assembly overwrites w14 with G+0x1A8 after the mask tests.
    // bit31/bit28 are G+0x1A8, never G+0x509C (which only contributes bit11).
    uint32_t scene_flags = *(const volatile uint32_t *)(G + 0x1A8u);
    if (scene_flags & 0x80000000u)                 // event/snapshot
        return 0;
    if (scene_flags & 0x10000000u)                 // chase soft bit28
        return 0;
    if (w9 & 0x00001000u)                          // chase soft bit12
        return 0;
    if (w9 & 0x00040000u)                          // soft bit18
        return 0;
    if (w10 & 0x00000002u)                         // soft bit1
        return 0;
    uintptr_t wstate = *(const volatile uintptr_t *)(P + WEAPON_STATE);
    if (!wstate || (wstate & 3u))
        return 0;
    uintptr_t gun = *(const volatile uintptr_t *)(wstate + WEAPON_OBJECT);
    if (!gun || (gun & 3u)
        || *(const volatile uintptr_t *)(gun + WEAPON_OWNER) != P)
        return 0;
    int kind = crm_sv_kind(gc);
    if (!kind)
        return 0;
    if (!crm_sv_scene_ok(P))
        return 0;
    id->owner = P;
    id->wstate = wstate;
    id->gun = gun;
    id->ctl = gc;
    id->scene = *(const volatile uintptr_t *)(P + 0x668);
    id->room = *(const volatile uint32_t *)(G + 0x5020);       // packed room token
    id->generation = *(const volatile uint32_t *)(g_main_base + 0xB2CC4Cu); // NOT B2C4C
    id->input_epoch = *(const volatile uint32_t *)(g_main_base + INPUT_EPOCH);
    id->kind = kind;
    return 1;
}

// Full held-aim eligibility for the current press.  The fill covers the
// scene/room/weapon prerequisites; this adds the held key, full state word and
// the grenade/rifle phase range.  Unknown phases suspend the display bias.
static int crm_sv_identity_ok(uintptr_t P, uintptr_t G, uintptr_t gc,
                              struct crm_sv_identity *id)
{
    if (!crm_sv_identity_fill(P, G, gc, id))
        return 0;
    if (!(*(const volatile uint64_t *)(g_main_base + HELD_NOW) & 0x10))
        return 0;
    uint16_t st = (uint16_t)(*(const volatile uint8_t *)(P + 0x114)
                            | (*(const volatile uint8_t *)(P + 0x115) << 8));
    if (st != 0x600)
        return 0;
    uint8_t phase = *(const volatile uint8_t *)(P + 0x116);
    uint8_t sub = *(const volatile uint8_t *)(P + 0x117);
    if (phase > 2 || sub > 4)
        return 0;
    if (phase == 2 && sub > 2)
        return 0;
    return 1;
}

// A prepress ray is only usable by the same player, wstate/gun/controller,
// room token and reset generation.  A one-frame reuse across a room reset is
// therefore rejected, not silently inherited.
static int crm_sv_shown_matches(const struct crm_sv_identity *id)
{
    return id
        && g_shown_id.owner == id->owner
        && g_shown_id.wstate == id->wstate
        && g_shown_id.gun == id->gun
        && g_shown_id.ctl == id->ctl
        && g_shown_id.scene == id->scene
        && g_shown_id.room == id->room
        && g_shown_id.generation == id->generation
        && g_shown_id.kind == id->kind;
}

static int crm_sv_read_snapshot(uintptr_t G, struct crm_sv_snapshot *s)
{
    if (!G || !s)
        return 0;
    const volatile float *e = (const volatile float *)(G + 0x14C);
    const volatile float *t = (const volatile float *)(G + 0x158);
    for (int k = 0; k < 3; k++) {
        s->eye[k] = e[k];
        s->tgt[k] = t[k];
    }
    for (int k = 0; k < 3; k++)
        if (!crm_sv_finite(s->eye[k]) || !crm_sv_finite(s->tgt[k]))
            return 0;
    return 1;
}

// Real right stick for the special anchor.  P4R1's own aim anchor decides manual
// camera input with `bl right_camera_vector` (aim-view.S): the mapped physical
// pair after the SDK poll, with the native radial dead zone (8/63), shared by the
// free-look camera.  That helper is installed in main by the P4R1 main patch, so
// this module calls the shipped code instead of re-reading the PAD, re-mapping the
// layout or re-implementing the dead zone.
//
// Addresses are the ones the current product actually carries (verified on the
// patched base this module ships with): entry main+0x2B5A68 (the DS4-authored
// gate wrapper around the shared response, main+0x2B5A6C is its inner tail, not a
// callable entry), data pointers main+B25DD0 (layout int) and main+B25DA8 (PAD).
// The two entry words below are the build fingerprint: if main does not carry
// exactly them, the helper is treated as unavailable and the anchor keeps its
// other exits.  The helper returns w0=1 only outside the dead zone and also fills
// s0/s1 (unused here); it dereferences both pointers, so they are validated
// (non-null, word aligned) before the call.
#define RIGHT_CAMERA_ENTRY  0x2B5A68u
#define RIGHT_CAMERA_WORD0  0x17F5322Bu
#define RIGHT_CAMERA_WORD1  0x14000046u
#define RIGHT_LAYOUT_PTR    0xB25DD0u
#define RIGHT_PAD_PTR       0xB25DA8u

typedef int (*sv_right_stick_fn)(void);

static sv_right_stick_fn crm_sv_right_stick_fn(void)
{
    static int resolved;                 // 0 unknown, 1 usable, -1 not this build
    static sv_right_stick_fn fn;
    if (resolved)
        return resolved > 0 ? fn : 0;
    resolved = -1;
    if (!g_main_ok)
        return 0;
    const volatile uint32_t *w =
        (const volatile uint32_t *)(g_main_base + RIGHT_CAMERA_ENTRY);
    if (w[0] != RIGHT_CAMERA_WORD0 || w[1] != RIGHT_CAMERA_WORD1)
        return 0;
    fn = (sv_right_stick_fn)(g_main_base + RIGHT_CAMERA_ENTRY);
    resolved = 1;
    return fn;
}

static sv_right_stick_fn valid_right_stick_reader(void)
{
    sv_right_stick_fn fn = crm_sv_right_stick_fn();
    if (!fn)
        return 0;
    uintptr_t layout = *(const volatile uintptr_t *)(g_main_base + RIGHT_LAYOUT_PTR);
    uintptr_t pad = *(const volatile uintptr_t *)(g_main_base + RIGHT_PAD_PTR);
    if (!layout || (layout & 3u) || !pad || (pad & 3u))
        return 0;                        // no valid mapping for the helper to read
    return fn;
}

static int crm_sv_right_stick(void)
{
    sv_right_stick_fn fn = valid_right_stick_reader();
    return fn && fn();
}

#if CRM_TELEMETRY
static void crm_sv_log_begin(int ok);
#endif

// Start the deferred press from the already-recorded prepress shown ray.  G is
// only used for identity/report at this boundary; the aim target and body yaw
// always come from g_shown_ray.  held=1 additionally requires the full held
// state/phase gate; held=0 is the unheld record-time fill.
static int crm_sv_begin_from_shown(uintptr_t P, uintptr_t G, uintptr_t gc, int held)
{
    struct crm_sv_identity id;
    int ok = held ? crm_sv_identity_ok(P, G, gc, &id)
                  : crm_sv_identity_fill(P, G, gc, &id);
    if (!ok || !g_shown_valid)
        return 0;
    if (g_frame_starts - g_shown_frame > 1)
        return 0;
    if (!crm_sv_shown_matches(&id))
        return 0;
    struct crm_sv_snapshot gsnap;
    if (!crm_sv_read_snapshot(G, &gsnap))
        return 0;
    const volatile float *pp = (const volatile float *)(P + 0xA4);
    float player[3] = {pp[0], pp[1], pp[2]};
    float control = *(const volatile float *)(id.wstate + WEAPON_CONTROL);
    int began = crm_sv_begin(&id, &g_shown_ray, &gsnap, player, control, g_frame_starts);
#if CRM_TELEMETRY
    if (began)
        g_sv_log_phase = CRM_SV_ANCHOR;
    crm_sv_log_begin(began);
#endif
    return began;
}

// Remember what the display really produced on the last normal frame.  This is
// the pre-press ray used by a new special session, not the post-press G.
static void crm_record_shown(const float *eye, const float *tgt)
{
    if (crm_sv_active())
        return;                                  // never overwrite with our own aim view
    if (!eye || !tgt || !g_main_ok)
        return;
    float d[3] = {tgt[0] - eye[0], tgt[1] - eye[1], tgt[2] - eye[2]};
    float len = __builtin_sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (!crm_sv_finite(eye[0]) || !crm_sv_finite(eye[1]) || !crm_sv_finite(eye[2])
        || !crm_sv_finite(tgt[0]) || !crm_sv_finite(tgt[1]) || !crm_sv_finite(tgt[2])
        || !crm_sv_finite(len) || !(len >= 1.0f) || !(len <= 1.0e8f)) {
        g_shown_valid = 0;
        return;
    }
    uint64_t keys = *(const volatile uint64_t *)(g_main_base + HELD_NOW);
    if (keys & 0x10) {
        g_shown_valid = 0;                       // another aim mode owns this ray
        return;
    }
    uint8_t mode = *(const volatile uint8_t *)(g_main_base + CAM_MODE);
    if (mode != AIM_MODE_CHASE) {
        g_shown_valid = 0;
        return;
    }
    uintptr_t P = *(const volatile uintptr_t *)(g_main_base + 0x113B398);
    uintptr_t G = *(const volatile uintptr_t *)(g_main_base + G_PTR);
    uintptr_t gc = *(const volatile uintptr_t *)(g_main_base + GUN_CTL);
    struct crm_sv_identity id;
    if (!crm_sv_identity_fill(P, G, gc, &id)) {
        g_shown_valid = 0;
        return;
    }
    for (int k = 0; k < 3; k++) {
        g_shown_ray.eye[k] = eye[k];
        g_shown_ray.tgt[k] = tgt[k];
    }
    g_shown_id = id;
    g_shown_frame = g_frame_starts;
    g_shown_valid = 1;
}

#if CRM_TELEMETRY
static void crm_sv_log_begin(int ok)
{
    const struct crm_sv_report *r = crm_sv_report();
    char b[320];
    size_t i = put_str(b, 0, "[CRM] sv begin ");
    i = put_str(b, i, ok ? "ok" : "FAIL");
    i = put_str(b, i, " e=");
    i = put_dec(b, i, (int32_t)r->epoch);
    i = put_str(b, i, " f=");
    i = put_dec(b, i, (int32_t)g_frame_starts);
    i = put_str(b, i, " ip=");
    i = put_dec(b, i, (int32_t)(*(const volatile uint32_t *)(g_main_base + INPUT_EPOCH)));
    i = put_str(b, i, " k=");
    i = put_dec(b, i, r->kind);
    float cap[3] = {0.0f, 0.0f, 0.0f};
    cap[0] = r->cap_g_yaw;
    cap[1] = r->cap_g_pitch;
    i = put_vec(b, i, " g=", cap);
    cap[0] = r->cap_shown_yaw;
    cap[1] = r->cap_shown_pitch;
    i = put_vec(b, i, " s=", cap);
    i = put_vec(b, i, " t=", r->target);
    i = put_str(b, i, " hit=");
    i = put_dec(b, i, (int32_t)r->hit_kind);
    i = put_str(b, i, " id=");
    i = put_hex(b, i, (uint64_t)r->epoch);
    out(b, i);
}

static void crm_sv_log_transition(void)
{
    const struct crm_sv_report *r = crm_sv_report();
    if (r->phase == g_sv_log_phase)
        return;
    g_sv_log_phase = r->phase;
    char b[256];
    size_t i = put_str(b, 0, "[CRM] sv ph=");
    i = put_dec(b, i, r->phase);
    i = put_str(b, i, " e=");
    i = put_dec(b, i, (int32_t)r->epoch);
    i = put_str(b, i, " f=");
    i = put_dec(b, i, (int32_t)r->frames);
    i = put_str(b, i, " r=");
    i = put_dec(b, i, (int32_t)r->clear_reason);
    float n[3] = {r->nat_yaw * 57.29578f, r->nat_pitch * 57.29578f, 0.0f};
    float o[3] = {r->off_yaw * 57.29578f, r->off_pitch * 57.29578f, 0.0f};
    float u[3] = {r->out_yaw * 57.29578f, r->out_pitch * 57.29578f, 0.0f};
    i = put_vec(b, i, " n=", n);
    i = put_vec(b, i, " o=", o);
    i = put_vec(b, i, " u=", u);
    out(b, i);
}
#endif

// Always-running pad/display lifetime.  It is called from the display copy so
// release and scope are handled even when the camera callback is skipped.
static void crm_special_view_tick(void)
{
    if (!g_main_ok)
        return;
    uint64_t keys = *(const volatile uint64_t *)(g_main_base + HELD_NOW);
    uintptr_t P = *(const volatile uintptr_t *)(g_main_base + 0x113B398);
    uintptr_t G = *(const volatile uintptr_t *)(g_main_base + G_PTR);
    uintptr_t gc = *(const volatile uintptr_t *)(g_main_base + GUN_CTL);
    uint8_t mode = *(const volatile uint8_t *)(g_main_base + CAM_MODE);
    int held = (keys & 0x10) != 0;
    int scope = mode == AIM_MODE_SCOPE;
    int chase = mode == AIM_MODE_CHASE;
    struct crm_sv_identity id;
    int id_ok = crm_sv_identity_ok(P, G, gc, &id);

    if (!held) {
        g_sv_block = 0;
        g_sv_was_held = 0;
        g_sv_press_pending = 0;
    }

    if (crm_sv_active()) {
        int eligible = held && id_ok && (chase || scope);
        if (!eligible) {
            crm_sv_cancel(8);                    // release / controller / state / scene change
        } else {
            (void)crm_sv_tick(&id, scope, g_frame_starts);
        }
#if CRM_TELEMETRY
        crm_sv_log_transition();
#endif
        return;
    }

    // Deferred press: the pad copy can see HELD_NOW before the state becomes
    // 0x600.  Start only from the stored prepress shown ray at the first legal
    // boundary where the full held identity is valid.
    if (g_sv_press_pending && id_ok) {
        if (scope) {
            g_sv_press_pending = 0;
            g_sv_block = 1;
        } else if (crm_sv_begin_from_shown(P, G, gc, 1)) {
            g_sv_press_pending = 0;
        } else {
            g_sv_press_pending = 0;
            g_sv_block = 1;
            crm_sv_cancel(10);
        }
        if (crm_sv_active())
            return;
    }

    if (!held)
        return;
    // A press that starts in scope (or a failed capture) is closed for this
    // whole hold; exiting scope must not adopt a post-press ray.
    if (scope) {
        g_sv_block = 1;
        g_sv_was_held = 1;
        g_sv_press_pending = 0;
        return;
    }
    if (!chase || g_sv_block || g_sv_was_held)
        return;

    g_sv_was_held = 1;
    struct crm_sv_identity fid;
    int fok = crm_sv_identity_fill(P, G, gc, &fid);
    if (!fok || !g_shown_valid || g_frame_starts - g_shown_frame > 1
        || !crm_sv_shown_matches(&fid)) {
        g_sv_block = 1;                           // no legal prepress capture
        return;
    }
    g_sv_press_pending = 1;
    if (id_ok && crm_sv_begin_from_shown(P, G, gc, 1))
        g_sv_press_pending = 0;
#if CRM_TELEMETRY
    crm_sv_log_transition();
#endif
}
#endif /* CRM_SPECIAL_VIEW */

#if !CRM_SPECIAL_VIEW
static void crm_record_shown(const float *eye, const float *tgt)
{
    (void)eye;
    (void)tgt;
}
#endif

static uint32_t g_disp_count, g_disp_set;     // copies so far; copy count when the state was set

#if CRM_TELEMETRY
static void xf3(const float *m, const float *l, float *w)
{
    for (int r = 0; r < 3; r++)
        w[r] = m[r * 4] * l[0] + m[r * 4 + 1] * l[1] + m[r * 4 + 2] * l[2] + m[r * 4 + 3];
}
#endif

static float dist3(const float *a, const float *b)
{
    float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return __builtin_sqrtf(x * x + y * y + z * z);
}

// The renderer uses G's Eye/Target (+0x14C/+0x158, i.e. CAMERA +0xA4/+0xB0) as well as its matrix,
// so the display copy gets our Eye/Target too. The game and P4R1 read them back in the next
// frame's logic (P4R1 grabs them for its aim exit in the weapon dispatch, before the camera
// update): the native values go back at the start of the next frame's input update (pad copy at
// main+25FB70), and again at our camera hook as a fallback, keeping any shake offset added since.
static uint8_t *g_restore_cam;                // G+0xA8 holding our Eye/Target, or 0
static float g_restore_nat[6], g_restore_ours[6];

static void restore_native(void)
{
    uint8_t *cam = g_restore_cam;
    if (!cam)
        return;
    g_restore_cam = 0;
    float *et = (float *)(cam + 0xA4);                // Eye xyz, Target xyz (contiguous)
    float now[6];
    for (int k = 0; k < 6; k++)
        now[k] = et[k];
    float de = dist3(now, g_restore_ours), dt = dist3(now + 3, g_restore_ours + 3);
    if (!(de < 300.0f && dt < 300.0f))                // something else owns G now (event camera)
        return;
    for (int k = 0; k < 6; k++)
        et[k] = g_restore_nat[k] + (now[k] - g_restore_ours[k]);
}

// Called from crm_hook_display after one of main's hooked memcpy calls (ret = its return address):
// main+25FB74: the pad state copy at the start of each frame's input update, before any player
//   logic (P4R1 grabs G's Eye/Target there for its aim exit): put the native values back;
// main+FE24: the per-frame CAMERA copy into G (dst = G+0xA8), the last one of the frame;
// main+120A0: the same copy in one camera mode, earlier in the frame.

#if CRM_V11_GYRO
int crm_hit_return_view(uintptr_t main, float *eye, float *target, int (*manual)(void));
int crm_knife_draw_view(uintptr_t main, float *eye, float *target);
int crm_knife_sheath_view(uintptr_t main, float *eye, float *target);
int crm_gun_return_view(uintptr_t main, float *eye, float *target,
                        const float *native_eye, const float *native_target, int (*manual)(void));
#endif

/* CameraMain may copy an enemy camera immediately after the regular field
 * camera. Only a damage view published by the first copy owns that second
 * destination, and only for the same frame. Movies retain the native source. */
#if CRM_V11_GYRO
static uint8_t *damage_copy;
#endif
static int publish_camera_pose(uintptr_t main_base, uint8_t *dst,
                               const float *eye, const float *tgt, float roll)
{
    uint8_t tmp[0x100] __attribute__((aligned(16)));
    memcpy(tmp, dst, CAMERA_SIZE);
    memcpy(tmp + 0xA4, eye, 12);
    memcpy(tmp + 0xB0, tgt, 12);
    *(float *)(tmp + 0xbc) = roll;
    ((void (*)(uint8_t *))(main_base + VIEW_FN))(tmp);
#if CRM_V11_GYRO
    // A failed display-only solve must not replace the native camera or seed another blend.
    if (!crm_camera_renderable(tmp) || !crm_camera_renderable(dst))
        return 0;
#endif
    crm_camera_shown(eye, tgt);                       // blends go on from what is really shown
#if CRM_TELEMETRY
    view_angles(eye, tgt, &g_va[2], &g_vp[2]);
#endif
    for (int k = 0; k < 6; k++)
        g_restore_nat[k] = ((const float *)(dst + 0xA4))[k];
    memcpy(dst, tmp, 0x30);                           // view matrix rows (translation = our eye)
    memcpy(dst + 0xA4, tmp + 0xA4, 24);               // Eye, Target
    memcpy(dst + 0xC4, tmp + 0xC4, 0x24);             // view basis
    for (int k = 0; k < 6; k++)
        g_restore_ours[k] = ((const float *)(dst + 0xA4))[k];
    g_restore_cam = dst;
    crm_record_shown(eye, tgt);
    return 1;
}

void crm_display_hook(uint8_t *dst, const uint8_t *src, size_t n, uintptr_t ret)
{
    uintptr_t main_base = g_main_base;
#if CRM_V11_GYRO
    if (ret - main_base == 0xfe40) {
        if (dst == damage_copy && dst == g_restore_cam && n == CAMERA_SIZE)
            publish_camera_pose(main_base, dst, g_restore_ours, g_restore_ours + 3,
                                *(const float *)(dst + 0xbc));
        damage_copy = 0;
        return;
    }
    if ((ret & 0xfff) == 0xb74 || (ret & 0xfff) == 0xe24)
        damage_copy = 0;
    int hit_adjusted = 0;
#endif
    int frame_start = (ret & 0xFFF) == 0xB74;
    if (frame_start) {
        g_frame_starts++;
#if CRM_V11_GYRO
        if (g_main_ok)
            crm_remember_aim_entry(main_base);
#endif
        restore_native();
    }
#if CRM_SPECIAL_POSE
    crm_special_session_tick();   // always-running pad/display path
#endif
#if CRM_SPECIAL_VIEW
    crm_special_view_tick();      // independent display-only special lifetime
#endif
    if (frame_start)
        return;
    if (n != CAMERA_SIZE || !g_main_ok)
        return;
    int last = (ret & 0xFFF) == 0xE24;
    int state = g_disp_state;
#if CRM_V11_GYRO
    const void *display_game = *(const void *const *)(main_base + G_PTR);
    if (!crm_campaign(display_game) || !crm_player_controls_available(display_game))
        state = g_disp_state = 0;
#endif
    g_disp_count++;
    if (g_disp_count - g_disp_set > 2)                // at most two copies per camera frame
        state = 0;
    if (last)
        g_disp_state = 0;
    const float *ne = (const float *)(src + 0xA4), *nt = (const float *)(src + 0xB0);
#if CRM_TELEMETRY
    g_disp_dev[0] = (float)state;
    g_disp_dev[1] = dist3(ne, g_nat_eye);
    g_disp_dev[2] = dist3(nt, g_nat_tgt);
    view_angles(g_nat_eye, g_nat_tgt, &g_va[0], &g_vp[0]);
    view_angles(ne, nt, &g_va[1], &g_vp[1]);
    g_va[2] = g_va[1];
    g_vp[2] = g_vp[1];
#endif

int sv_apply = 0;
    float sv_tgt[3] = {0.0f, 0.0f, 0.0f};
#if CRM_SPECIAL_VIEW
    if (state != 0 && crm_sv_active()) {
        uintptr_t P = *(const volatile uintptr_t *)(main_base + 0x113B398);
        uintptr_t G = *(const volatile uintptr_t *)(main_base + G_PTR);
        uintptr_t gc = *(const volatile uintptr_t *)(main_base + GUN_CTL);
        uint8_t mode = *(const volatile uint8_t *)(main_base + CAM_MODE);
        struct crm_sv_input si;
        memset(&si, 0, sizeof si);
        if (crm_sv_identity_ok(P, G, gc, &si.id)) {
            const volatile float *pp = (const volatile float *)(P + 0xA4);
            si.player[0] = pp[0];
            si.player[1] = pp[1];
            si.player[2] = pp[2];
            si.control = *(const volatile float *)(si.id.wstate + WEAPON_CONTROL);
            for (int k = 0; k < 3; k++) {
                si.g_eye[k] = ne[k];
                si.g_tgt[k] = nt[k];
            }
            si.scope = mode == AIM_MODE_SCOPE;
            si.camera_tick = last;
            if (last && crm_sv_report()->phase == CRM_SV_ANCHOR) {
                si.right_stick = crm_sv_right_stick();
#if CRM_V11_GYRO
                si.right_stick = si.right_stick || crm_gyro_aim_active(main_base);
#endif
            }
            si.frame = g_frame_starts;
            float sy, sp;
            if (crm_sv_direction(&si, (cam_ray_fn)(main_base + RAY_OFFSET), &sy, &sp)
                && crm_sv_compose(&si, sy, sp, sv_tgt))
                sv_apply = 1;
        }
#if CRM_TELEMETRY
        crm_sv_log_transition();
#endif
    }
#endif

    float eye[3], tgt[3];
    if (sv_apply) {
        for (int k = 0; k < 3; k++) {
            eye[k] = ne[k];                       // native collision-safe display eye
            tgt[k] = sv_tgt[k];                   // original display length
        }
    } else if (state == 2) {
        eye[0] = g_disp_eye[0]; eye[1] = g_disp_eye[1]; eye[2] = g_disp_eye[2];
        tgt[0] = g_disp_tgt[0]; tgt[1] = g_disp_tgt[1]; tgt[2] = g_disp_tgt[2];
    } else {
        for (int k = 0; k < 3; k++) {
            eye[k] = ne[k];
            tgt[k] = nt[k];
        }
    }
    if (!sv_apply && state == 2 && g_disp_aim && !g_disp_hold) {
        // Aiming: P4R1 (aim-view.S) turns the displayed view after the camera (anchored on the
        // point looked at before aiming, then a constant angular offset; up to 2.4 m at the
        // target, measured), and the gun is aligned with that displayed view. Look from our eye
        // at the point its view ray hits, keeping our look-at distance.
        float d[3] = {nt[0] - ne[0], nt[1] - ne[1], nt[2] - ne[2]};
        float dl = __builtin_sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        float ml = dist3(eye, tgt);
        if (dl > 1.0f && ml > 1.0f) {
            float far = 30000.0f, to[3], hit[4], nrm[4], p[3];
            for (int k = 0; k < 3; k++)
                to[k] = ne[k] + d[k] / dl * far;
            cam_ray_fn ray = (cam_ray_fn)(main_base + RAY_OFFSET);
            if (ray(hit, nrm, ne[0], ne[1], ne[2], to[0], to[1], to[2]) & 1)
                for (int k = 0; k < 3; k++) p[k] = hit[k];
            else
                for (int k = 0; k < 3; k++) p[k] = to[k];
            float v[3] = {p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]};
            float vl = __builtin_sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
            if (vl > 1.0f && vl == vl)
                for (int k = 0; k < 3; k++)
                    tgt[k] = eye[k] + v[k] / vl * ml;
        }
    }
    int adjusted = 0;
    float roll = *(const float *)(dst + 0xbc);
#if CRM_V11_GYRO
    if (last) {
        int (*manual)(void) = 0;
#if CRM_SPECIAL_VIEW
        manual = crm_sv_right_stick;
#endif
        // Leon's blade hands its own final ray back to Chase. Measuring a
        // second, gun-adjusted return here can report a false match.
        if (crm_rifle_raise_view(main_base, eye, tgt) ||
            crm_knife_draw_view(main_base, eye, tgt) ||
            crm_knife_sheath_view(main_base, eye, tgt))
            adjusted = 1;
        else
            adjusted |= crm_gun_return_view(main_base, eye, tgt, ne, nt, manual);
        hit_adjusted = crm_hit_return_view(main_base, eye, tgt, manual);
        adjusted |= hit_adjusted;
        // Roll rotates screen right/up about the optical ray. Limit only the
        // displayed basis and leave the game's camera shake and sight ray intact.
        const float max_roll = .05235988f;  // 3 degrees
        if (!sv_apply && !hit_adjusted && __builtin_fabsf(roll) > max_roll &&
            crm_ordinary_gun_aim(main_base, *(const uint8_t *const *)(main_base + 0x113b398),
                                 display_game)) {
            roll = __builtin_copysignf(max_roll, roll);
            adjusted = 1;
        }
    }
#endif
    if (!sv_apply && state != 2 && !adjusted) {
        if (state == 1) {
            crm_camera_shown(ne, nt);
            crm_record_shown(ne, nt);
        }
        return;
    }
    int published = publish_camera_pose(main_base, dst, eye, tgt, roll);
#if CRM_V11_GYRO
    if (last)
        damage_copy = published && hit_adjusted ? dst : 0;
#else
    (void)published;
#endif
}

static inline uint64_t ticks(void)
{
    uint64_t t;
    __asm__ volatile("mrs %0, cntpct_el0" : "=r"(t));
    return t;
}

// Called from crm_hook_wall on every gameplay-camera frame at the shared post-collision exit.
// Returns 1 when the camera was handled here (return straight to native), 0 to continue into
// the P4R2 wall slide in subsdk0.
int crm_camera_hook(uint8_t *frame, uintptr_t owner, uintptr_t main_base)
{
    uint32_t n = g_wall_calls + 1;
    g_wall_calls = n;
#if CRM_DISPLAY && !CRM_PASSTHROUGH
    restore_native();                 // G's Eye/Target native again before P4R1 reads them
#endif
    float *cam = (float *)(main_base + CAM_STORE);

    // Native aim intent. P4R1's r8_view_identity (GATE_OFFSET) is the authority for the guns
    // it supports; aim/body/camera stayed continuous through all 840 baseline fire frames.
    const uint8_t *g = 0;
    const uint8_t *pl = (const uint8_t *)owner;
    uint16_t state16 = 0;
    uint32_t held = 0, held_prev = 0;
    uint8_t mode = 0;
    uintptr_t gun_ctl = 0, weapon = 0;
    if (g_main_ok) {
        g = *(const uint8_t *const volatile *)(main_base + G_PTR);
#if CRM_V11_GYRO && CRM_CAMERA
        if (!crm_campaign(g) || !crm_player_controls_available(g)) {
            crm_camera_reset();
#if CRM_SPECIAL_VIEW
            crm_sv_reset();
#endif
            return 1;  // retain the native collision exit during scripted cameras
        }
#endif
        held = *(const volatile uint32_t *)(main_base + HELD_NOW);
        held_prev = *(const volatile uint32_t *)(main_base + HELD_PREV);
        mode = *(const volatile uint8_t *)(main_base + CAM_MODE);
        gun_ctl = *(const volatile uintptr_t *)(main_base + GUN_CTL);
    }
    (void)g;   // release builds do not compile the telemetry-only view read
    if (owner && g_main_ok) {
        for (int k = 0; k < 4; k++)
            g_state4[k] = pl[0x114 + k];
        state16 = (uint16_t)(g_state4[0] | (g_state4[1] << 8));
        weapon = *(const volatile uintptr_t *)(owner + 0x938);
        if (weapon)
            weapon = *(const volatile uintptr_t *)(weapon + 0x38);
        g_body = *(const volatile float *)(owner + BODY_YAW);
        g_pos[0] = *(const volatile float *)(owner + 0xA4);
        g_pos[1] = *(const volatile float *)(owner + 0xA8);
        g_pos[2] = *(const volatile float *)(owner + 0xAC);
    }
    uintptr_t gate_player = 0;
#if CRM_CAMERA
    uintptr_t (*gate)(void) = (uintptr_t (*)(void))(main_base + GATE_OFFSET);
    if (owner && g_main_ok)
        gate_player = gate();
#endif
    int native_aim = owner && gate_player == owner;
    int held_aim = (held & 0x10) != 0;
    int state_aim = state16 == STATE_GUN || state16 == STATE_KNIFE;
    int mode_aim = mode == AIM_MODE_CHASE || mode == AIM_MODE_SCOPE;
    int intent = owner && held_aim && state_aim && mode_aim;
#if CRM_SPECIAL_POSE
    // Session lifetime: release/controller/owner changes clear the one-shot special seed,
    // even if the native raise path bypasses the helper on that frame.
    if (!held_aim || !mode_aim || owner != g_special_owner || gun_ctl != g_special_ctl)
        g_special_armed = 0;
#endif
    // Guns use the original R8 identity. The guarded blade camera joins the
    // same shoulder solver without entering any native gun or gyro path.
    int aim_cam = native_aim;
#if CRM_V11_GYRO
    if (!aim_cam && g_main_ok && state16 == STATE_KNIFE)
        aim_cam = crm_knife_aim_camera(main_base, pl);
    if (!aim_cam && g_main_ok && state16 == STATE_GUN &&
        (gun_ctl == main_base + CRM_ADA_BOW_MOVE || gun_ctl == main_base + CRM_KRAUSER_BOW_MOVE))
        aim_cam = crm_bow_aim_camera(main_base, pl);
#endif
    g_native_aim = native_aim ? 1u : 0u;
    g_intent = intent ? 1u : 0u;
    g_owner = owner;
    g_gun_ctl = gun_ctl;
    g_weapon = weapon;
    g_held_now = held;
    g_held_prev = held_prev;
    g_cam_mode = mode;

#if CRM_TELEMETRY
    char b[4096];
    size_t i = put_str(b, 0, "[CRM] cam ");
    i = put_dec(b, i, (int32_t)n);
    i = put_vec(b, i, " wi=", (const float *)(frame + 0x28));     // wanted eye (P4R1 framing)
    i = put_vec(b, i, " co=", (const float *)(frame + 0x08));     // eye after native collision
    i = put_vec(b, i, " cl=", (const float *)(frame + 0x34));     // collision pivot
    i = put_vec(b, i, " ti=", (const float *)(frame + 0x40));     // wanted target
    i = put_vec(b, i, " to=", (const float *)(frame + 0x14));     // target after P4R1
    i = put_vec(b, i, " pe=", cam);                                // last frame's final eye
    i = put_vec(b, i, " pt=", cam + 3);                            // last frame's final target
#endif
    int handled = 0;
#if CRM_CAMERA
    int melee = owner && g_main_ok && state16 == STATE_KNIFE;
#if CRM_V11_GYRO
    melee = melee && crm_knife_owner(main_base, pl, g);
#endif
    struct cam_env env = {
        .ray = (cam_ray_fn)(main_base + RAY_OFFSET),
        .cam_store = CRM_STORE_SYNC ? cam : 0,
        .tick = ticks(),
        .tick_hz = 19200000,
        .aiming = aim_cam,
        .follow_return = CRM_V11_GYRO && owner && g &&
                       crm_campaign(g) && crm_player_controls_available(g),
        .melee = melee,
#if CRM_V11_GYRO
        .walk_turn = mode == AIM_MODE_CHASE && crm_walk_turn_active(main_base, pl, g),
#endif
    };
    struct cam_report rep;
#if CRM_RAISE_FIX && !CRM_PASSTHROUGH
    {
        static int was_aiming;
        if (env.aiming && !was_aiming && owner) {
            const uint8_t *g = *(const uint8_t *const volatile *)(main_base + G_PTR);
            volatile float *pend = (volatile float *)(main_base + RAISE_PENDING);
            if (g && *pend != 0.0f) {
                const float *e = (const float *)(g + 0x14C), *t = (const float *)(g + 0x158);
                float view = crm_atan2f(t[0] - e[0], t[2] - e[2]);
                float d = *(const volatile float *)(owner + BODY_YAW) - view;
                while (d > 3.14159265f) d -= 6.2831853f;
                while (d < -3.14159265f) d += 6.2831853f;
                if (d < 0.02f && d > -0.02f) {                 // P4R1 seeded the body from the view
                    g_raise_cleared = *pend;
                    g_raise_count++;
                    *pend = 0.0f;
                }
            }
        }
        was_aiming = env.aiming;
    }
#endif
#if CRM_PASSTHROUGH || CRM_DISPLAY
    // Run the camera on a copy and leave the game's frame native (and the native x-smoothing
    // cache). Passthrough: only logged. Display: the picture goes to the view matrix (see above).
    uint8_t copy[0x100];
    for (int c = 0; c < 0x100; c++)
        copy[c] = frame[c];
    env.cam_store = 0;
    int done = crm_camera_frame(copy, &env, &rep);
#if CRM_TELEMETRY
    if (done) {                                       // native frame result in world space
        const float *m = (const float *)(frame + 0x58);
        xf3(m, (const float *)(frame + 0x08), g_nat_eye);
        xf3(m, (const float *)(frame + 0x14), g_nat_tgt);
    }
#endif
#if CRM_DISPLAY && !CRM_PASSTHROUGH
    g_disp_state = 0;
    if (done) {
        for (int k = 0; k < 3; k++) {
            g_disp_eye[k] = rep.eye_w[k];
            g_disp_tgt[k] = rep.tgt_w[k];
        }
        g_disp_state = rep.native ? 1 : 2;
        g_disp_aim = rep.aim;
        g_disp_hold = rep.hold;
        g_disp_set = g_disp_count;
    }
#endif
#else
    int done = crm_camera_frame(frame, &env, &rep);
#endif
    handled = 1;
#if CRM_TELEMETRY
    if (done) {
        float d1[3] = {rep.d_want, rep.d_native, rep.d_probe}, d2[3] = {rep.d_smooth, rep.d_final, rep.blend * 100.0f};
        float k[3] = {(float)rep.aim, (float)rep.blends, (float)rep.resets};
        float lf[3] = {rep.lift * 57.29578f, rep.lift_goal * 57.29578f, (float)rep.switches};
        float gy[3] = {0.0f, 0.0f, 0.0f};
#if CRM_V11_GYRO
        crm_gyro_report(gy);
#endif
        float yw[3] = {0.0f, 0.0f, 0.0f};
        // Aim-entry state that decides whether P4R1 turns the body to the camera (aim_produce):
        // camera mode byte (0xA chase), player state bytes +114..+117, held / previous buttons,
        // native raise's deferred relative angle (+51C) and its pending copy (main+1131C34).
        // These are read on every camera frame, also when the gate rejected the player.
        float st[3] = {(float)g_state4[0], (float)g_state4[1], (float)g_state4[2]};
        float st2[3] = {(float)g_state4[3], (float)(g_held_now & 0xFFFFu), (float)(g_held_prev & 0xFFFFu)};
        float dr[3] = {0.0f, 0.0f, (float)g_cam_mode};
        if (owner && g_main_ok) {
            yw[0] = *(const volatile float *)(owner + AIM_REL_YAW) * 1000.0f;
            yw[1] = *(const volatile float *)(owner + BODY_YAW) * 1000.0f;
            dr[0] = *(const volatile float *)(owner + 0x51C) * 1000.0f;
            dr[1] = *(const volatile float *)(main_base + RAISE_PENDING) * 1000.0f;
        }
        const volatile uint32_t *r8 = (const volatile uint32_t *)(main_base + R8_STATE);
        uint32_t capture_phase = r8[0x18 / 4];
        int32_t ai[4] = {(int32_t)g_native_aim, (int32_t)g_intent, (int32_t)g_cam_mode, (int32_t)capture_phase};
        int32_t raw[4] = {(int32_t)g_state4[0], (int32_t)g_state4[1], (int32_t)g_state4[2], (int32_t)g_state4[3]};
        int32_t sbraw[3] = {(int32_t)g_state4[3], (int32_t)(g_held_now & 0xFFFFu),
                            (int32_t)(g_held_prev & 0xFFFFu)};
        float yb[3] = {g_body * 57.29578f, 0.0f, 0.0f};
        if (g) {
            const float *e = (const float *)(g + 0x14C), *t = (const float *)(g + 0x158);
            float vy, vp;
            view_angles(e, t, &vy, &vp);
            yb[1] = vy;
            yb[2] = vp;
        }
        i = put_ints(b, i, " ai=", ai, 4);
        i = put_str(b, i, " cm=");
        i = put_dec(b, i, (int32_t)g_cam_mode);
        i = put_str(b, i, " keys=");
        i = put_hex(b, i, (uint64_t)g_held_now);
        i = put_str(b, i, " p=");
        i = put_hex(b, i, (uint64_t)g_owner);
        i = put_str(b, i, " gc=");
        i = put_hex(b, i, (uint64_t)g_gun_ctl);
        i = put_str(b, i, " wc=");
        i = put_hex(b, i, (uint64_t)g_weapon);
        i = put_ints(b, i, " raw=", raw, 4);
        i = put_ints(b, i, " sbraw=", sbraw, 3);
        i = put_ints(b, i, " st4=", raw, 4);          // compatibility aliases for the raw bytes
        i = put_ints(b, i, " sb4=", sbraw, 3);
        i = put_vec(b, i, " yb=", yb);
        i = put_vec(b, i, " pos=", g_pos);
        i = put_str(b, i, " gz=");
        i = put_dec(b, i, (int32_t)g_seed_count);
#if CRM_C8_CONTROL
        i = put_str(b, i, " c8=");
        i = put_dec(b, i, (int32_t)g_c8_count);
#endif
#if CRM_SPECIAL_VIEW
        {
            const struct crm_sv_report *sr = crm_sv_report();
            if (sr->phase || crm_sv_active()) {
                float svp[8] = {(float)sr->phase, (float)sr->frames,
                                (float)(sr->epoch & 0x7FFFFFFFu), (float)sr->kind,
                                sr->off_yaw * 57.29578f, sr->off_pitch * 57.29578f,
                                sr->out_yaw * 57.29578f, sr->out_pitch * 57.29578f};
                i = put_vec(b, i, " sv=", svp);
            }
        }
#endif
        float fx[3] = {(float)r8[FIRE_EPOCH_OFF / 4], (float)r8[FIRE_RAN_OFF / 4], (float)capture_phase};
        i = put_vec(b, i, " fx=", fx);
        uintptr_t chest = *(const volatile uintptr_t *)(main_base + R8_STATE + CHEST_PART_OFF);
        i = put_str(b, i, " cp=");
        i = put_hex(b, i, (uint64_t)chest);
        const volatile float *q = (const volatile float *)(main_base + R8_STATE + CHEST_QUAT_OFF);
        float cq[3] = {q[0] * 1000.0f, q[1] * 1000.0f, q[2] * 1000.0f};
        i = put_vec(b, i, " cq=", cq);
        i = put_str(b, i, " cqw=");
        i = put_dec(b, i, (int32_t)(q[3] * 1000.0f));
        float cw[3] = {0.0f, 0.0f, 0.0f};
        if (chest) {
            const volatile float *m = (const volatile float *)(chest + 0x18);
            cw[0] = m[0] * 1000.0f;
            cw[1] = m[1] * 1000.0f;
            cw[2] = m[2] * 1000.0f;
        }
        i = put_vec(b, i, " cw=", cw);
        i = (size_t)crm_pose_probe(b, (int)i, (int)sizeof b,
                                   (const volatile void *)main_base, g_owner, g_weapon);
        i = put_vec(b, i, " fe=", rep.eye);
        i = put_vec(b, i, " ft=", rep.tgt);
        i = put_vec(b, i, " fw=", rep.eye_w);                     // final eye in world space
        i = put_vec(b, i, " tw=", rep.tgt_w);
        i = put_vec(b, i, " d1=", d1);
        i = put_vec(b, i, " d2=", d2);
        i = put_vec(b, i, " k=", k);
        i = put_vec(b, i, " lf=", lf);                            // boom tilt and its goal, degrees
        i = put_vec(b, i, " gy=", gy);
        i = put_vec(b, i, " yw=", yw);
        i = put_vec(b, i, " st=", st);
        i = put_vec(b, i, " sb=", st2);
        i = put_vec(b, i, " dr=", dr);
        float sd[3] = {(float)rep.left, rep.d_left, rep.d_right};  // left shoulder, free left/right
        i = put_vec(b, i, " sd=", sd);
        // camera vertical value p and the aim vertical globals it is taken from while aiming (x1000)
        float qp[3] = {*(const volatile float *)(main_base + QFPS_VERT) * 1000.0f,
                       *(const volatile float *)(main_base + AIM_VERT) * 1000.0f,
                       *(const volatile float *)(main_base + AIM_VERT2) * 1000.0f};
        i = put_vec(b, i, " qp=", qp);
        i = put_vec(b, i, " qfps=", qp);                     // explicit alias for the raw-state reader
        if (state16 == STATE_KNIFE) {
            uintptr_t layer = *(const volatile uintptr_t *)(main_base + 0xb27dc0);
            uintptr_t control = *(const volatile uintptr_t *)(owner + WEAPON_STATE);
            if (layer && control) {
                float draw[3] = {
                    *(const volatile float *)(layer + 8) * 1000.0f,
                    *(const volatile float *)(control + WEAPON_CONTROL) * 1000.0f,
                    *(const volatile float *)(owner + 0x2fc),
                };
                i = put_vec(b, i, " kd=", draw);
            }
        }
        float sp[3] = {0.0f, 0.0f, 0.0f};
        if (owner) {
            sp[0] = *(const volatile float *)(owner + 0x524) * 1000.0f;
            sp[1] = *(const volatile float *)(owner + 0x528) * 1000.0f;
            sp[2] = *(const volatile float *)(owner + 0x52C) * 1000.0f;
        }
        i = put_vec(b, i, " sp=", sp);
        i = put_str(b, i, " ip=");
        i = put_dec(b, i, (int32_t)*(const volatile uint32_t *)(main_base + 0xB2C7E0));
#if CRM_SPECIAL_POSE
        i = put_str(b, i, " rc=");
        i = put_dec(b, i, (int32_t)g_probe_count);
        i = put_str(b, i, " rv=");
        i = put_hex(b, i, (uintptr_t)g_probe_receiver);
        i = put_str(b, i, " rp=");
        i = put_dec(b, i, (int32_t)g_probe_isplayer);
        i = put_str(b, i, " rr=");
        for (int z = 0; z < 4; z++) {
            i = put_hex(b, i, g_probe_raw[z]);
            if (z != 3) i = put_str(b, i, ",");
        }
#endif
        float ap[3] = {*(const volatile float *)(main_base + AIM_VERT) * 1000.0f,
                       *(const volatile float *)(main_base + AIM_VERT2) * 1000.0f,
                       yb[2]};                                // aim vertical 1/2 (mrad), G view pitch (deg)
        i = put_vec(b, i, " ap=", ap);
        // previous display copy: state (0 none, 1 native, 2 ours), native display vs native frame
        // eye and target distance (the filter between them); copies so far
        float dv[3] = {g_disp_dev[0], g_disp_dev[1], g_disp_dev[2]};
        i = put_vec(b, i, " dv=", dv);
        float dc[3] = {(float)g_disp_count, (float)rep.native, (float)g_frame_starts};
        i = put_vec(b, i, " dc=", dc);
        // previous display copy: world view yaw / pitch (deg) of native frame, P4R1 display, shown
        i = put_vec(b, i, " va=", g_va);
        i = put_vec(b, i, " vp=", g_vp);
        float rz[3] = {g_raise_cleared * 57.29578f, (float)g_raise_count, 0.0f};   // deferred turn cleared (deg)
        i = put_vec(b, i, " rz=", rz);
    } else {
        i = put_str(b, i, " skipped");
    }
#endif
#endif
#if CRM_TELEMETRY
    // Every frame would mean 60 flushed log lines a second. Log what matters for analysis:
    // anything moving the camera away from native, transitions, and one frame in 30 otherwise.
    static uint32_t last_blends;
    static int last_aim;
    int interesting = CRM_TELEMETRY_ALL || (n % 30) == 0;
    interesting |= held_aim || g_intent || g_native_aim;
#if CRM_CAMERA
    if (done) {
        interesting |= rep.aim || rep.blend > 0.0f || rep.blends != last_blends || rep.aim != last_aim
                    || rep.d_final < rep.d_want - 1.0f || rep.lift > 0.0f || rep.left;
        last_blends = rep.blends; last_aim = rep.aim;
    }
#endif
    if (interesting)
        out(b, i);
#endif
    return handled;
}
