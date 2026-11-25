#include <stdint.h>
#include "locomotion.h"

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

void crm_walk_gait(uint8_t *player, uintptr_t main, float side, float forward, int active, int backward)
{
    const uint8_t *game = *(const uint8_t **)(main + 0xb1ae08);
    if (!game || player[0x114] || (player[0x115] > 2 && !(player[0x115] == 6 && player[0x116] == 4)))
        return;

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
            return;
        float amount = .34f * dt / (1.f + .34f * dt);
        float along = backward ? -forward : forward;
        gait.side += ((active ? side : 0.f) - gait.side) * amount;
        gait.along += ((active ? along : 1.f) - gait.along) * amount;
    }
    float lateral = __builtin_fabsf(gait.side);
    uint8_t *ankles[2];
    if ((lateral < .001f && __builtin_fabsf(1.f - gait.along) < .001f) ||
        !crm_locomotion_rig(player, ankles))
        return;

    uint8_t *first = ankles[0], *second = ankles[1];
    float x0 = *(float *)(first + 0xa4), x1 = *(float *)(second + 0xa4);
    float z0 = *(float *)(first + 0xac), z1 = *(float *)(second + 0xac);
    float half_width = .5f * (x1 - x0);
    if (!(half_width > 8.f && half_width < 600.f &&
          __builtin_fabsf(z0) < 4000.f && __builtin_fabsf(z1) < 4000.f))
        return;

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
}

/* Walking and reloading apply their camera-relative step before root motion.
 * Keep the clip's vertical displacement for slopes and steps. The original
 * vector addition handles all movement outside those two controllers. */
void crm_walk_root(const float *position, const float *delta, float *out,
                   uintptr_t main, const uint8_t *player)
{
    uint16_t state = *(const uint16_t *)(player + 0x114);
    if ((state == 0x0100 || state == 0x0200 || state == 0x0600) && crm_walk_owns_stride(main, player)) {
        float y = position[1] + delta[1];
        out[0] = position[0];
        out[1] = y;
        out[2] = position[2];
        return;
    }
    typedef void (*VecAdd)(const float *, const float *, float *);
    ((VecAdd)(main + 0x28b570))(position, delta, out);
}
