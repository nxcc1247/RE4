#include <stdint.h>
#include "camera.h"
#include "campaign.h"
#include "locomotion.h"

/* The pad polls before motion and IK. Bind a step to that poll and actor, so
 * pausing, changing rooms or starting a weapon action cancels it immediately. */
static struct {
    const uint8_t *player, *game;
    uint32_t frame, room, generation, last_move;
    int axes[3];  /* canonical stick pair followed by the SDK speed-bonus flag */
} walk;
static _Alignas(16) uint8_t walk_legs[0x380];

int crm_strafe_input(uintptr_t main, const uint8_t *player, const uint8_t *game)
{
    const int *axes = (const int *)(main + 0xb2c7b0);
    int x = axes[0], y = axes[1];
    if (!crm_campaign(game) || !crm_ada_controls_available(game) ||
        !*(const uintptr_t *)(main + 0xb2c7a0) || !*(const uintptr_t *)(main + 0xb2c7e8))
        return 0;
    /* The radial dead zone was already applied. Keep the ordinary forward
     * and backward clips when the stick is essentially on their axis. */
    int sideways = __builtin_abs(x) * 12 > __builtin_abs(y);
    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    uint32_t room = *(const uint32_t *)(game + 0x5020);
    uint32_t generation = *(const uint32_t *)(main + 0xb2cc4c);
    if (walk.player != player || walk.game != game || walk.room != room ||
        walk.generation != generation || frame - walk.frame > 1) {
        *(uintptr_t *)walk_legs = 0;
        walk.last_move = frame - 1;
    }
    walk.player = player;
    walk.game = game;
    walk.frame = frame;
    walk.room = room;
    walk.generation = generation;
    walk.axes[0] = sideways ? x : 0;
    walk.axes[1] = sideways ? y : 0;
    return sideways;
}

void crm_walk_motion(int action, uintptr_t main, uint8_t *player)
{
    typedef void (*Dispatch)(int, uintptr_t, uint8_t *);
    typedef void (*Motion)(uint8_t *, const uint8_t *, const int *, uintptr_t, uint32_t, const float *);
    typedef void (*Layer)(uint8_t *, uintptr_t, void *, unsigned);
    const uint8_t *game = walk.game;
    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    if (!player || player != walk.player || player != *(uint8_t **)(main + 0x113b398) ||
        frame != walk.frame || game != *(uint8_t **)(main + 0xb1ae08) ||
        !crm_ada_controls_available(game) || walk.room != *(const uint32_t *)(game + 0x5020) ||
        walk.generation != *(const uint32_t *)(main + 0xb2cc4c) ||
        *(const uint64_t *)(main + 0x124ec50) & 0x850 ||
        player[0x114] || player[0x115] > 4) {
        Dispatch original = *(Dispatch *)(main + 0xb2c7a8);
        original(action, main, player);
        return;
    }
    int active = walk.axes[0] != 0;
    if (action == 1 && active && walk.last_move != frame) {
        walk.last_move = frame;
        float heading = *(const float *)(player + 0xb4);
        if (!(__builtin_fabsf(heading) <= 16.f))
            return;
        float forward[] = {crm_sinf(heading), crm_cosf(heading)};
        uintptr_t sdk = *(uintptr_t *)(main + 0xb2c7a0);
        if (sdk)
            ((Motion)(sdk + 0x404))(player, game, walk.axes, main + 0x2b86a0, 0x42680000, forward);
    } else if (action == 3 && (active || *(uintptr_t *)walk_legs)) {
        uintptr_t rtld = *(uintptr_t *)(main + 0xb2c7e8);
        if (rtld && crm_locomotion_rig(player)) {
            ((Layer)(rtld + 0xdc))(player, main, walk_legs, active ? 3 : 1);
            if (!active && *(float *)(walk_legs + 0x1c) == 0.f)
                *(uintptr_t *)walk_legs = 0;
        }
    }
}

/* Called under the ordinary movement input lock. Only the body turn rate
 * changes. The original handler still commits the yaw, selects the running
 * clip, applies analog speed and resolves the player's collision. */
static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, frame;
    float velocity;
} sprint_turn;

float crm_sprint_step(const uint8_t *player, const uint8_t *game, uintptr_t main,
                    float error, float dt, float native_step)
{
    if (!crm_campaign(game) || !(dt > 0.f && dt <= 3.f))
        return native_step;
    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    uint32_t generation = *(const uint32_t *)(main + 0xb2cc4c);
    uint32_t room = *(const uint32_t *)(game + 0x5020);
    float speed = 0.f;
    if (sprint_turn.player == player && sprint_turn.game == game && sprint_turn.room == room &&
        sprint_turn.generation == generation && frame - sprint_turn.frame == 1 &&
        sprint_turn.velocity * error > 0.f)
        speed = __builtin_fabsf(sprint_turn.velocity);
    /* Radians per 30 Hz game tick. The stopping-speed bound eases the last
     * few degrees; a short input or a reversing stick can steer immediately. */
    const float acceleration = .09f;
    float distance = __builtin_fabsf(error);
    float desired = __builtin_fminf(.30f, __builtin_sqrtf(2.f * acceleration * distance));
    float change = acceleration * dt;
    float next = __builtin_fmaxf(speed - change, __builtin_fminf(speed + change, desired));
    float step = .5f * (speed + next) * dt;
    sprint_turn.player = player;
    sprint_turn.game = game;
    sprint_turn.room = room;
    sprint_turn.generation = generation;
    sprint_turn.frame = frame;
    sprint_turn.velocity = step >= distance ? 0.f : __builtin_copysignf(next, error);
    return __builtin_copysignf(__builtin_fminf(step, distance), error);
}

/* After the camera gives control back, its free-orbit owner may still be
 * empty for a poll. A valid last rendered view can steer this sprint without
 * changing any camera state or passing the backward stick to tank controls. */
int crm_sprint_view(const uint8_t *game, const int32_t *stick, float *angles)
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
