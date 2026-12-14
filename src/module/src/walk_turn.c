#include <stdint.h>
#include "camera.h"
#include "campaign.h"
#include "locomotion.h"

enum StrideMode { WALK, RELOAD_WALK, RELOAD_RUN, KNIFE_WALK };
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

extern __attribute__((visibility("hidden"))) uint32_t crm_settings_word;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, frame;
} sprint;

static struct {
    const uint32_t *joy;
    unsigned press;
} run_button;

void crm_sample_field_run(const uint32_t *joy, unsigned press)
{
    run_button.joy = joy;
    run_button.press = press;
}

static unsigned run_button_press(const uint32_t *joy)
{
    if (!joy)
        return 0;
    return joy == run_button.joy ? run_button.press : (joy[5] & ~joy[4] & 0x8000);
}

/* The older orbit service uses a run bit in a local register while calculating
 * turn rate. Keep that register local and publish the mapped physical buttons
 * before the engine computes edges or schedules events. */
__attribute__((visibility("hidden"))) struct {
    uintptr_t pad;
    uint64_t buttons;
} crm_field_sample;

int crm_field_sprinting(uintptr_t main, const uint8_t *player)
{
    if (!player || player != sprint.player || player != *(uint8_t **)(main + 0x113b398))
        return 0;
    const uint8_t *game = *(const uint8_t *const *)(main + 0xb1ae08);
    return game && game == sprint.game && crm_player_controls_available(game) &&
           sprint.room == *(const uint32_t *)(game + 0x5020) &&
           sprint.generation == *(const uint32_t *)(main + 0xb2cc4c) &&
           *(const uint32_t *)(main + 0xb2c7e0) - sprint.frame <= 1;
}

uint64_t crm_run_intent(const uint8_t *player, const int32_t *axes, uintptr_t pad,
                        uint64_t held, const uint8_t **legacy_owner, const uint32_t *joy,
                        unsigned allow_start, uintptr_t main)
{
    int modern = (crm_settings_word & 16u) != 0;
    uint64_t physical = modern ? held & ~UINT64_C(0x40) : held;
    crm_field_sample.pad = pad;
    crm_field_sample.buttons = physical;
    *legacy_owner = modern ? player : 0;
    const uint8_t *game = *(const uint8_t *const *)(main + 0xb1ae08);
    int moving = player && game && axes && (axes[0] || axes[1]);
    int run = 0;
    if (moving) {
        if (modern)
            run = (allow_start && run_button_press(joy)) ||
                  crm_field_sprinting(main, player);
        else
            run = (held & 0x40) != 0;
    }
    if (run) {
        sprint.player = player;
        sprint.game = game;
        sprint.room = *(const uint32_t *)(game + 0x5020);
        sprint.generation = *(const uint32_t *)(main + 0xb2cc4c);
        sprint.frame = *(const uint32_t *)(main + 0xb2c7e0);
    } else {
        sprint.player = 0;
    }
    return physical | (run ? UINT64_C(0x40) : 0);
}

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

/* The camera and input gates share the identity of this specific 180 turn.
 * Native motion owns the body. Carry the change in its heading into the
 * live orbit, leaving the player's right-stick movement additive. */
__attribute__((visibility("hidden"))) struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch;
    float last_yaw;
} crm_turn_camera;

_Static_assert(__builtin_offsetof(__typeof__(crm_turn_camera), epoch) == 24,
               "crm_walk_gate reads the turn epoch");

void crm_begin_walk_turn(uintptr_t main, const uint8_t *player, const uint8_t *game)
{
    float yaw = *(const float *)(player + 0xb4);
    crm_turn_camera.player = __builtin_fabsf(yaw) < 16.f ? player : 0;
    crm_turn_camera.game = game;
    crm_turn_camera.room = *(const uint32_t *)(game + 0x5020);
    crm_turn_camera.generation = *(const uint32_t *)(main + 0xb2cc4c);
    crm_turn_camera.epoch = *(const uint32_t *)(main + 0xb2c7e0);
    crm_turn_camera.last_yaw = yaw;
}

void crm_walk_turn_orbit(uint8_t *pin, const uint8_t *player, const uint8_t *game, uintptr_t main)
{
    if (!crm_turn_camera.player)
        return;
    uint32_t epoch = *(const uint32_t *)(main + 0xb2c7e0);
    if (player != crm_turn_camera.player || game != crm_turn_camera.game ||
        *(const uint32_t *)(game + 0x5020) != crm_turn_camera.room ||
        *(const uint32_t *)(main + 0xb2cc4c) != crm_turn_camera.generation ||
        epoch - crm_turn_camera.epoch > 2 || !crm_player_controls_available(game)) {
        crm_turn_camera.player = 0;
        return;
    }
    uint16_t state = *(const uint16_t *)(player + 0x114);
    float yaw = *(const float *)(player + 0xb4);
    if ((state != 0x500 && state > 0x200) || !(__builtin_fabsf(yaw) < 16.f)) {
        crm_turn_camera.player = 0;
        return;
    }
    float step = wrap_heading(yaw - crm_turn_camera.last_yaw);
    float *orbit = (float *)(pin + 0x10);
    orbit[0] = wrap_heading(orbit[0] + step);
    orbit[1] = wrap_heading(orbit[1] + step);
    crm_turn_camera.epoch = epoch;
    crm_turn_camera.last_yaw = yaw;
    if (state != 0x500)
        crm_turn_camera.player = 0;
}

int crm_walk_turn_active(uintptr_t main, const uint8_t *player, const uint8_t *game)
{
    return player && game && crm_turn_camera.player == player && crm_turn_camera.game == game &&
           *(const uint32_t *)(game + 0x5020) == crm_turn_camera.room &&
           *(const uint32_t *)(main + 0xb2cc4c) == crm_turn_camera.generation &&
           *(const uint32_t *)(main + 0xb2c7e0) - crm_turn_camera.epoch <= 2 &&
           *(const uint16_t *)(player + 0x114) == 0x500;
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
    if (mode == RELOAD_RUN) {
        walk.backward = 0;
        return radius;
    }
    float sine = crm_sinf(heading), cosine = crm_cosf(heading);
    walk.side = cosine*dx - sine*dz;
    walk.forward = sine*dx + cosine*dz;
    /* Keep one clip across nearly sideways travel to avoid restarting the
     * arms and feet when small stick noise crosses their forward axis. */
    if (walk.forward < -.40f) walk.backward = 1;
    if (walk.forward > -.15f) walk.backward = 0;
    walk.owns_stride = 1;
    return radius;
}

void crm_strafe_input(uintptr_t main, uint8_t *player, const uint8_t *game)
{
    const int *axes = (const int *)(main + 0xb2c7b0);
    float radius = prepare_stride(main, player, game, axes, WALK);
    if (radius == 0.f)
        return;
    float amplitude = __builtin_fminf(radius / 4096.f, 1.f);
    *(float *)(main + 0xb2cc30) = amplitude;
    *(const uint8_t **)(main + 0xb2cc38) = player;
}

/* The native weapon dispatcher also handles quick strikes and sheathing.
 * Only an ordinary held blade can adopt the camera-relative walking gait. */
static int held_knife_stride(uintptr_t main, const uint8_t *player, const uint8_t *game)
{
    return player[0x114] == 0 && player[0x115] == 11 && player[0x116] <= 2 &&
           (*(const uint64_t *)(main + 0x124ec50) & 0x810u) == 0x800u &&
           crm_knife_owner(main, player, game);
}

/* The weapon dispatcher has already validated its active owner, controller
 * and reload substate, and consumes movement once per input epoch. Follow
 * the requested direction immediately while the body turns into a sprint. */
void crm_weapon_step(uint8_t *player, const uint8_t *game, const int *axes, uintptr_t apply,
                     uint32_t speed, const float *view, uintptr_t main)
{
    uintptr_t sdk = *(const uintptr_t *)(main + 0xb2c7a0);
    if (!sdk)
        return;
    int knife = held_knife_stride(main, player, game);
    if (*(const uint8_t *)(main + 0x113176c) == 10 &&
        (knife || (player[0x115] == 6 && player[0x116] == 4 && crm_gun_playable_rig(game)))) {
        /* The weapon dispatcher selects 140.f only on an actual sprint.
         * A held aiming stance still selects its own 30.f walking speed. */
        if (!knife && speed == 0x42680000 && crm_field_sprinting(main, player))
            speed = 0x430c0000;
        enum StrideMode mode = knife ? KNIFE_WALK : speed == 0x430c0000 ? RELOAD_RUN : RELOAD_WALK;
        if (prepare_stride(main, player, game, axes, mode))
            view = walk.view;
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

static int current_weapon_stride(uintptr_t main, const uint8_t *player)
{
    if (walk.mode == WALK || *(const uint8_t *)(main + 0x113176c) != 10 || !current_stride(main, player))
        return 0;
    if (walk.mode == KNIFE_WALK)
        return held_knife_stride(main, player, walk.game) && walk.owns_stride;
    return player[0x114] == 0 && player[0x115] == 6 && player[0x116] == 4;
}

/* The model may evaluate IK before player translation in the same poll.
 * Read the live axes and current rendered heading here, independently of
 * whether the movement consumer has already prepared its stride. */
void crm_reload_leg_layer(uint8_t *player, uintptr_t main, uint8_t *layer, unsigned intent,
                          void (*decode)(uint8_t *, uintptr_t, uint8_t *, unsigned))
{
    const uint8_t *game = *(const uint8_t **)(main + 0xb1ae08);
    float view[2];
    int knife = held_knife_stride(main, player, game);
    int gun = player[0x114] == 0 && player[0x115] == 6 && crm_gun_playable_rig(game);
    int reload = gun && player[0x116] == 4;
    int aim = gun && player[0x116] <= 2;
    int shared = (knife || reload || aim) &&
                 *(const uint8_t *)(main + 0x113176c) == 10 && crm_player_controls_available(game) &&
                 walking_view(game, view);
    if (shared && reload && !(*(const uint64_t *)(main + 0x124ec50) & 0x810u) &&
        crm_field_sprinting(main, player))
        intent |= 4u;
    decode(player, main, layer, shared ? intent | 8u : intent);
    if (!shared || (intent & 4u)) {
        crm_clear_reload_sway(player);
        return;
    }
    const int *axes = (const int *)(main + 0xb2c7f0);
    float x = axes[0], y = axes[1], size = __builtin_sqrtf(x*x + y*y);
    float side = 0.f, forward = 1.f;
    if (size > 0.f) {
        float dx = (view[0]*y - view[1]*x) / size, dz = (view[1]*y + view[0]*x) / size;
        float heading = *(const float *)(player + 0xb4);
        float sn = crm_sinf(heading), cs = crm_cosf(heading);
        side = cs*dx - sn*dz;
        forward = sn*dx + cs*dz;
    }
    int active = (intent & 2u) != 0 && (!aim || *(const float *)(layer + 0x1c) > 0.f);
    int valid_stride = crm_walk_gait(player, main, side, forward, active,
                                     *(const uint32_t *)(layer + 0xc) != 0);
    /* Reload and knife-ready sway the upper body with the feet; firearm aiming
     * keeps the spine steady so the laser sight and weapon grip do not drift. */
    if (reload || (knife && player[0x116] == 1))
        crm_weapon_weight_shift(player, layer, valid_stride);
    else
        crm_clear_reload_sway(player);
}

static int current_walk(uintptr_t main, const uint8_t *player)
{
    return walk.mode == WALK && current_stride(main, player) && !crm_field_sprinting(main, player) && !(*(const uint64_t *)(main + 0x124ec50) & 0x850) &&
           !player[0x114] && player[0x115] <= 4;
}

/* Return a player animation, never a button mask. The original selector
 * still has first say over aiming, knife actions and quick turns. */
int crm_field_walk_action(uintptr_t main, const uint8_t *player)
{
    if (crm_field_sprinting(main, player) && !player[0x114] && player[0x115] <= 4 &&
        *(const uint8_t *)(main + 0x113176c) == 10 && !(*(const uint64_t *)(main + 0x124ec50) & 0x810u))
        return 3;
    if (!current_walk(main, player) || *(const uint8_t *)(main + 0x113176c) != 10)
        return -1;
    if (!walk.axes[0] && !walk.axes[1])
        return 0;
    return walk.backward ? 2 : 1;
}

int crm_walk_owns_stride(uintptr_t main, const uint8_t *player)
{
    return (walk.owns_stride && current_walk(main, player)) || current_weapon_stride(main, player);
}

void crm_walk_motion(int action, uintptr_t main, uint8_t *player)
{
    typedef void (*Dispatch)(int, uintptr_t, uint8_t *);
    if (action == 3)
        crm_clear_reload_sway(player);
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
    float velocity, target;
    int reversing;
} sprint_turn;

float crm_sprint_step(const uint8_t *player, const uint8_t *game, uintptr_t main,
                    float error, float dt, float native_step)
{
    if (!crm_campaign(game) || !(dt > 0.f && dt <= 3.f))
        return native_step;
    uint32_t frame = *(const uint32_t *)(main + 0xb2c7e0);
    uint32_t generation = *(const uint32_t *)(main + 0xb2cc4c);
    uint32_t room = *(const uint32_t *)(game + 0x5020);
    int continuing = sprint_turn.player == player && sprint_turn.game == game && sprint_turn.room == room &&
                     sprint_turn.generation == generation && frame - sprint_turn.frame == 1;
    float speed = continuing && sprint_turn.velocity * error > 0.f ? __builtin_fabsf(sprint_turn.velocity) : 0.f;
    /* Radians per 30 Hz game tick. The stopping-speed bound eases the last
     * few degrees; a short input or a reversing stick can steer immediately. */
    float distance = __builtin_fabsf(error);
    sprint_turn.reversing = distance > 2.1f || (continuing && sprint_turn.reversing && distance > .08f);
    float acceleration = sprint_turn.reversing ? .38f : .09f;
    float limit = sprint_turn.reversing ? .58f : .30f;
    float desired = __builtin_fminf(limit, __builtin_sqrtf(2.f * acceleration * distance));
    float change = acceleration * dt;
    float next = __builtin_fmaxf(speed - change, __builtin_fminf(speed + change, desired));
    float step = .5f * (speed + next) * dt;
    sprint_turn.player = player;
    sprint_turn.game = game;
    sprint_turn.room = room;
    sprint_turn.generation = generation;
    sprint_turn.frame = frame;
    sprint_turn.target = wrap_heading(*(const float *)(player + 0xb4) + error);
    sprint_turn.velocity = step >= distance ? 0.f : __builtin_copysignf(next, error);
    return __builtin_copysignf(__builtin_fminf(step, distance), error);
}

/* Preserve the run clip's own speed and vertical root motion. Its horizontal
 * displacement follows the stick while the model finishes the about-turn. */
int crm_sprint_root(uintptr_t main, const uint8_t *player, const float *pos, const float *delta, float *out)
{
    const uint8_t *game = sprint_turn.game;
    if (player != sprint_turn.player || player != *(const uint8_t **)(main + 0x113b398) ||
        game != *(const uint8_t **)(main + 0xb1ae08) || !crm_player_controls_available(game) ||
        sprint_turn.frame != *(const uint32_t *)(main + 0xb2c7e0) ||
        sprint_turn.generation != *(const uint32_t *)(main + 0xb2cc4c) ||
        sprint_turn.room != *(const uint32_t *)(game + 0x5020) ||
        ((*(const uint64_t *)(main + 0x124ec50) & 0x850) != 0x40 &&
         !crm_field_sprinting(main, player)) ||
        *(const uint8_t *)(main + 0x113176c) != 10)
        return 0;
    float travel = __builtin_sqrtf(delta[0]*delta[0] + delta[2]*delta[2]);
    float x = pos[0] + crm_sinf(sprint_turn.target)*travel;
    float z = pos[2] + crm_cosf(sprint_turn.target)*travel;
    out[1] = pos[1] + delta[1];
    out[0] = x;
    out[2] = z;
    return 1;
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
