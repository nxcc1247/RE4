// RE4 CRM code module (subsdk1).
// rtld calls _init (DT_INIT) after relocating every module. It finds main through the one
// symbol this module imports (nnMain, exported by main), checks a known instruction there,
// and reports the result with svcOutputDebugString (Eden prints it as Debug.Emulated).
// Every symbol is hidden: an exported name could interpose on sdk functions for main.
#include <stdint.h>
#include <stddef.h>
#include "camera.h"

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

#define NNMAIN_OFFSET  0x4F8300u        // nnMain in RE4 1.0.2 main
#define CHECK_OFFSET   0x19CC8u         // native "mov x0, x19" in the aim camera
#define CHECK_WORD     0xAA1303E0u
#define RAY_OFFSET     0x10940u         // native camera ray cast
#define GATE_OFFSET    0x5A1B28u        // P4R1: returns the player while aiming, else 0
#define GYRO_STATE     0xB2C780u        // P4R1/DS4 gyro: yaw delta f32, pitch delta f32, ..., active u32 @ +0x14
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
static volatile uintptr_t g_main_base;
static volatile int g_main_ok;
static volatile uint32_t g_init_calls;
static volatile uint32_t g_wall_calls;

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
#endif

#define CAM_STORE 0x1132A30u    // native camera cache: eye +0, target +0xC (local space)
#define VIEW_FN   0x19F60u      // native: CAMERA view basis/matrix from Eye +0xA4, Target +0xB0, roll +0xBC
#define CAMERA_SIZE 0xF8u

// Display handoff from the camera hook to the display copy of the same frame.
// state: 0 = no camera frame since the last copy, 1 = ours equals native, 2 = ours differs
static int g_disp_state, g_disp_aim, g_disp_hold;
static float g_disp_eye[3], g_disp_tgt[3];
static float g_nat_eye[3], g_nat_tgt[3];      // native frame result in world space (for telemetry)
static float g_disp_dev[3];                   // last copy: state, native display vs native frame eye/target
static float g_va[3], g_vp[3];                // last copy: view yaw/pitch (deg) of native frame, P4R1 display, shown
static float g_raise_cleared;                 // last deferred raise turn cleared on an aim press (rad)
static uint32_t g_raise_count;

static void view_angles(const float *e, const float *t, float *yaw, float *pitch)
{
    float dx = t[0] - e[0], dy = t[1] - e[1], dz = t[2] - e[2];
    *yaw = crm_atan2f(dx, dz) * 57.29578f;
    *pitch = crm_atan2f(dy, __builtin_sqrtf(dx * dx + dz * dz)) * 57.29578f;
}
static uint32_t g_disp_count, g_disp_set;     // copies so far; copy count when the state was set

static void xf3(const float *m, const float *l, float *w)
{
    for (int r = 0; r < 3; r++)
        w[r] = m[r * 4] * l[0] + m[r * 4 + 1] * l[1] + m[r * 4 + 2] * l[2] + m[r * 4 + 3];
}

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
static uint32_t g_frame_starts;

void crm_display_hook(uint8_t *dst, const uint8_t *src, size_t n, uintptr_t ret)
{
    uintptr_t main_base = g_main_base;
    if ((ret & 0xFFF) == 0xB74) {
        g_frame_starts++;
        restore_native();
        return;
    }
    if (n != CAMERA_SIZE || !g_main_ok)
        return;
    int last = (ret & 0xFFF) == 0xE24;
    int state = g_disp_state;
    g_disp_count++;
    if (g_disp_count - g_disp_set > 2)                // at most two copies per camera frame
        state = 0;
    if (last)
        g_disp_state = 0;
    const float *ne = (const float *)(src + 0xA4), *nt = (const float *)(src + 0xB0);
    g_disp_dev[0] = (float)state;
    g_disp_dev[1] = dist3(ne, g_nat_eye);
    g_disp_dev[2] = dist3(nt, g_nat_tgt);
    view_angles(g_nat_eye, g_nat_tgt, &g_va[0], &g_vp[0]);
    view_angles(ne, nt, &g_va[1], &g_vp[1]);
    g_va[2] = g_va[1];
    g_vp[2] = g_vp[1];
    if (state == 1) {
        crm_camera_shown(ne, nt);                     // blends start from what was really shown
        return;
    }
    if (state != 2)
        return;
    float eye[3] = {g_disp_eye[0], g_disp_eye[1], g_disp_eye[2]};
    float tgt[3] = {g_disp_tgt[0], g_disp_tgt[1], g_disp_tgt[2]};
    if (g_disp_aim && !g_disp_hold) {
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
    crm_camera_shown(eye, tgt);                       // blends go on from what is really shown
    view_angles(eye, tgt, &g_va[2], &g_vp[2]);
    uint8_t tmp[0x100] __attribute__((aligned(16)));
    memcpy(tmp, dst, CAMERA_SIZE);
    memcpy(tmp + 0xA4, eye, 12);
    memcpy(tmp + 0xB0, tgt, 12);
    ((void (*)(uint8_t *))(main_base + VIEW_FN))(tmp);
    for (int k = 0; k < 6; k++)
        g_restore_nat[k] = ((const float *)(dst + 0xA4))[k];
    memcpy(dst, tmp, 0x30);                           // view matrix rows (translation = our eye)
    memcpy(dst + 0xA4, tmp + 0xA4, 24);               // Eye, Target
    memcpy(dst + 0xC4, tmp + 0xC4, 0x24);             // view basis
    for (int k = 0; k < 6; k++)
        g_restore_ours[k] = ((const float *)(dst + 0xA4))[k];
    g_restore_cam = dst;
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
#if CRM_TELEMETRY
    char b[1024];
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
    uintptr_t (*gate)(void) = (uintptr_t (*)(void))(main_base + GATE_OFFSET);
    struct cam_env env = {
        .ray = (cam_ray_fn)(main_base + RAY_OFFSET),
        .cam_store = CRM_STORE_SYNC ? cam : 0,
        .tick = ticks(),
        .tick_hz = 19200000,
        .aiming = owner && gate() == owner,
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
    if (done) {                                       // native frame result in world space
        const float *m = (const float *)(frame + 0x58);
        xf3(m, (const float *)(frame + 0x08), g_nat_eye);
        xf3(m, (const float *)(frame + 0x14), g_nat_tgt);
    }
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
        // gyro deltas this frame (milliradians) and active flag; aim/body yaw (milliradians)
        const volatile float *g = (const volatile float *)(main_base + GYRO_STATE);
        float gy[3] = {g[0] * 1000.0f, g[1] * 1000.0f, (float)*(const volatile uint32_t *)(main_base + GYRO_STATE + 0x14)};
        float yw[3] = {0.0f, 0.0f, 0.0f};
        // aim-entry state that decides whether P4R1 turns the body to the camera (aim_produce):
        // camera mode byte (0xA chase), player state bytes +114..+117, held / previous buttons,
        // native raise's deferred relative angle (+51C) and its pending copy (main+1131C34)
        float st[3] = {0.0f, 0.0f, 0.0f}, st2[3] = {0.0f, 0.0f, 0.0f}, dr[3] = {0.0f, 0.0f, 0.0f};
        st2[1] = (float)(*(const volatile uint32_t *)(main_base + HELD_NOW) & 0xFFu);
        st2[2] = (float)(*(const volatile uint32_t *)(main_base + HELD_PREV) & 0xFFu);
        dr[2] = (float)*(const volatile uint8_t *)(main_base + CAM_MODE);
        if (env.aiming) {
            const volatile uint8_t *p = (const volatile uint8_t *)owner;
            yw[0] = *(const volatile float *)(owner + AIM_REL_YAW) * 1000.0f;
            yw[1] = *(const volatile float *)(owner + BODY_YAW) * 1000.0f;
            st[0] = (float)p[0x114]; st[1] = (float)p[0x115]; st[2] = (float)p[0x116];
            st2[0] = (float)p[0x117];
            dr[0] = *(const volatile float *)(owner + 0x51C) * 1000.0f;
            dr[1] = *(const volatile float *)(main_base + RAISE_PENDING) * 1000.0f;
        }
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
    int interesting = (n % 30) == 0;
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
