#include <stdint.h>
#include "camera.h"
#include "campaign.h"
#include "locomotion.h"

enum StrideMode { WALK, RELOAD_WALK, RELOAD_RUN };
float crm_sprint_step(const uint8_t *player, const uint8_t *game, uintptr_t main,
                      float error, float dt, float native_step);

/* The pad polls before motion and IK. Bind a step to that poll and actor, so
 * pausing, changing rooms or starting a weapon action cancels it immediately. */
static struct {
    const uint8_t *player, *game;
    uint32_t frame, room, generation, last_move, last_turn;
    int axes[3];  /* canonical stick pair followed by the SDK speed-bonus flag */
    float view[2], side, forward, pivot_speed;
    int backward, owns_stride;
    enum StrideMode mode;
} walk;

typedef void (*MovePlayer)(uint8_t *, const uint8_t *, const int *, uintptr_t, uint32_t, const float *);

/* G's last displayed camera matrix still contains the rendered basis at the
 * pad poll. Its negative Z column points into the screen. Near a vertical
 * view the horizontal screen-right axis gives the same heading. */
static int walking_view(const uint8_t *game, float out[2])
{
    const float *m = (const float *)(game + 0xa8);
    float x = -m[2], z = -m[10];
    float flat = x*x + z*z;
    float norm = flat + m[6]*m[6];
    if (!(norm > .98f && norm < 1.02f))
        return 0;
    if (flat < .0001f) {
        x = m[8];
        z = -m[0];
        flat = x*x + z*z;
        if (!(flat > .98f && flat < 1.02f))
            return 0;
    }
    float length = __builtin_sqrtf(flat);
    out[0] = x / length;
    out[1] = z / length;
    return 1;
}

static float wrap_heading(float angle)
{
    const float pi = 3.14159265f;
    while (angle > pi) angle -= 2.f*pi;
    while (angle < -pi) angle += 2.f*pi;
    return angle;
}

/* A player facing the camera can already step in the requested screen
 * direction. Turn the whole model during that step, easing both ends of
 * the half-turn. Small course corrections keep the ordinary walk rate. */
static float walk_turn_step(float error, float dt)
{
    float distance = __builtin_fabsf(error);
    if (walk.pivot_speed > 0.f || distance >= 1.57079633f) {
        if (distance < .012f) {
            walk.pivot_speed = 0.f;
            return error;
        }
        /* Rates are per 30 Hz game tick. Bound a delayed frame as well. */
        float next = __builtin_fminf(walk.pivot_speed + .34f * dt, .64f);
        float step = .5f * (walk.pivot_speed + next) * dt;
        walk.pivot_speed = next;
        float brake = distance * (1.f - crm_expneg(.95f * dt));
        return __builtin_copysignf(__builtin_fminf(.64f, __builtin_fminf(step, brake)), error);
    }
    float step = error * (1.f - crm_expneg(.26f * dt));
    float limit = .17f * dt;
    return __builtin_fmaxf(-limit, __builtin_fminf(step, limit));
}

static float prepare_stride(uintptr_t main, uint8_t *player, const uint8_t *game, const int *axes,
                            enum StrideMode mode)
{
    int x = axes[0], y = axes[1];
    float view[2];
    if (!crm_campaign(game) || !crm_player_controls_available(game) ||
        !*(const uintptr_t *)(main + 0xb2c7a0) || !walking_view(game, view)) {
        walk.player = 0;
        return 0;
    }
    float heading = *(const float *)(player + 0xb4);
    float dt = *(const float *)(game + 0xa4);
    if (!(__builtin_fabsf(heading) <= 16.f && dt > 0.f && dt <= 3.f)) {
        walk.player = 0;
        return 0;
    }
    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    uint32_t room = *(const uint32_t *)(game + 0x5020);
    uint32_t generation = *(const uint32_t *)(main + 0xb2cc4c);
    if (walk.player != player || walk.game != game || walk.room != room ||
        walk.generation != generation || frame - walk.frame > 1) {
        walk.last_move = frame - 1;
        walk.last_turn = frame - 1;
        walk.backward = walk.owns_stride = 0;
        walk.pivot_speed = 0.f;
    }
    walk.player = player;
    walk.game = game;
    walk.frame = frame;
    walk.room = room;
    walk.generation = generation;
    if (walk.mode != mode)
        walk.pivot_speed = 0.f;
    walk.mode = mode;
    walk.axes[0] = x;
    walk.axes[1] = y;
    walk.axes[2] = mode == RELOAD_RUN ? axes[2] : 0;
    walk.view[0] = view[0];
    walk.view[1] = view[1];
    if (!x && !y) {
        if (player[0x115] != 1 && player[0x115] != 2)
            walk.owns_stride = 0;
        walk.backward = 0;
        walk.pivot_speed = 0.f;
        return 0;
    }
    float radius = __builtin_sqrtf((float)x*x + (float)y*y);
    float dx = (view[0]*y - view[1]*x) / radius;
    float dz = (view[1]*y + view[0]*x) / radius;
    if (walk.last_turn != frame) {
        float target = mode == RELOAD_RUN ? crm_atan2f(dx, dz) : crm_atan2f(view[0], view[1]);
        float error = wrap_heading(target - heading);
        float step = mode == RELOAD_RUN ? crm_sprint_step(player, game, main, error, dt, 0.f)
                                        : walk_turn_step(error, dt);
        heading = wrap_heading(heading + step);
        *(float *)(player + 0xb4) = heading;
        walk.last_turn = frame;
    }
    float sine = crm_sinf(heading), cosine = crm_cosf(heading);
    if (mode == RELOAD_RUN) {
        /* Run forward along the turning body's heading, at the weapon's own
         * analog speed. Feeding the horizontal stick to the SDK a second time
         * here would move the player sideways during the turn. */
        walk.axes[0] = 0;
        walk.axes[1] = (int)(radius + .5f);
        walk.view[0] = sine;
        walk.view[1] = cosine;
        walk.backward = 0;
        return radius;
    }
    walk.side = cosine*dx - sine*dz;
    walk.forward = sine*dx + cosine*dz;
    /* Keep one clip across nearly sideways travel to avoid restarting the
     * arms and feet when small stick noise crosses their forward axis. */
    if (walk.forward < -.40f) walk.backward = 1;
    if (walk.forward > -.15f) walk.backward = 0;
    walk.owns_stride = 1;
    return radius;
}

int crm_strafe_input(uintptr_t main, uint8_t *player, const uint8_t *game)
{
    const int *axes = (const int *)(main + 0xb2c7b0);
    float radius = prepare_stride(main, player, game, axes, WALK);
    if (radius == 0.f)
        return 0;
    float amplitude = __builtin_fminf(radius / 4096.f, 1.f);
    *(float *)(main + 0xb2cc30) = amplitude;
    *(const uint8_t **)(main + 0xb2cc38) = player;
    int magnitude = (int)__builtin_ceilf(amplitude * 63.f);
    return walk.backward ? -magnitude : magnitude;
}

/* The weapon dispatcher has already validated its active owner, controller
 * and reload substate, and consumes movement once per input epoch. Walks
 * use the displayed camera basis and sprints advance along the actor's heading. */
void crm_weapon_step(uint8_t *player, const uint8_t *game, const int *axes, uintptr_t apply,
                     uint32_t speed, const float *view, uintptr_t main)
{
    uintptr_t sdk = *(const uintptr_t *)(main + 0xb2c7a0);
    if (!sdk)
        return;
    if (player[0x115] == 6 && player[0x116] == 4 && crm_gun_playable_rig(game) &&
        *(const uint8_t *)(main + 0x113176c) == 10) {
        /* The weapon dispatcher selects 140.f only on an actual sprint.
         * A held aiming stance still selects its own 30.f walking speed. */
        enum StrideMode mode = speed == 0x430c0000 ? RELOAD_RUN : RELOAD_WALK;
        if (prepare_stride(main, player, game, axes, mode)) {
            view = walk.view;
            if (mode == RELOAD_RUN)
                axes = walk.axes;
        }
        if (walk.player == player) {
            if (walk.last_move == walk.frame)
                return;
            walk.last_move = walk.frame;
        }
    }
    ((MovePlayer)(sdk + 0x404))(player, game, axes, apply, speed, view);
}

static int current_stride(uintptr_t main, const uint8_t *player)
{
    const uint8_t *game = walk.game;
    return player && player == walk.player && player == *(uint8_t **)(main + 0x113b398) &&
           walk.frame == *(const uint32_t *)(main + 0xb2c7e0) &&
           game == *(uint8_t **)(main + 0xb1ae08) && crm_campaign(game) && crm_player_controls_available(game) &&
           walk.room == *(const uint32_t *)(game + 0x5020) &&
           walk.generation == *(const uint32_t *)(main + 0xb2cc4c);
}

static int current_reload_stride(uintptr_t main, const uint8_t *player)
{
    return walk.mode != WALK && player[0x114] == 0 && player[0x115] == 6 && player[0x116] == 4 &&
           *(const uint8_t *)(main + 0x113176c) == 10 && current_stride(main, player);
}

/* Called after the native lower-body clip is sampled and before the game's
 * leg IK. Its distance-driven run/walk cycle and the upper-body reload are
 * left intact. Only the two foot targets receive the sideways step. */
void crm_reload_leg_layer(uint8_t *player, uintptr_t main, uint8_t *layer, unsigned intent,
                          void (*decode)(uint8_t *, uintptr_t, uint8_t *, unsigned))
{
    int shared = walk.mode == RELOAD_WALK && current_reload_stride(main, player);
    decode(player, main, layer, shared ? intent | 8u : intent);
    if (shared)
        crm_walk_gait(player, main, walk.side, walk.forward, (intent & 2u) != 0,
                      *(const uint32_t *)(layer + 0xc) != 0);
}

static int current_walk(uintptr_t main, const uint8_t *player)
{
    return walk.mode == WALK && current_stride(main, player) && !(*(const uint64_t *)(main + 0x124ec50) & 0x850) &&
           !player[0x114] && player[0x115] <= 4;
}

int crm_walk_owns_stride(uintptr_t main, const uint8_t *player)
{
    return (walk.owns_stride && current_walk(main, player)) || current_reload_stride(main, player);
}

void crm_walk_motion(int action, uintptr_t main, uint8_t *player)
{
    typedef void (*Dispatch)(int, uintptr_t, uint8_t *);
    if (!current_walk(main, player)) {
        Dispatch original = *(Dispatch *)(main + 0xb2c7a8);
        original(action, main, player);
        return;
    }
    int active = walk.axes[0] || walk.axes[1];
    if (action == 1 && active && walk.last_move != walk.frame) {
        walk.last_move = walk.frame;
        uintptr_t sdk = *(uintptr_t *)(main + 0xb2c7a0);
        if (sdk)
            ((MovePlayer)(sdk + 0x404))(player, walk.game, walk.axes, main + 0x2b86a0, 0x42680000, walk.view);
    } else if (action == 3)
        crm_walk_gait(player, main, walk.side, walk.forward, active, player[0x115] == 2);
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
