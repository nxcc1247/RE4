#include <stdint.h>
#include "locomotion.h"
#include "camera.h"

/* Forward and backward walking install the equipped character's complete
 * motion set, including the upper-body clip and costume attachments. Adapt
 * its two animated ankle targets immediately before the native leg solver.
 * The IK targets here are in model space. After the solver these same fields
 * instead contain the ankle's parent-relative bind offset. */
static struct {
    const uint8_t *player, *game;
    uint32_t frame, room, generation;
    float side, along;
} gait;

static void set_ankle(uint8_t *part, float x, float z)
{
    /* Mirror the motion decoder's local matrix translation as well as its
     * component fields. Foot height, orientation, and scale stay animated. */
    *(float *)(part + 0xa4) = *(float *)(part + 0x54) = x;
    *(float *)(part + 0xac) = *(float *)(part + 0x74) = z;
}

int crm_walk_gait(uint8_t *player, uintptr_t main, float side, float forward, int active, int backward)
{
    const uint8_t *game = *(const uint8_t **)(main + 0xb1ae08);
    if (!game || player[0x114] ||
        (player[0x115] > 2 &&
         !(player[0x115] == 6 && (player[0x116] <= 2 || player[0x116] == 4)) &&
         !(player[0x115] == 11 && player[0x116] <= 2)))
        return 0;

    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    uint32_t room = *(const uint32_t *)(game + 0x5020);
    uint32_t generation = *(const uint32_t *)(main + 0xb2cc4c);
    if (gait.player != player || gait.game != game || gait.room != room ||
        gait.generation != generation || frame - gait.frame > 1) {
        gait.player = player;
        gait.game = game;
        gait.room = room;
        gait.generation = generation;
        gait.frame = frame - 1;
        gait.side = 0.f;
        gait.along = 1.f;
    }
    if (gait.frame != frame) {
        gait.frame = frame;
        float dt = *(const float *)(game + 0xa4);
        if (!(dt > 0.f && dt <= 3.f))
            return 0;
        float amount = .34f * dt / (1.f + .34f * dt);
        float along = backward ? -forward : forward;
        gait.side += ((active ? side : 0.f) - gait.side) * amount;
        gait.along += ((active ? along : 1.f) - gait.along) * amount;
    }
    float lateral = __builtin_fabsf(gait.side);
    uint8_t *ankles[2];
    if ((lateral < .001f && __builtin_fabsf(1.f - gait.along) < .001f) ||
        !crm_locomotion_rig(player, ankles))
        return 0;

    uint8_t *first = ankles[0], *second = ankles[1];
    float x0 = *(float *)(first + 0xa4), x1 = *(float *)(second + 0xa4);
    float z0 = *(float *)(first + 0xac), z1 = *(float *)(second + 0xac);
    float half_width = .5f * (x1 - x0);
    if (!(half_width > 8.f && half_width < 600.f &&
          __builtin_fabsf(z0) < 4000.f && __builtin_fabsf(z1) < 4000.f))
        return 0;

    float center_x = .5f * (x0 + x1), center_z = .5f * (z0 + z1);
    float half_stride = .5f * (z1 - z0);
    float cycle = backward ? -half_stride : half_stride;
    /* Step out, then close the trailing foot. Limit sideways travel around
     * an open stance so that feet never cross even on long rifle strides. */
    float excursion = cycle / (180.f + __builtin_fabsf(cycle));
    float width = half_width + lateral * (195.f - half_width) + gait.side * 130.f * excursion;
    float depth = half_stride * gait.along;
    set_ankle(first, center_x - width, center_z - depth);
    set_ankle(second, center_x + width, center_z + depth);
    return 1;
}

/* The leg clip starts at joint 17. Joint 1 is its sibling under the model
 * root and carries the upper-body weapon pose (chest, arms and hands).
 * Shift that branch at the cadence of the feet, before world-space FK. */
static struct {
    const uint8_t *player, *joint;
    float base[12], applied[12];
} sway;

static uint8_t *upper_root(const uint8_t *player)
{
    uint8_t *root = *(uint8_t **)(player + 0x108);
    if (!root || player[0x11a] < 26)
        return 0;
    uint8_t *spine = player[9] & 32 ? root + 0x1f0 : *(uint8_t **)(root + 0x108);
    return spine && *(uint8_t **)(spine + 0x78) == root ? spine : 0;
}

void crm_clear_reload_sway(const uint8_t *player)
{
    if (!player || player != sway.player)
        return;
    sway.player = 0;
    uint8_t *spine = upper_root(player);
    if (!spine || spine != sway.joint)
        return;
    float *pose = (float *)(spine + 0x48);
    for (int i = 0; i < 12; ++i)
        if (pose[i] != sway.applied[i])
            return; /* Native decoder has already supplied a fresh pose. */
    for (int i = 0; i < 12; ++i)
        pose[i] = sway.base[i];
}

void crm_weapon_weight_shift(uint8_t *player, const uint8_t *layer, int valid_stride)
{
    crm_clear_reload_sway(player);
    if (!valid_stride)
        return;
    float phase = *(const float *)(layer + 0x18);
    float blend = *(const float *)(layer + 0x1c);
    if (!(phase >= 0.f && phase < 1.f && blend >= 0.f && blend <= 1.f) ||
        *(uint8_t *const *)layer != player)
        return;
    uint8_t *spine = upper_root(player);
    float weight = blend * gait.side;
    if (!spine || gait.player != player || __builtin_fabsf(weight) < .001f)
        return;
    float *pose = (float *)(spine + 0x48);
    for (int i = 0; i < 12; ++i)
        sway.base[i] = pose[i];
    float swing = crm_sinf(6.2831853f * phase);
    float roll = weight * (.028f + .043f*swing);
    float sn = crm_sinf(roll), cs = crm_cosf(roll);
    for (int j = 0; j < 3; ++j) {
        float x = sway.base[j], y = sway.base[4+j];
        pose[j] = cs*x - sn*y;
        pose[4+j] = sn*x + cs*y;
    }
    pose[3] = sway.base[3] + weight*(12.f + 24.f*swing);
    pose[7] = sway.base[7] - 8.f*__builtin_fabsf(weight)*(1.f - swing*swing);
    for (int i = 0; i < 12; ++i)
        sway.applied[i] = pose[i];
    sway.player = player;
    sway.joint = spine;
}

/* Walking and reloading apply their camera-relative step before root motion.
 * Keep the clip's vertical displacement for slopes and steps. The original
 * vector addition handles all movement outside those two controllers. */
void crm_walk_root(const float *position, const float *delta, float *out,
                   uintptr_t main, const uint8_t *player)
{
    uint16_t state = *(const uint16_t *)(player + 0x114);
    if (state == 0x0300 && crm_sprint_root(main, player, position, delta, out))
        return;
    if ((state == 0x0100 || state == 0x0200 || state == 0x0600 || state == 0x0b00) &&
        crm_walk_owns_stride(main, player)) {
        float y = position[1] + delta[1];
        out[0] = position[0];
        out[1] = y;
        out[2] = position[2];
        return;
    }
    typedef void (*VecAdd)(const float *, const float *, float *);
    ((VecAdd)(main + 0x28b570))(position, delta, out);
}
