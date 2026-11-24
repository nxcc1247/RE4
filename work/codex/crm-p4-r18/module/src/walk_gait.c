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

static uint8_t *next_part(uint8_t *part)
{
    return *(uint8_t **)(part + 0x108);
}

static void set_ankle(uint8_t *part, float x, float z)
{
    /* Mirror the motion decoder's local matrix translation as well as its
     * component fields. Foot height, orientation, and scale stay animated. */
    *(float *)(part + 0xa4) = *(float *)(part + 0x54) = x;
    *(float *)(part + 0xac) = *(float *)(part + 0x74) = z;
}

void crm_walk_gait(uint8_t *player, uintptr_t main, float side, float forward, int active)
{
    const uint8_t *game = *(const uint8_t **)(main + 0xb1ae08);
    if (!game || player[0x114] || player[0x115] > 2)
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
        float along = player[0x115] == 2 ? -forward : forward;
        gait.side += ((active ? side : 0.f) - gait.side) * amount;
        gait.along += ((active ? along : 1.f) - gait.along) * amount;
    }
    float lateral = __builtin_fabsf(gait.side);
    if ((lateral < .001f && __builtin_fabsf(1.f - gait.along) < .001f) ||
        !crm_locomotion_rig(player))
        return;

    uint8_t *first = *(uint8_t **)(player + 0x108);
    if (player[9] & 32)
        first += 20 * 0x1f0;
    else
        for (unsigned i = 0; i < 20; ++i)
            first = next_part(first);
    uint8_t *second = next_part(next_part(next_part(next_part(first))));
    float x0 = *(float *)(first + 0xa4), x1 = *(float *)(second + 0xa4);
    float z0 = *(float *)(first + 0xac), z1 = *(float *)(second + 0xac);
    float half_width = .5f * (x1 - x0);
    if (!(half_width > 8.f && half_width < 600.f &&
          __builtin_fabsf(z0) < 4000.f && __builtin_fabsf(z1) < 4000.f))
        return;

    float center_x = .5f * (x0 + x1), center_z = .5f * (z0 + z1);
    float half_stride = .5f * (z1 - z0);
    float cycle = player[0x115] == 2 ? -half_stride : half_stride;
    /* Step out, then close the trailing foot. Limit sideways travel around
     * an open stance so that feet never cross even on long rifle strides. */
    float excursion = cycle / (180.f + __builtin_fabsf(cycle));
    float width = half_width + lateral * (195.f - half_width) + gait.side * 130.f * excursion;
    float depth = half_stride * gait.along;
    set_ankle(first, center_x - width, center_z - depth);
    set_ankle(second, center_x + width, center_z + depth);
}

/* The movement controller already applied the camera-relative X/Z step.
 * Keep vertical root motion and let native movement own all other actors,
 * weapon actions, and sprints. x19 is the actor at this single call site. */
void crm_walk_root(const float *position, const float *delta, float *out,
                   uintptr_t main, const uint8_t *player)
{
    uint16_t state = *(const uint16_t *)(player + 0x114);
    if ((state == 0x0100 || state == 0x0200) && crm_walk_owns_stride(main, player)) {
        float y = position[1] + delta[1];
        out[0] = position[0];
        out[1] = y;
        out[2] = position[2];
        return;
    }
    typedef void (*VecAdd)(const float *, const float *, float *);
    ((VecAdd)(main + 0x28b570))(position, delta, out);
}
