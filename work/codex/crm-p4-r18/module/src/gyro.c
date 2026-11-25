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
    PLAYER = 0x113b398,
    CAMERA_MODE = 0x113176c,
    SCOPE_CAMERA = 0x1131ec8,
    CAMERA_AIM = 0x0a,
    CAMERA_RIFLE_SCOPE = 0x10,
    SCOPE_TRANSITION = 0x178,
    CURRENT_BUTTONS = 0x124ec50,
    PREVIOUS_BUTTONS = 0x124ec48,
    CONTROLLER_PORT = 0x113e05c,
    GAME = 0xb1ae08,
};

typedef struct {
    uint64_t timestamp, sequence;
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
    enum CrmCampaign campaign;
    AimMotion pending;
} motion;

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
    return magnitude >= 0.004f && magnitude <= 8.0f ? rate : 0.0f;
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
    if (phase == 1) {
        uint8_t substate = *(const uint8_t *)(player + 0x117);
        if (mode == 2 || substate == 1 ||
            (substate >= 2 && substate <= 4 && crm_bow_owner(main, game, (const uint8_t *)player)))
            return mode;
    }
    // Firing may keep an established aim. A transition cannot start one.
    return phase == 2 && motion.mode == mode && motion.aim_owner == player ? mode : 0;
}

// Run before the game's aiming update. The only output is private, frame-local motion.
void crm_gyro_sample(uintptr_t main)
{
    motion.pending = (AimMotion){0};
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
        if (!(crm_settings_word & 1u))
            stop_sensor();
        return;
    }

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
    if (!mode || !seeded || sample.sequence <= previous)
        return;

    float elapsed = game ? *(const float *)(game + 0xa4) : 0.0f;
    if (!(elapsed > 0.0f && elapsed <= 3.0f))
        return;
    motion.pending = (AimMotion){
        usable_rate(sample.rate[style == 2 ? 1 : 2]),
        usable_rate(sample.rate[0]),
    };
}

void crm_gyro_report(float result[3])
{
    result[0] = motion.pending.yaw * 1000.f;
    result[1] = motion.pending.pitch * 1000.f;
    result[2] = (float)motion.started;
}

typedef struct {
    int32_t x, y;
    uint32_t other[4];
} RightStick;

static RightStick aim_stick;

static int32_t combine_axis(int32_t physical, float rate)
{
    if (rate == 0.0f)
        return physical;
    float gain = (240.0f / CRM_SENSITIVITY_DEFAULT) * crm_sensitivity(crm_settings_word);
    float mapped = (float)physical + rate * gain;
    if (mapped <= -63.0f)
        return -63;
    if (mapped >= 63.0f)
        return 63;
    return (int32_t)(mapped + (mapped < 0.0f ? -0.5f : 0.5f));
}

const RightStick *crm_gyro_stick(const RightStick *native, uintptr_t main,
                                uintptr_t owner, int mode)
{
    uintptr_t player = owner;
    // Both ordinary weapon input paths arrive here even with motion disabled.
    if (mode == 1 && native)
        crm_center_gun_stance(main, (uint8_t *)owner);
    if (mode == 2) {
        if (*(const uintptr_t *)(main + SCOPE_CAMERA) != owner)
            return native;
        player = *(const uintptr_t *)(main + PLAYER);
    }
    if (!native || motion.used || motion.mode != mode || motion.aim_owner != player ||
        motion.campaign != crm_campaign(*(const void *const *)(main + GAME)) ||
        aim_mode(main, player) != mode)
        return native;

    // Map a rate of about a quarter turn per second to full stick travel.
    // The native consumers apply the game's inversion setting to this input.
    int32_t x = combine_axis(native->x, -motion.pending.yaw);
    int32_t y = combine_axis(native->y, motion.pending.pitch);
    if (x == native->x && y == native->y)
        return native;

    motion.used = 1;
    aim_stick = *native;
    aim_stick.x = x;
    aim_stick.y = y;
    return &aim_stick;
}

// The weapon calibration and shoulder camera check manual input at different
// points in the frame. Both need the same decision, including before the
// native stick consumer runs. An early query never consumes motion.
int crm_gyro_manual_input(uintptr_t main)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    uintptr_t player = *(const uintptr_t *)(main + PLAYER);
    if (!crm_gun_playable_rig((const uint8_t *)game) ||
        motion.campaign != crm_campaign((const void *)game) || motion.mode != 1 ||
        motion.aim_owner != player || aim_mode(main, player) != 1)
        return 0;
    if (motion.used)
        return aim_stick.x || aim_stick.y;
    return combine_axis(0, -motion.pending.yaw) || combine_axis(0, motion.pending.pitch);
}

int crm_gyro_aim_active(uintptr_t main)
{
    if (motion.used) {
        uintptr_t player = *(const uintptr_t *)(main + PLAYER);
        return (aim_stick.x || aim_stick.y) && motion.aim_owner == player &&
               motion.campaign == crm_campaign(*(const void *const *)(main + GAME)) &&
               aim_mode(main, player) == 1;
    }
    return crm_gyro_manual_input(main);
}
