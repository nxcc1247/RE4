#include <stddef.h>
#include <stdint.h>
#include "campaign.h"
#include "camera.h"
#include "gyro_settings.h"

extern uint32_t crm_settings_word;

enum {
    SDK_STYLE_IMPORT = 0xb25158,
    SDK_GET_STYLE = 0x2d1bd0,
    SDK_READ_STYLE = 0x4dabc0,
    SDK_SENSOR_HANDLES = 0x4db110,
    SDK_SENSOR_START = 0x4db120,
    SDK_SENSOR_STOP = 0x4db130,
    SDK_SENSOR_STATE = 0x4db220,
    SDK_SENSOR_AT_REST = 0x4db230,
    PLAYER = 0x113b398,
    CAMERA_MODE = 0x113176c,
    SCOPE_CAMERA = 0x1131ec8,
    CAMERA_AIM = 0x0a,
    CAMERA_RIFLE_SCOPE = 0x10,
    SCOPE_FOV = 0xc8,
    SCOPE_TRANSITION = 0x178,
    CURRENT_BUTTONS = 0x124ec50,
    PREVIOUS_BUTTONS = 0x124ec48,
    CONTROLLER_PORT = 0x113e05c,
    GAME = 0xb1ae08,
};

typedef struct {
    uint64_t interval_ns, sequence;
    float acceleration[3], rate[3], orientation[12];
    uint32_t attributes, padding;
} MotionSample;

_Static_assert(offsetof(MotionSample, rate) == 0x1c, "six-axis velocity");
_Static_assert(offsetof(MotionSample, attributes) == 0x58, "six-axis attributes");
_Static_assert(sizeof(MotionSample) == 0x60, "six-axis state size");

typedef uint32_t (*StyleFn)(uint32_t *, const uint32_t *);
typedef uint32_t (*HandlesFn)(uint32_t *, int *, uint32_t, uint32_t, uint64_t);
typedef uint32_t (*SensorFn)(const uint32_t *);
typedef uint32_t (*SampleFn)(MotionSample *, const uint32_t *);
typedef struct { float yaw, pitch; } AimMotion;

static struct {
    uintptr_t sdk, aim_owner;
    uint64_t sequence;
    uint32_t id, style, handle;
    int started, seeded, mode, used, warming;
    unsigned idle_polls;
    enum CrmCampaign campaign;
    AimMotion pending, applied;
} motion;

// Track pitch separately from yaw: gravity supplies an independent reference
// for tilting a controller, but gives no reference for a turn around vertical.
static struct {
    float offset, gy, gz, first_rate, accumulated, seconds, fine_motion;
    float prev_y, prev_z, tilt_rate, peak_tilt;
    float net_tilt, tilt_travel, observed_time;
} pitch_zero;

// One delta for each native pitch consumer, cleared at the next sample.
__attribute__((visibility("hidden"))) float crm_weapon_pitch_delta[2];

static uintptr_t sdk_base(uintptr_t main)
{
    uintptr_t style = *(const uintptr_t *)(main + SDK_STYLE_IMPORT);
    if (style < SDK_GET_STYLE || (style & 0xfff) != (SDK_GET_STYLE & 0xfff))
        return 0;
    if (*(const uint32_t *)style != 0xd10083ff)
        return 0;
    uintptr_t sdk = style - SDK_GET_STYLE;
    if (*(const uint32_t *)(sdk + SDK_SENSOR_HANDLES) != 0xd0003150 ||
        *(const uint32_t *)(sdk + SDK_SENSOR_STATE + 0xc) != 0xd61f0220)
        return 0;
    return sdk;
}

static void stop_sensor(void)
{
    if (motion.started)
        ((SensorFn)(motion.sdk + SDK_SENSOR_STOP))(&motion.handle);
    motion.started = 0;
    motion.seeded = 0;
    __builtin_memset(&pitch_zero, 0, sizeof(pitch_zero));
}

static uint32_t controller_style(uint32_t id)
{
    uint32_t style = 0;
    if (((StyleFn)(motion.sdk + SDK_READ_STYLE))(&style, &id))
        return 0;
    if (style & 2u)
        return 2;
    if (style & 1u)
        return 1;
    return style & (4u | 8u | 16u);
}

static int start_sensor(uint32_t id, uint32_t style)
{
    if (motion.started && motion.id == id && motion.style == style)
        return 1;
    stop_sensor();
    if (!style || (style & (style - 1)))
        return 0;
    uint32_t handles[2];
    int count = 0;
    if (((HandlesFn)(motion.sdk + SDK_SENSOR_HANDLES))(handles, &count, 2, id, style) ||
        count < 1 || count > 2)
        return 0;
    motion.handle = handles[count - 1];
    if (((SensorFn)(motion.sdk + SDK_SENSOR_START))(&motion.handle))
        return 0;
    motion.id = id;
    motion.style = style;
    motion.started = 1;
    return 1;
}

static float usable_rate(float rate)
{
    // nn::hid reports turns per second. Ignore idle noise and invalid samples.
    float magnitude = rate < 0.f ? -rate : rate;
    if (!(magnitude > .006f && magnitude <= 8.f))
        return 0.f;
    return __builtin_copysignf(magnitude - .006f, rate);
}

static void reset_pitch_window(void)
{
    pitch_zero.fine_motion = pitch_zero.seconds = 0.f;
    pitch_zero.prev_y = pitch_zero.prev_z = pitch_zero.tilt_rate = 0.f;
    pitch_zero.net_tilt = pitch_zero.tilt_travel = pitch_zero.observed_time = 0.f;
}

static float pitch_rate(const MotionSample *sample, float dt)
{
    const float raw = sample->rate[0];
    float gy = sample->acceleration[1], gz = sample->acceleration[2];
    float yz2 = gy*gy + gz*gz, g2 = yz2 + sample->acceleration[0]*sample->acceleration[0];
    // A sensor may drop its idle bias as soon as a larger turn starts.
    // Fade the correction out before returning to the normal response.
    float weight = __builtin_fminf(1.f, __builtin_fmaxf(0.f, (.025f - __builtin_fabsf(raw)) / .007f));
    float corrected = raw == 0.f ? 0.f : raw - pitch_zero.offset * weight;
    // Gravity cannot resolve pitch around a near-vertical controller axis,
    // during strong linear acceleration, or in a fast combined-axis swing.
    if (!(g2 > .90f && g2 < 1.10f && yz2 > .64f && dt > .0001f &&
          __builtin_fabsf(sample->rate[1]) < .02f && __builtin_fabsf(sample->rate[2]) < .02f &&
          __builtin_fabsf(raw) < .025f)) {
        reset_pitch_window();
        return usable_rate(corrected);
    }
    float inv = 1.f / __builtin_sqrtf(yz2);
    gy *= inv;
    gz *= inv;
    float step = pitch_zero.prev_z*gy - pitch_zero.prev_y*gz;
    // Sample-to-sample pitch is small here, so sin(delta) suffices. A reset
    // or bump can change gravity discontinuously without rotating the pad.
    float tilt_rate = step / (6.28318531f * dt);
    if (__builtin_fabsf(tilt_rate) > (raw == 0.f ? .016f : .035f)) {
        reset_pitch_window();
        step = tilt_rate = 0.f;
    }
    pitch_zero.prev_y = gy;
    pitch_zero.prev_z = gz;
    pitch_zero.tilt_rate += (tilt_rate - pitch_zero.tilt_rate) * (dt / (.06f + dt));
    // Compare net rotation with the distance travelled over the same rolling
    // window. Alternating accelerometer noise has travel in both directions;
    // a steady physical micro-tilt advances in one direction. The window is
    // independent of the periodic zero-point check.
    float keep = .24f / (.24f + dt);
    pitch_zero.net_tilt = keep * pitch_zero.net_tilt + step;
    pitch_zero.tilt_travel = keep * pitch_zero.tilt_travel + __builtin_fabsf(step);
    pitch_zero.observed_time = __builtin_fminf(.3f, pitch_zero.observed_time + dt);
    pitch_zero.fine_motion = __builtin_fmaxf(0.f, pitch_zero.fine_motion - dt);
    if (pitch_zero.seconds == 0.f || __builtin_fabsf(raw - pitch_zero.first_rate) > .004f) {
        pitch_zero.gy = gy;
        pitch_zero.gz = gz;
        pitch_zero.first_rate = raw;
        pitch_zero.accumulated = pitch_zero.seconds = pitch_zero.peak_tilt = 0.f;
    }
    pitch_zero.accumulated += raw * dt;
    pitch_zero.seconds += dt;
    float tilt = pitch_zero.gz*gy - pitch_zero.gy*gz;
    pitch_zero.peak_tilt = __builtin_fmaxf(pitch_zero.peak_tilt, __builtin_fabsf(tilt));
    float net = __builtin_fabsf(pitch_zero.net_tilt);
    if (pitch_zero.observed_time >= .26f && net > .0017f &&
        net > .7f * pitch_zero.tilt_travel && pitch_zero.net_tilt * pitch_zero.tilt_rate > 0.f)
        pitch_zero.fine_motion = .8f;
    else if (pitch_zero.tilt_travel > .002f && net < .55f * pitch_zero.tilt_travel)
        pitch_zero.fine_motion = 0.f;
    if (pitch_zero.seconds >= .75f) {
        float mean = pitch_zero.accumulated / pitch_zero.seconds;
        if (pitch_zero.peak_tilt < .003f && __builtin_fabsf(mean - pitch_zero.offset) > .0035f) {
            uint8_t at_rest = 0;
            typedef uint32_t (*RestFn)(uint8_t *, const uint32_t *);
            uint32_t result = ((RestFn)(motion.sdk + SDK_SENSOR_AT_REST))(&at_rest, &motion.handle);
            // Some sources derive their rest flag from this same biased
            // gyro. A claimed turn over 1.5 degrees with less than .17 degrees
            // of gravity travel independently establishes a stationary pitch.
            float missing = __builtin_fabsf(pitch_zero.accumulated - pitch_zero.offset*pitch_zero.seconds);
            if ((!result && at_rest) || missing > (1.5f/360.f))
                pitch_zero.offset = mean;
        }
        pitch_zero.seconds = 0.f;
    }
    if (pitch_zero.fine_motion == 0.f && __builtin_fabsf(corrected) < .018f)
        return 0.f;
    if (raw == 0.f || __builtin_fabsf(corrected) < .006f ||
        (__builtin_fabsf(pitch_zero.tilt_rate) < .006f && __builtin_fabsf(corrected) < .018f)) {
        // Eden and some controllers quantize the slow angular velocity to
        // zero while still reporting the changing direction of gravity.
        if (step == 0.f || pitch_zero.fine_motion == 0.f)
            return 0.f;
        return pitch_zero.tilt_rate;
    }
    return usable_rate(corrected);
}

static int aim_mode(uintptr_t main, uintptr_t player)
{
    if (!(crm_settings_word & 1u) || !player ||
        (*(const uint64_t *)(main + CURRENT_BUTTONS) &
         *(const uint64_t *)(main + PREVIOUS_BUTTONS) & 0x10u) == 0 ||
        *(const uint16_t *)(player + 0x114) != 0x600)
        return 0;
    const void *game = *(const void *const *)(main + GAME);
    if (!crm_gun_playable_rig(game))
        return 0;
    uint8_t camera = *(const uint8_t *)(main + CAMERA_MODE);
    int mode = camera == CAMERA_AIM ? 1 : camera == CAMERA_RIFLE_SCOPE ? 2 : 0;
    if (!mode)
        return 0;
    if (mode == 2) {
        uintptr_t scope = *(const uintptr_t *)(main + SCOPE_CAMERA);
        if (!scope || !(*(const uint32_t *)(player + 0x544) & 0x10u) ||
            *(const uint8_t *)(scope + SCOPE_TRANSITION))
            return 0;
    }

    uint8_t phase = *(const uint8_t *)(player + 0x116);
    int established = motion.mode == mode && motion.aim_owner == player;
    if (phase == 1) {
        uint8_t substate = *(const uint8_t *)(player + 0x117);
        // Handguns return from recoil through ready substates 4 and 0.
        // Carry the held session across them; a fresh draw still waits for aim.
        uintptr_t handler = *(const uintptr_t *)(main + 0x1265a28);
        unsigned slot = ((const uint8_t *)game)[0x5034];
        // Wep11 runs its native aim update during ready/4. Wep17 has two
        // additional sight states, as does the P.R.L. while its emitter charges.
        int native_sight = (substate == 4 && handler == main + 0x3270f0 && (slot == 11 || slot == 12)) ||
                           ((substate == 2 || substate == 3) &&
                            ((handler == main + CRM_MATILDA_MOVE && slot == CRM_MATILDA_SLOT) ||
                             (handler == main + CRM_PRL_MOVE && slot == CRM_PRL_SLOT)));
        if (mode == 2 || substate == 1 ||
            (native_sight && crm_ordinary_gun_aim(main, (const uint8_t *)player, game)) ||
            (established && (substate == 0 || substate == 4) &&
             crm_ordinary_gun_aim(main, (const uint8_t *)player, game)) ||
            (substate >= 2 && substate <= 4 && crm_bow_owner(main, game, (const uint8_t *)player)))
            return mode;
    }
    // Firing may keep an established aim. A transition cannot start one.
    return phase == 2 && established ? mode : 0;
}

// Run before the game's aiming update. The only output is private, frame-local motion.
void crm_gyro_sample(uintptr_t main)
{
    motion.pending = (AimMotion){0};
    motion.applied = (AimMotion){0};
    crm_weapon_pitch_delta[0] = crm_weapon_pitch_delta[1] = 0.f;
    motion.used = 0;
    uintptr_t player = *(const uintptr_t *)(main + PLAYER);
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    enum CrmCampaign campaign = crm_campaign((const void *)game);
    if (campaign != motion.campaign) {
        motion.seeded = motion.warming = motion.mode = 0;
        motion.campaign = campaign;
    }
    int mode = aim_mode(main, player);
    // Warm on draw without queuing motion. Ada's hook shot and other
    // native camera events retain input ownership until the key stop clears.
    int warming = !mode && (crm_settings_word & 1u) && player &&
                  crm_gun_playable_rig((const uint8_t *)game) &&
                  (*(const uint64_t *)(main + CURRENT_BUTTONS) & 0x10u) &&
                  *(const uint8_t *)(main + CAMERA_MODE) == CAMERA_AIM &&
                  *(const uint16_t *)(player + 0x114) == 0x600 &&
                  *(const uint8_t *)(player + 0x116) <= 1;
    if (player != motion.aim_owner || (mode != motion.mode && !(mode == 1 && motion.warming)))
        motion.seeded = 0;
    motion.warming = warming;
    motion.mode = mode;
    motion.aim_owner = player;
    if (!mode && !warming) {
        if (motion.started && (!(crm_settings_word & 1u) || ++motion.idle_polls >= 90))
            stop_sensor();
        return;
    }

    motion.idle_polls = 0;
    if (!motion.sdk)
        motion.sdk = sdk_base(main);
    if (!motion.sdk)
        return;
    uint32_t id = *(const uint32_t *)(main + CONTROLLER_PORT) == 0 ? 32 : 0;
    uint32_t style = controller_style(id);
    if (!style) {
        id ^= 32u;
        style = controller_style(id);
    }
    if (!start_sensor(id, style))
        return;

    MotionSample sample = {0};
    if (((SampleFn)(motion.sdk + SDK_SENSOR_STATE))(&sample, &motion.handle) ||
        !(sample.attributes & 1u)) {
        motion.seeded = 0;
        return;
    }
    uint64_t previous = motion.sequence;
    int seeded = motion.seeded;
    motion.sequence = sample.sequence;
    motion.seeded = 1;
    if (!mode || !seeded || sample.sequence <= previous) {
        if (!mode || !seeded || sample.sequence < previous)
            reset_pitch_window();
        return;
    }

    float elapsed = game ? *(const float *)(game + 0xa4) : 0.0f;
    if (!(elapsed > 0.0f && elapsed <= 3.0f))
        return;
    // HID reports turns/s. Integrate fresh samples in seconds; a stalled
    // controller cannot release a backlog of motion into a new frame.
    float seconds = elapsed / 30.f;
    uint64_t gap = sample.sequence - previous;
    if (gap > 32 || sample.interval_ns > 100000000) {
        reset_pitch_window();
        return;
    }
    if (sample.interval_ns) {
        float measured = (float)sample.interval_ns * (float)gap * 1.e-9f;
        if (measured > .1f) {
            reset_pitch_window();
            return;
        }
        seconds = measured;
    }
    float gain = 6.28318531f * seconds *
                 ((float)crm_sensitivity(crm_settings_word) / CRM_SENSITIVITY_DEFAULT);
    // Project rotations onto vertical even when the controller is tilted.
    // The nominal axis supplies a stable sign for each controller orientation.
    float gy = sample.acceleration[1], gz = sample.acceleration[2];
    float norm = gy*gy + gz*gz;
    float yaw_rate = sample.rate[style == 2 ? 1 : 2];
    float nominal = style == 2 ? gy : gz;
    if (norm > .49f && norm < 1.69f && __builtin_fabsf(nominal) > .20f)
        yaw_rate = (gy*sample.rate[1] + gz*sample.rate[2]) *
                   __builtin_copysignf(1.f / __builtin_sqrtf(norm), nominal);
    motion.pending = (AimMotion){usable_rate(yaw_rate)*gain, pitch_rate(&sample, seconds)*gain};
}

void crm_gyro_report(float result[3])
{
    result[0] = motion.pending.yaw * 1000.f;
    result[1] = motion.pending.pitch * 1000.f;
    result[2] = (float)motion.started;
}

// Use the same angular units for both signs, for every weapon and stance.
// The retail input routines still consume the real, unmodified right stick.
static int pending_motion(uintptr_t main, uintptr_t player, int mode)
{
    return motion.mode == mode && motion.aim_owner == player &&
           (motion.pending.yaw || motion.pending.pitch) &&
           motion.campaign == crm_campaign(*(const void *const *)(main + GAME)) &&
           aim_mode(main, player) == mode;
}

void crm_apply_aim_motion(uintptr_t main, uintptr_t owner, unsigned source)
{
    int scoped = source == 2;
    uintptr_t player = owner;
    if (scoped) {
        if (!owner || owner != *(const uintptr_t *)(main + SCOPE_CAMERA))
            return;
        crm_recover_scope_wall(main, (uint8_t *)owner);
        player = *(const uintptr_t *)(main + PLAYER);
    } else {
        crm_center_gun_stance(main, (uint8_t *)owner);
    }
    if (motion.used || !pending_motion(main, player, scoped ? 2 : 1))
        return;

    const uint32_t *system = *(const uint32_t *const *)(main + 0xb1ae10);
    float pitch = motion.pending.pitch;
    if (system && (*system >> 31))
        pitch = -pitch;
    float *body = (float *)(player + 0xb4);
    if (!(__builtin_fabsf(*body) <= 6.283186f))
        return;
    float yaw_delta = motion.pending.yaw;
    if (scoped) {
        // CameraScope writes the current vertical FOV before applying aim.
        // Preserve the unzoomed reticle speed in screen space on both axes.
        float fov = *(const float *)(owner + SCOPE_FOV);
        if (fov > 0.f && fov < 45.f) {
            float half = fov * .00872664626f;
            float scale = 2.41421356f * crm_sinf(half) / crm_cosf(half); // tan(half) / tan(22.5 degrees)
            pitch *= scale;
            yaw_delta *= scale;
        }
        float *angle = (float *)(owner + 0x118);
        float lo = *(const float *)(owner + 0x124), hi = *(const float *)(owner + 0x130);
        if (!(lo < hi && __builtin_fabsf(*angle) <= 1.7f))
            return;
        // Scope breathing can carry the displayed pitch just beyond its stop.
        // Horizontal motion remains usable there, in either direction.
        if (pitch)
            *angle = __builtin_fmaxf(lo, __builtin_fminf(hi, *angle - pitch));
    } else {
        // The game's normalized aim control spans +/-pi/2. Supply a delta at
        // the native addition, where both the pose update and its moved flag see it.
        const float *aim = (const float *)(main + (source == 1 ? 0x1265a08 : 0x12661c4));
        if (!(aim[1] >= -1.f && aim[1] <= 1.f))
            return;
        const float scale = CRM_AIM_CONTROL_GAIN * .6366197724f;
        float target = __builtin_fmaxf(-1.f, __builtin_fminf(1.f, aim[1] + pitch * scale));
        float step = target - aim[1];
        crm_weapon_pitch_delta[source] = step;
        motion.applied = (AimMotion){motion.pending.yaw, step / scale};
    }
    float yaw = *body + yaw_delta;
    if (yaw > 3.14159265f) yaw -= 6.28318531f;
    if (yaw < -3.14159265f) yaw += 6.28318531f;
    *body = yaw;
    motion.used = 1;
}

int crm_gyro_manual_input(uintptr_t main)
{
    return pending_motion(main, *(const uintptr_t *)(main + PLAYER), 1);
}

int crm_gyro_aim_active(uintptr_t main)
{
    return crm_gyro_manual_input(main);
}

void crm_gyro_view_step(const uint8_t *owner, float *yaw, float *pitch)
{
    if (motion.mode == 1 && (uintptr_t)owner == motion.aim_owner) {
        *yaw = motion.applied.yaw;
        *pitch = motion.applied.pitch;
    }
}
