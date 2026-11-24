#include <stdint.h>
#include "camera.h"
#include "campaign.h"

/* Called under the ordinary movement input lock. Only the body turn rate
 * changes. The original handler still commits the yaw, selects the walking
 * clip, applies analog speed and resolves the player's collision. */
static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, frame;
    float velocity;
} walk_turn;

float crm_walk_step(const uint8_t *player, const uint8_t *game, uintptr_t main,
                    float error, float dt, float native_step)
{
    if (!crm_campaign(game) || !(dt > 0.f && dt <= 3.f))
        return native_step;
    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    uint32_t generation = *(const uint32_t *)(main + 0xb2cc4c);
    uint32_t room = *(const uint32_t *)(game + 0x5020);
    float speed = 0.f;
    if (walk_turn.player == player && walk_turn.game == game && walk_turn.room == room &&
        walk_turn.generation == generation && frame - walk_turn.frame == 1 &&
        walk_turn.velocity * error > 0.f)
        speed = __builtin_fabsf(walk_turn.velocity);
    /* Radians per 30 Hz game tick. The stopping-speed bound eases the last
     * few degrees; a short input or a reversing stick can steer immediately. */
    const float acceleration = .09f;
    float distance = __builtin_fabsf(error);
    float desired = __builtin_fminf(.30f, __builtin_sqrtf(2.f * acceleration * distance));
    float change = acceleration * dt;
    float next = __builtin_fmaxf(speed - change, __builtin_fminf(speed + change, desired));
    float step = .5f * (speed + next) * dt;
    walk_turn.player = player;
    walk_turn.game = game;
    walk_turn.room = room;
    walk_turn.generation = generation;
    walk_turn.frame = frame;
    walk_turn.velocity = step >= distance ? 0.f : __builtin_copysignf(next, error);
    return __builtin_copysignf(__builtin_fminf(step, distance), error);
}

/* After the camera gives control back, its free-orbit owner may still be
 * empty for a poll. A valid last rendered view can steer this walk without
 * changing any camera state or passing the backward stick to tank controls. */
int crm_walk_view(const uint8_t *game, const int32_t *stick, float *angles)
{
    if (!crm_campaign(game) || (!stick[0] && !stick[1]))
        return 0;
    const float *m = (const float *)(game + 0xa8);
    float flat = m[2]*m[2] + m[10]*m[10];
    float norm = flat + m[6]*m[6];
    if (!(flat > .0001f && norm > .98f && norm < 1.02f))
        return 0;
    angles[0] = crm_atan2f(-m[2], -m[10]);
    angles[1] = crm_atan2f((float)stick[0], (float)stick[1]);
    return 1;
}
