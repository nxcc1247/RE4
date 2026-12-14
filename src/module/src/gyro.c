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
    SDK_SENSOR_STATES = 0x4da260,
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

#define GYRO_TWO_PI            6.28318530718f
#define GYRO_DEADZONE_RAD_S    0.00872664626f /* 0.50 deg/s soft deadzone */
#define GYRO_MAX_RATE_TURNS_S  8.f
#define GYRO_BATCH_MAX         16
#define GYRO_FILTER_CAP        16
#define GYRO_FILTER_WINDOW_NS  10000000ULL    /* 10 ms 2-tap averaging window */
#define GYRO_MAX_SAMPLE_DT_NS  50000000ULL    /* 50 ms max single-sample interval */
#define GYRO_RING_CAP          64
#define GYRO_RESAMPLE_LAG_NS   10000000.0     /* 10 ms CPU-clock lookback cushion */
#define GYRO_RESAMPLE_DRIFT_NS 100000000.0    /* 100 ms max clock drift before reset */
#define GYRO_MAX_FRAME_SPAN_NS 100000000ULL   /* 100 ms max total sensor time per frame */
#define GYRO_PLL_GAIN          0.03           /* Gentle drift tracking for MEMS crystals */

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
typedef uint32_t (*SamplesFn)(int *, MotionSample *, int, const uint32_t *);
typedef struct { float yaw, pitch; } AimMotion;

typedef struct {
    uint64_t time_ns;
    float yaw, pitch;
} FilterPoint;

typedef struct {
    uint64_t time_ns;
    double yaw, pitch;
} CumPoint;

static MotionSample sample_buf[GYRO_BATCH_MAX];

static struct {
    uintptr_t sdk, aim_owner;
    uint32_t id, style, handle;
    int started, mode, used, warming;
    unsigned idle_polls;
    enum CrmCampaign campaign;
    AimMotion pending, applied;
} motion;

// 10 ms sensor-time 2-tap averaging filter (spectral null at 50 Hz, 5 ms group delay).
static struct {
    FilterPoint pts[GYRO_FILTER_CAP];
    uint64_t last_seq;
    uint64_t total_time_ns;
    uint32_t count;
    uint8_t has_seq;
} gyro_filter;

// 64-entry double-precision cumulative-angle ring buffer resampled at uniform frame time.
static struct {
    CumPoint ring[GYRO_RING_CAP];
    uint32_t head;
    uint32_t count;
    uint64_t sensor_time_ns;
    uint64_t frame_span_ns;
    uint64_t clock_tick_origin;
    double clock_sensor_origin;
    double emitted_yaw;
    double emitted_pitch;
    uint8_t clock_synced;
    uint8_t has_new_data;
} gyro_resampler;

// Track steady stationary pitch bias and Eden zero-rate gravity tilts without
// gating normal slow pitch motion.
static struct {
    float offset, gy, gz, first_rate, accumulated, seconds, fine_motion;
    float prev_y, prev_z, tilt_rate, peak_tilt;
    float net_tilt, tilt_travel, observed_time;
} pitch_zero;

// One delta for each native pitch consumer, cleared at the next sample.
__attribute__((visibility("hidden"))) float crm_weapon_pitch_delta[2];

static inline uint64_t read_cntpct(void)
{
    uint64_t value;
    __asm__ volatile("mrs %0, cntpct_el0" : "=r"(value));
    return value;
}

static inline double read_ns_per_tick(void)
{
    uint64_t freq;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(freq));
    if (freq >= 1000000ULL && freq <= 1000000000ULL)
        return 1.e9 / (double)freq;
    return 1.e9 / 19200000.0;
}

static void reset_resampler(void)
{
    gyro_resampler.head = 0;
    gyro_resampler.count = 0;
    gyro_resampler.sensor_time_ns = 0ULL;
    gyro_resampler.frame_span_ns = 0ULL;
    gyro_resampler.clock_tick_origin = 0ULL;
    gyro_resampler.clock_sensor_origin = 0.0;
    gyro_resampler.emitted_yaw = 0.0;
    gyro_resampler.emitted_pitch = 0.0;
    gyro_resampler.clock_synced = 0;
    gyro_resampler.has_new_data = 0;
}

static void reset_filter(void)
{
    gyro_filter.last_seq = 0ULL;
    gyro_filter.total_time_ns = 0ULL;
    gyro_filter.count = 0;
    gyro_filter.has_seq = 0;
}

static void reset_pitch_window(void)
{
    pitch_zero.fine_motion = pitch_zero.seconds = 0.f;
    pitch_zero.prev_y = pitch_zero.prev_z = pitch_zero.tilt_rate = 0.f;
    pitch_zero.net_tilt = pitch_zero.tilt_travel = pitch_zero.observed_time = 0.f;
}

static void reset_pipeline(void)
{
    reset_filter();
    reset_resampler();
    reset_pitch_window();
}

static uintptr_t sdk_base(uintptr_t main)
{
    uintptr_t style = *(const uintptr_t *)(main + SDK_STYLE_IMPORT);
    if (style < SDK_GET_STYLE || (style & 0xfff) != (SDK_GET_STYLE & 0xfff))
        return 0;
    if (*(const uint32_t *)style != 0xd10083ff)
        return 0;
    uintptr_t sdk = style - SDK_GET_STYLE;
    if (*(const uint32_t *)(sdk + SDK_SENSOR_HANDLES) != 0xd0003150 ||
        *(const uint32_t *)(sdk + SDK_SENSOR_STATE + 0xc) != 0xd61f0220 ||
        *(const uint32_t *)(sdk + SDK_SENSOR_STATES + 0xc) != 0xd61f0220)
        return 0;
    return sdk;
}

static void stop_sensor(void)
{
    if (motion.started)
        ((SensorFn)(motion.sdk + SDK_SENSOR_STOP))(&motion.handle);
    motion.started = 0;
    reset_pipeline();
    pitch_zero.offset = 0.f;
    pitch_zero.gy = pitch_zero.gz = pitch_zero.first_rate = 0.f;
    pitch_zero.accumulated = 0.f;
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

static float soft_deadzone(float rate_rad_s)
{
    float mag = __builtin_fabsf(rate_rad_s) - GYRO_DEADZONE_RAD_S;
    return mag > 0.f ? __builtin_copysignf(mag, rate_rad_s) : 0.f;
}

static float pitch_rate_turns(const MotionSample *sample, float dt, int *from_gravity)
{
    *from_gravity = 0;
    const float raw = sample->rate[0];
    float gy = sample->acceleration[1], gz = sample->acceleration[2];
    float yz2 = gy*gy + gz*gz, g2 = yz2 + sample->acceleration[0]*sample->acceleration[0];
    // Fade out any learned stationary bias on fast turns where hardware sensors
    // drop their idle offset.
    float weight = __builtin_fminf(1.f, __builtin_fmaxf(0.f, (.025f - __builtin_fabsf(raw)) / .007f));
    float corrected = raw == 0.f ? 0.f : raw - pitch_zero.offset * weight;
    if (!(g2 > .90f && g2 < 1.10f && yz2 > .64f && dt > .0001f &&
          __builtin_fabsf(sample->rate[1]) < .02f && __builtin_fabsf(sample->rate[2]) < .02f &&
          __builtin_fabsf(raw) < .025f)) {
        reset_pitch_window();
        return corrected;
    }
    float inv = 1.f / __builtin_sqrtf(yz2);
    gy *= inv;
    gz *= inv;
    float step = pitch_zero.prev_z*gy - pitch_zero.prev_y*gz;
    float tilt_rate = step / (GYRO_TWO_PI * dt);
    if (__builtin_fabsf(tilt_rate) > (raw == 0.f ? .016f : .035f)) {
        reset_pitch_window();
        step = tilt_rate = 0.f;
    }
    pitch_zero.prev_y = gy;
    pitch_zero.prev_z = gz;
    pitch_zero.tilt_rate += (tilt_rate - pitch_zero.tilt_rate) * (dt / (.06f + dt));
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
            float missing = __builtin_fabsf(pitch_zero.accumulated - pitch_zero.offset*pitch_zero.seconds);
            if ((!result && at_rest) || missing > (1.5f/360.f)) {
                pitch_zero.offset = mean;
                corrected = raw == 0.f ? 0.f : raw - pitch_zero.offset * weight;
            }
        }
        pitch_zero.seconds = 0.f;
    }
    if (raw == 0.f) {
        // Only fall back to gravity tilt when the source quantizes slow rates to exact zero.
        if (step == 0.f || pitch_zero.fine_motion == 0.f)
            return 0.f;
        *from_gravity = 1;
        return pitch_zero.tilt_rate;
    }
    return corrected;
}

static float yaw_rate_turns(const MotionSample *sample, uint32_t style)
{
    // Project rotations onto vertical even when the controller is tilted.
    // The nominal axis supplies a stable sign for each controller orientation.
    float gy = sample->acceleration[1], gz = sample->acceleration[2];
    float norm = gy*gy + gz*gz;
    float yaw_rate = sample->rate[style == 2 ? 1 : 2];
    float nominal = style == 2 ? gy : gz;
    if (norm > .49f && norm < 1.69f && __builtin_fabsf(nominal) > .20f)
        yaw_rate = (gy*sample->rate[1] + gz*sample->rate[2]) *
                   __builtin_copysignf(1.f / __builtin_sqrtf(norm), nominal);
    return yaw_rate;
}

static int filter_push(uint64_t seq, uint64_t dt_ns, float yaw_rad_s, float pitch_rad_s,
                       int pitch_from_gravity, float *out_dyaw, float *out_dpitch)
{
    if (!gyro_filter.has_seq) {
        gyro_filter.last_seq = seq;
        gyro_filter.pts[0] = (FilterPoint){0ULL, yaw_rad_s, pitch_rad_s};
        gyro_filter.total_time_ns = 0ULL;
        gyro_filter.count = 1;
        gyro_filter.has_seq = 1;
        return 0;
    }
    if (dt_ns == 0ULL || dt_ns > GYRO_MAX_SAMPLE_DT_NS) {
        reset_pipeline();
        return 0;
    }
    gyro_filter.last_seq = seq;
    uint64_t now_t = gyro_filter.total_time_ns + dt_ns;
    if (now_t < gyro_filter.total_time_ns) {
        reset_pipeline();
        return 0;
    }
    gyro_filter.total_time_ns = now_t;
    uint64_t target_t = now_t > GYRO_FILTER_WINDOW_NS ? now_t - GYRO_FILTER_WINDOW_NS : 0ULL;
    while (gyro_filter.count > 1 && gyro_filter.pts[1].time_ns <= target_t) {
        for (uint32_t i = 1; i < gyro_filter.count; ++i)
            gyro_filter.pts[i - 1] = gyro_filter.pts[i];
        gyro_filter.count--;
    }
    if (gyro_filter.count >= GYRO_FILTER_CAP) {
        reset_pipeline();
        return 0;
    }
    gyro_filter.pts[gyro_filter.count++] = (FilterPoint){now_t, yaw_rad_s, pitch_rad_s};
    if (now_t < GYRO_FILTER_WINDOW_NS || gyro_filter.count < 2)
        return 0;

    uint64_t t0 = gyro_filter.pts[0].time_ns;
    uint64_t t1 = gyro_filter.pts[1].time_ns;
    float frac = t1 > t0 ? ((float)(target_t - t0) / (float)(t1 - t0)) : 0.f;
    float yaw_delayed = gyro_filter.pts[0].yaw + (gyro_filter.pts[1].yaw - gyro_filter.pts[0].yaw) * frac;
    float pitch_delayed = gyro_filter.pts[0].pitch + (gyro_filter.pts[1].pitch - gyro_filter.pts[0].pitch) * frac;
    float yaw_avg = 0.5f * (yaw_delayed + yaw_rad_s);
    float pitch_avg = 0.5f * (pitch_delayed + pitch_rad_s);

    float yaw_out = soft_deadzone(yaw_avg);
    float pitch_out = pitch_from_gravity ? pitch_avg : soft_deadzone(pitch_avg);
    float dt_s = (float)dt_ns * 1.e-9f;
    *out_dyaw = yaw_out * dt_s;
    *out_dpitch = pitch_out * dt_s;
    return 1;
}

static void resampler_push(uint64_t dt_ns, float dyaw, float dpitch)
{
    if (dt_ns == 0ULL || dt_ns > GYRO_MAX_SAMPLE_DT_NS ||
        !(__builtin_fabsf(dyaw) < 100.f && __builtin_fabsf(dpitch) < 100.f)) {
        reset_resampler();
        return;
    }
    if (gyro_resampler.frame_span_ns + dt_ns > GYRO_MAX_FRAME_SPAN_NS) {
        reset_resampler();
        return;
    }
    uint64_t next_t = gyro_resampler.sensor_time_ns + dt_ns;
    if (next_t < gyro_resampler.sensor_time_ns) {
        reset_resampler();
        return;
    }
    if (gyro_resampler.count == 0) {
        gyro_resampler.ring[0] = (CumPoint){0ULL, 0.0, 0.0};
        gyro_resampler.ring[1] = (CumPoint){dt_ns, (double)dyaw, (double)dpitch};
        gyro_resampler.head = 0;
        gyro_resampler.count = 2;
        gyro_resampler.sensor_time_ns = dt_ns;
        gyro_resampler.frame_span_ns = dt_ns;
        gyro_resampler.emitted_yaw = 0.0;
        gyro_resampler.emitted_pitch = 0.0;
        gyro_resampler.has_new_data = 1;
        return;
    }
    if (gyro_resampler.count >= GYRO_RING_CAP) {
        reset_resampler();
        return;
    }
    uint32_t tail = (gyro_resampler.head + gyro_resampler.count - 1u) & (GYRO_RING_CAP - 1u);
    uint32_t next = (gyro_resampler.head + gyro_resampler.count) & (GYRO_RING_CAP - 1u);
    gyro_resampler.ring[next] = (CumPoint){
        next_t,
        gyro_resampler.ring[tail].yaw + (double)dyaw,
        gyro_resampler.ring[tail].pitch + (double)dpitch,
    };
    gyro_resampler.count++;
    gyro_resampler.sensor_time_ns = next_t;
    gyro_resampler.frame_span_ns += dt_ns;
    gyro_resampler.has_new_data = 1;
}

static int resampler_consume(uint64_t now_tick, double ns_per_tick, int use_clock_resample,
                             float *out_yaw, float *out_pitch)
{
    gyro_resampler.frame_span_ns = 0ULL;
    if (!gyro_resampler.has_new_data || gyro_resampler.count <= 1) {
        gyro_resampler.has_new_data = 0;
        return 0;
    }
    gyro_resampler.has_new_data = 0;

    double latest_t = (double)gyro_resampler.sensor_time_ns;
    double t_target = latest_t;
    if (use_clock_resample) {
        double t_now_est;
        if (!gyro_resampler.clock_synced) {
            gyro_resampler.clock_tick_origin = now_tick;
            gyro_resampler.clock_sensor_origin = latest_t;
            gyro_resampler.clock_synced = 1;
            t_now_est = latest_t;
        } else {
            double elapsed_cpu_ns = (double)(now_tick - gyro_resampler.clock_tick_origin) * ns_per_tick;
            t_now_est = gyro_resampler.clock_sensor_origin + elapsed_cpu_ns;
            double drift = latest_t - t_now_est;
            if (!(__builtin_fabs(drift) <= GYRO_RESAMPLE_DRIFT_NS)) {
                reset_resampler();
                return 0;
            }
            // Gently track controller/host crystal mismatch so long aim holds
            // stay centered in the 10 ms lookback cushion without resetting.
            double nudge = drift * GYRO_PLL_GAIN;
            gyro_resampler.clock_sensor_origin += nudge;
            t_now_est += nudge;
        }
        t_target = t_now_est - GYRO_RESAMPLE_LAG_NS;
        if (t_target < 0.0)
            t_target = 0.0;
        if (t_target > latest_t)
            t_target = latest_t;
    }

    while (gyro_resampler.count > 1) {
        uint32_t next = (gyro_resampler.head + 1u) & (GYRO_RING_CAP - 1u);
        if ((double)gyro_resampler.ring[next].time_ns > t_target)
            break;
        gyro_resampler.head = next;
        gyro_resampler.count--;
    }

    CumPoint p0 = gyro_resampler.ring[gyro_resampler.head];
    double cum_yaw = p0.yaw;
    double cum_pitch = p0.pitch;
    if (gyro_resampler.count > 1 && t_target > (double)p0.time_ns) {
        CumPoint p1 = gyro_resampler.ring[(gyro_resampler.head + 1u) & (GYRO_RING_CAP - 1u)];
        uint64_t span = p1.time_ns - p0.time_ns;
        if (span > 0ULL) {
            double alpha = (t_target - (double)p0.time_ns) / (double)span;
            if (alpha < 0.0) alpha = 0.0;
            if (alpha > 1.0) alpha = 1.0;
            cum_yaw = p0.yaw + (p1.yaw - p0.yaw) * alpha;
            cum_pitch = p0.pitch + (p1.pitch - p0.pitch) * alpha;
        }
    }

    float dyaw = (float)(cum_yaw - gyro_resampler.emitted_yaw);
    float dpitch = (float)(cum_pitch - gyro_resampler.emitted_pitch);
    if (!(__builtin_fabsf(dyaw) < 100.f && __builtin_fabsf(dpitch) < 100.f)) {
        reset_resampler();
        return 0;
    }
    gyro_resampler.emitted_yaw = cum_yaw;
    gyro_resampler.emitted_pitch = cum_pitch;
    *out_yaw = dyaw;
    *out_pitch = dpitch;
    return 1;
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
        reset_pipeline();
        motion.warming = motion.mode = 0;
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
        reset_pipeline();
    motion.warming = warming;
    motion.mode = mode;
    motion.aim_owner = player;
    if (!mode && !warming) {
        if (motion.started && (!(crm_settings_word & 1u) || ++motion.idle_polls >= 90))
            stop_sensor();
        else if (gyro_filter.has_seq || gyro_resampler.count)
            reset_pipeline();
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

    uint64_t now_tick = read_cntpct();
    double ns_per_tick = read_ns_per_tick();
    int count = 0;
    if (((SamplesFn)(motion.sdk + SDK_SENSOR_STATES))(&count, sample_buf, GYRO_BATCH_MAX, &motion.handle) ||
        count <= 0 || count > GYRO_BATCH_MAX) {
        reset_pipeline();
        return;
    }

    float elapsed = game ? *(const float *)(game + 0xa4) : 0.0f;
    if (gyro_filter.has_seq && sample_buf[0].sequence < gyro_filter.last_seq)
        reset_pipeline();

    int new_no_ts = 0;
    for (int i = count - 1; i >= 0; --i) {
        if (!gyro_filter.has_seq || sample_buf[i].sequence > gyro_filter.last_seq) {
            if (sample_buf[i].interval_ns == 0ULL)
                new_no_ts++;
        }
    }
    uint64_t fallback_dt_ns = 0ULL;
    if (new_no_ts > 0 && elapsed > 0.0f && elapsed <= 3.0f) {
        int divisor = (!gyro_filter.has_seq && new_no_ts > 1) ? (new_no_ts - 1) : new_no_ts;
        double per = ((double)elapsed * (1.e9 / 30.0)) / (double)divisor;
        if (per >= 1.0 && per <= (double)GYRO_MAX_SAMPLE_DT_NS)
            fallback_dt_ns = (uint64_t)(per + 0.5);
    }

    int used_hw_ts = 0;
    // nn::hid returns newest state at index 0 and oldest at count - 1.
    for (int i = count - 1; i >= 0; --i) {
        const MotionSample *s = &sample_buf[i];
        if (gyro_filter.has_seq && s->sequence <= gyro_filter.last_seq)
            continue;
        if (!(s->attributes & 1u) ||
            !(__builtin_fabsf(s->rate[0]) <= GYRO_MAX_RATE_TURNS_S &&
              __builtin_fabsf(s->rate[1]) <= GYRO_MAX_RATE_TURNS_S &&
              __builtin_fabsf(s->rate[2]) <= GYRO_MAX_RATE_TURNS_S)) {
            reset_pipeline();
            continue;
        }
        uint64_t dt_ns = 0ULL;
        if (gyro_filter.has_seq) {
            uint64_t gap = s->sequence - gyro_filter.last_seq;
            if (s->interval_ns > 0ULL) {
                if (s->interval_ns > GYRO_MAX_SAMPLE_DT_NS ||
                    gap > GYRO_MAX_SAMPLE_DT_NS / s->interval_ns) {
                    reset_pipeline();
                    continue;
                }
                dt_ns = s->interval_ns * gap;
                used_hw_ts = 1;
            } else {
                if (gap > 32ULL || fallback_dt_ns == 0ULL) {
                    reset_pipeline();
                    continue;
                }
                dt_ns = fallback_dt_ns;
            }
        }
        float yaw_t = yaw_rate_turns(s, style);
        int from_gravity = 0;
        float pitch_t = pitch_rate_turns(s, (float)dt_ns * 1.e-9f, &from_gravity);
        if (!(__builtin_fabsf(yaw_t) <= GYRO_MAX_RATE_TURNS_S &&
              __builtin_fabsf(pitch_t) <= GYRO_MAX_RATE_TURNS_S)) {
            reset_pipeline();
            continue;
        }
        float dyaw = 0.f, dpitch = 0.f;
        if (filter_push(s->sequence, dt_ns, yaw_t * GYRO_TWO_PI, pitch_t * GYRO_TWO_PI,
                        from_gravity, &dyaw, &dpitch))
            resampler_push(dt_ns, dyaw, dpitch);
    }

    float out_yaw = 0.f, out_pitch = 0.f;
    if (!resampler_consume(now_tick, ns_per_tick, used_hw_ts, &out_yaw, &out_pitch))
        return;
    if (!mode || !(elapsed > 0.0f && elapsed <= 3.0f))
        return;
    float sens = (float)crm_sensitivity(crm_settings_word) / CRM_SENSITIVITY_DEFAULT;
    motion.pending = (AimMotion){ out_yaw * sens, out_pitch * sens };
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
