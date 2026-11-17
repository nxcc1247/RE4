#include <stdint.h>
#include "camera.h"

enum {
    GAME = 0xb1ae08,
    PLAYER = 0x113b398,
    CAMERA_MODE = 0x113176c,
    HELD = 0x124ec50,
    INPUT_EPOCH = 0xb2c7e0,
    LEFT_XY = 0xb2c7b0,
    TRANSITION = 0xb2cc40,
    ROOM = 0x5020,
    HEALTH = 0x5028,
    CHARACTER = 0x503c,
    CAMERA_POS = 0x14c,
    CAMERA_RAY = 0x10940,
    PLAYER_POS = 0xa4,
    PLAYER_STATE = 0x114,
    CHASE = 10,
    ACTION_VIEW = 17,
    KNIFE = 0x0b00,
    HAVE = 1,
    AIM = 2,
    PENDING = 4,
    EASE = 16,
    FREE_PITCH = 64,
    ACTION_EASE = 256,
    MAX_RETURN_TICKS = 6,
    KNIFE_FOLLOW_TICKS = 36,
};

typedef struct {
    uintptr_t player;
    uint32_t room, generation, flags;
    float remaining, yaw, relative_yaw, pitch;
    uint32_t action;
    float eye_target[6];
} Transition;

_Static_assert(sizeof(Transition) == 0x40, "native camera transition");

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch;
    unsigned kind, preinput;
    float position[3];
} action;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch;
    float position[3];
} follow;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch;
    float pitch;
} knife_lower;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch, knife_epoch;
    float yaw, pitch, standing_pitch;
    float eye[3], native_eye[3], position[3];
    unsigned knife, standing_valid;
} knife_view;

static int gameplay(const uint8_t *player, const uint8_t *game)
{
    if (!player || !game || game[0x28] != 3 || game[CHARACTER] != 0 ||
        *(const int16_t *)(game + HEALTH) <= 0 || (*(const uint32_t *)(player + 0x544) & 2u))
        return 0;

    const uint32_t *flags = (const uint32_t *)(game + 0x5090);
    return !(flags[0] & 0x14149060u) && !(flags[1] & 0x1064a002u) &&
           !(flags[2] & 0x40008000u) && !(flags[3] & 0x800u) &&
           !(*(const uint32_t *)(game + 0x1a8) & 0x90000000u);
}

static int left_active(uintptr_t main)
{
    const int32_t *left = (const int32_t *)(main + LEFT_XY);
    return left[0] || left[1];
}

void crm_action_camera_observe(unsigned classification, const uint8_t *player,
                               uint32_t room, const Transition *transition, uintptr_t main)
{
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (!classification || (mode != CHASE && mode != ACTION_VIEW) ||
        !gameplay(player, game) || player != *(const uint8_t *const *)(main + PLAYER)) {
        action.player = 0;
        return;
    }

    unsigned state = *(const uint16_t *)(player + PLAYER_STATE);
    unsigned kind = state == KNIFE ? KNIFE : state & 0xffu;
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    int same_action = action.player == player && action.game == game &&
                      action.generation == transition->generation && action.room == room;
    // 1 and 2 are native hit reactions, 3 is the native melee callback.
    // Scripted damage routine 4 and death do not take this return path.
    if (kind != KNIFE && (kind < 1 || kind > 3)) {
        // The player can enter ordinary movement before the camera leaves
        // mode 17. Keep the outgoing pose until Chase accepts that player.
        if (same_action && (state & 0xfcffu) == 0 && epoch - action.epoch <= MAX_RETURN_TICKS) {
            action.preinput |= left_active(main);
            return;
        }
        action.player = 0;
        return;
    }
    if (!same_action || action.kind != kind)
        action.preinput = 0;
    action.player = player;
    action.game = game;
    action.room = room;
    action.generation = transition->generation;
    action.kind = kind;
    action.epoch = epoch;
    action.preinput |= left_active(main);
    const float *position = (const float *)(player + PLAYER_POS);
    for (int i = 0; i < 3; ++i)
        action.position[i] = position[i];
}

void crm_action_camera_resume(const uint8_t *player, const uint8_t *game, uintptr_t main)
{
    unsigned kind = action.kind;
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    Transition *transition = (Transition *)(main + TRANSITION);
    int match = action.player == player && action.game == game &&
                transition->player == (uintptr_t)player &&
                transition->generation == action.generation &&
                transition->room == action.room && epoch - action.epoch <= MAX_RETURN_TICKS;
    action.player = 0;
    if (!match || !gameplay(player, game) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (*(const uint64_t *)(main + HELD) & (0x10u | 0x800u)) ||
        (kind != KNIFE && !action.preinput && !left_active(main)))
        return;

    const float *published = (const float *)(game + CAMERA_POS);
    float pose[6];
    for (int i = 0; i < 6; ++i) {
        pose[i] = published[i];
        if (!(__builtin_fabsf(pose[i]) < 1.e7f))
            return;
    }
    float x = pose[3] - pose[0], z = pose[5] - pose[2];
    if (!(x * x + z * z > 1.f))
        return;

    if (!(transition->flags & FREE_PITCH)) {
        transition->relative_yaw = 0.f;
        transition->pitch = 0.f;
    }
    for (int i = 0; i < 6; ++i)
        transition->eye_target[i] = pose[i];
    transition->flags = (transition->flags & FREE_PITCH) | HAVE | PENDING |
                        (kind == KNIFE ? AIM : ACTION_EASE);

    follow.player = player;
    follow.game = game;
    follow.room = action.room;
    follow.generation = action.generation;
    follow.epoch = epoch - 1;
    for (int i = 0; i < 3; ++i)
        follow.position[i] = action.position[i];
}

void crm_action_camera_follow(Transition *transition, uintptr_t main)
{
    if (!follow.player)
        return;
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const uint8_t *player = *(const uint8_t *const *)(main + PLAYER);
    if (!(transition->flags & EASE) || transition->generation != follow.generation ||
        transition->room != follow.room || transition->player != (uintptr_t)player ||
        player != follow.player || game != follow.game ||
        !gameplay(player, game) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (*(const uint64_t *)(main + HELD) & (0x10u | 0x800u))) {
        follow.player = 0;
        return;
    }
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    if (epoch == follow.epoch)
        return;
    follow.epoch = epoch;
    const float *position = (const float *)(player + PLAYER_POS);
    float delta[3];
    for (int i = 0; i < 3; ++i) {
        delta[i] = position[i] - follow.position[i];
        if (!(__builtin_fabsf(delta[i]) <= 300.f)) {
            follow.player = 0;
            return;
        }
    }
    for (int i = 0; i < 3; ++i) {
        transition->eye_target[i] += delta[i];
        transition->eye_target[i + 3] += delta[i];
        follow.position[i] = position[i];
    }
}

float crm_knife_lower_pitch(uintptr_t main, const uint8_t *player, const uint8_t *game,
                           unsigned manual, float pitch)
{
    const Transition *transition = (const Transition *)(main + TRANSITION);
    if (!gameplay(player, game) || player != *(const uint8_t *const *)(main + PLAYER) ||
        game != *(const uint8_t *const *)(main + GAME) ||
        *(const uint16_t *)(player + PLAYER_STATE) != KNIFE || player[0x116] != 3 ||
        (*(const uint64_t *)(main + HELD) & 0x800u) || !(__builtin_fabsf(pitch) < 6.3f)) {
        knife_lower.player = 0;
        return pitch;
    }
    uint32_t room = *(const uint32_t *)(game + ROOM);
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    if (knife_lower.player != player || knife_lower.game != game ||
        knife_lower.room != room || knife_lower.generation != transition->generation ||
        epoch - knife_lower.epoch > 1) {
        knife_lower.player = player;
        knife_lower.game = game;
        knife_lower.room = room;
        knife_lower.generation = transition->generation;
        knife_lower.epoch = epoch - 1;
        knife_lower.pitch = pitch;
    }
    if (manual) {
        knife_lower.epoch = epoch;
        knife_lower.pitch = pitch;
        return pitch;
    }
    if (knife_lower.epoch == epoch)
        return knife_lower.pitch;
    knife_lower.epoch = epoch;

    float free = 0.f;
    if ((transition->flags & FREE_PITCH) && transition->player == (uintptr_t)player &&
        transition->room == room && __builtin_fabsf(transition->pitch) <= 1.f)
        free = transition->pitch;
    // Same free-camera pitch conversion used by the gun lowering path.
    float sine = free * (free >= 0.f ? .65f : .5f) - .35f;
    float target = crm_atan2f(sine, __builtin_sqrtf(1.f - sine * sine));
    if (knife_view.player == player && knife_view.game == game && knife_view.room == room &&
        knife_view.generation == transition->generation && epoch - knife_view.epoch <= 2 &&
        knife_view.knife && knife_view.standing_valid)
        target = knife_view.standing_pitch;
    float elapsed = *(const float *)(game + 0xa4);
    if (!(elapsed > 0.f && elapsed <= 3.f))
        return knife_lower.pitch;
    float step = .12f * elapsed;
    float delta = target - knife_lower.pitch;
    if (delta > step)
        delta = step;
    else if (delta < -step)
        delta = -step;
    knife_lower.pitch += delta;
    return knife_lower.pitch;
}


static int knife_eye_step(uintptr_t main, const float *position, float *eye, float *target,
                          float dt, int follow)
{
    float adjusted[3];
    if (follow && eye[0] == knife_view.native_eye[0] &&
        eye[1] == knife_view.native_eye[1] && eye[2] == knife_view.native_eye[2]) {
        // The native exit may hold the camera still even after Leon moves.
        // Carry the last displayed pose by his movement until Chase updates.
        for (int axis = 0; axis < 3; ++axis) {
            float delta = position[axis] - knife_view.position[axis];
            if (!(__builtin_fabsf(delta) < 300.f))
                return 0;
            adjusted[axis] = knife_view.eye[axis] + delta;
        }
        if (adjusted[0] == eye[0] && adjusted[1] == eye[1] && adjusted[2] == eye[2])
            return 0;
    } else {
        float d[3] = {eye[0] - knife_view.eye[0], eye[1] - knife_view.eye[1],
                      eye[2] - knife_view.eye[2]};
        float distance = __builtin_sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        float limit = 320.f * dt;
        if (!(distance > limit && distance < 1600.f))
            return 0;
        float fraction = 1.f - limit / distance;
        for (int axis = 0; axis < 3; ++axis)
            adjusted[axis] = eye[axis] - d[axis] * fraction;
    }

    cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
    float hit[4], normal[4];
    // Keep an immediate collision correction whenever the eased camera would
    // cross a surface or put a surface between the camera and Leon.
    if ((ray(hit, normal, eye[0], eye[1], eye[2], adjusted[0], adjusted[1], adjusted[2]) & 1u) ||
        (ray(hit, normal, position[0], position[1] + 1450.f, position[2],
             adjusted[0], adjusted[1], adjusted[2]) & 1u))
        return 0;

    for (int axis = 0; axis < 3; ++axis) {
        target[axis] += adjusted[axis] - eye[axis];
        eye[axis] = adjusted[axis];
    }
    return 1;
}

int crm_knife_stabilize_view(uintptr_t main, float *eye, float *target, int hold_draw)
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const uint8_t *player = *(const uint8_t *const *)(main + PLAYER);
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    if ((mode != CHASE && mode != ACTION_VIEW) || !gameplay(player, game) ||
        (*(const uint64_t *)(main + HELD) & 0x10u)) {
        knife_view.player = 0;
        return 0;
    }
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    uint32_t room = *(const uint32_t *)(game + ROOM);
    const Transition *transition = (const Transition *)(main + TRANSITION);
    unsigned state = *(const uint16_t *)(player + PLAYER_STATE);
    int same = knife_view.player == player && knife_view.game == game &&
               knife_view.room == room && knife_view.generation == transition->generation &&
               epoch - knife_view.epoch <= 2;
    int recovery = same && knife_view.knife &&
                   epoch - knife_view.knife_epoch <= KNIFE_FOLLOW_TICKS &&
                   (state & 0xfcffu) == 0;

    float x = target[0] - eye[0], y = target[1] - eye[1], z = target[2] - eye[2];
    float h = __builtin_sqrtf(x * x + z * z);
    float length = __builtin_sqrtf(h * h + y * y);
    float dt = *(const float *)(game + 0xa4);
    if (!(h > 1.f && length < 1.e6f && dt > 0.f && dt <= 3.f)) {
        knife_view.player = 0;
        return 0;
    }
    float yaw = crm_atan2f(x, z);
    float pitch = crm_atan2f(y, h);
    if (state == KNIFE && (!same || !knife_view.knife)) {
        knife_view.standing_pitch = knife_view.pitch;
        knife_view.standing_valid = same;
    }
    int changed = 0;
    float native_eye[3] = {eye[0], eye[1], eye[2]};
    const float *position = (const float *)(player + PLAYER_POS);
    if (same && (state == KNIFE || recovery)) {
        changed = knife_eye_step(main, position, eye, target, dt,
                                 recovery && mode == CHASE && left_active(main));
        // The native camera table can also replace the viewing direction
        // during a draw or sheath. Keep the aim direction continuous.
        float dy = yaw - knife_view.yaw;
        float dp = pitch - knife_view.pitch;
        if (dy > 3.14159265f)
            dy -= 6.28318531f;
        else if (dy < -3.14159265f)
            dy += 6.28318531f;
        // The draw has the same held view as raising a gun until the
        // player pans. The knife table takes over as soon as it is ready.
        int drawing = state == KNIFE && player[0x116] == 0;
        float limit = hold_draw && drawing ? 0.f : .105f * dt;
        float step = __builtin_fmaxf(__builtin_fabsf(dy), __builtin_fabsf(dp));
        if (step > limit) {
            yaw = knife_view.yaw + dy * (limit / step);
            pitch = knife_view.pitch + dp * (limit / step);
            float horizontal = crm_cosf(pitch) * length;
            target[0] = eye[0] + crm_sinf(yaw) * horizontal;
            target[1] = eye[1] + crm_sinf(pitch) * length;
            target[2] = eye[2] + crm_cosf(yaw) * horizontal;
            changed = 1;
        }
        if (yaw > 3.14159265f)
            yaw -= 6.28318531f;
        else if (yaw < -3.14159265f)
            yaw += 6.28318531f;
    }
    knife_view.player = player;
    knife_view.game = game;
    knife_view.room = room;
    knife_view.generation = transition->generation;
    knife_view.epoch = epoch;
    knife_view.yaw = yaw;
    knife_view.pitch = pitch;
    for (int axis = 0; axis < 3; ++axis) {
        knife_view.eye[axis] = eye[axis];
        knife_view.native_eye[axis] = native_eye[axis];
        knife_view.position[axis] = position[axis];
    }
    knife_view.knife = recovery || state == KNIFE;
    if (state == KNIFE)
        knife_view.knife_epoch = epoch;
    return changed;
}
