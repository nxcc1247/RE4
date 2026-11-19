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
    PLAYER_YAW = 0xb4,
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
    float shoulder_x, body_yaw;
    float eye[3], native_eye[3], position[3];
    unsigned knife, standing_valid, shoulder_valid, sheathing;
} knife_view;

static struct {
    const uint8_t *player, *game;
    uint32_t generation, room, epoch;
    float destination, angle;
} knife_body;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, aim_epoch, epoch;
    float correction_yaw, correction_pitch, blend_time;
    float native_yaw, native_pitch, shown_yaw, shown_pitch;
    int manual;
} gun_return;

static float wrap_angle(float angle)
{
    if (angle > 3.14159265f)
        return angle - 6.28318531f;
    if (angle < -3.14159265f)
        return angle + 6.28318531f;
    return angle;
}

static float clamp_angle(float angle, float limit)
{
    return __builtin_fmaxf(-limit, __builtin_fminf(limit, angle));
}

static void set_view_ray(const float *eye, float *target, float yaw, float pitch, float length)
{
    float horizontal = crm_cosf(pitch) * length;
    target[0] = eye[0] + crm_sinf(yaw) * horizontal;
    target[1] = eye[1] + crm_sinf(pitch) * length;
    target[2] = eye[2] + crm_cosf(yaw) * horizontal;
}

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
    // Only these routines opt into the additional movement handoff. Routine 4
    // includes the village kick and already resumes Chase through the base hook.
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

// A native hit reaction may leave its last display eye fixed briefly while
// Chase has already allowed Leon to walk. Observe the final display copy so
// camera-table movement and earlier copies cannot seed a second correction.
int crm_hit_return_view(uintptr_t main, float *eye, float *target)
{
    static struct {
        const uint8_t *player, *game;
        uint32_t room, generation, hit_epoch, epoch;
        float pos[3], native[3], shown[3];
        int carrying;
    } view;
    const uint8_t *p = *(const uint8_t *const *)(main + PLAYER);
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    unsigned state = p ? *(const uint16_t *)(p + PLAYER_STATE) : 0;
    int hit = (state & 0xffu) == 1 || (state & 0xffu) == 2;
    if (!hit && !view.player)
        return 0;
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    if (!gameplay(p, g) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (!hit && ((state & 0xfcffu) != 0 || (*(const uint64_t *)(main + HELD) & 0x810u)))) {
        view.player = 0;
        return 0;
    }
    const float *pos = (const float *)(p + PLAYER_POS);
    uint32_t room = *(const uint32_t *)(g + ROOM);
    uint32_t gen = ((const Transition *)(main + TRANSITION))->generation;
    if (!hit && (view.player != p || view.game != g || room != view.room ||
        gen != view.generation || epoch - view.epoch > 2 || epoch - view.hit_epoch > 72)) {
        view.player = 0;
        return 0;
    }
    float native[3] = {eye[0], eye[1], eye[2]};
    int changed = 0;
    if (hit) {
        view.hit_epoch = epoch;
    } else {
        float step[3], diff[3], d2 = 0.f, lag2 = 0.f, advance2 = 0.f, from_shown2 = 0.f;
        for (int i = 0; i < 3; ++i) {
            step[i] = pos[i] - view.pos[i];
            diff[i] = view.shown[i] + step[i] - native[i];
            d2 += step[i] * step[i];
            lag2 += diff[i] * diff[i];
            float advance = native[i] - view.native[i];
            advance2 += advance * advance;
            float from_shown = native[i] - view.shown[i];
            from_shown2 += from_shown * from_shown;
        }
        // The camera cache can replay our last displayed correction as its
        // next input. That pose has not moved with Leon on this frame.
        int held_eye = advance2 < 1.f || (view.carrying && from_shown2 < 1.f);
        int stalled = held_eye && d2 > 1.f && state != 0 && left_active(main) &&
                       epoch - view.hit_epoch <= 36;
        if ((stalled || view.carrying) && d2 < 300.f * 300.f && lag2 > 1.f && lag2 < 900.f * 900.f) {
            // Only continue an existing offset when the native eye is moving.
            // Reduce it as native Chase catches up, without adding Leon's
            // displacement a second time to a healthy camera.
            float lag = __builtin_sqrtf(lag2);
            float dt = *(const float *)(g + 0xa4);
            float close = stalled ? 0.f : 55.f * dt;
            if (dt > 0.f && dt <= 3.f && close < lag) {
                float fraction = 1.f - close / lag;
                float next[3], point[4], normal[4];
                for (int i = 0; i < 3; ++i)
                    next[i] = native[i] + diff[i] * fraction;
                cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
                if (!(ray(point, normal, native[0], native[1], native[2], next[0], next[1], next[2]) & 1u) &&
                    !(ray(point, normal, pos[0], pos[1] + 1450.f, pos[2], next[0], next[1], next[2]) & 1u)) {
                    for (int i = 0; i < 3; ++i) {
                        target[i] += next[i] - eye[i];
                        eye[i] = next[i];
                    }
                    changed = 1;
                }
            }
        }
    }
    view.player = p;
    view.game = g;
    view.generation = gen;
    view.room = room;
    view.epoch = epoch;
    view.carrying = changed;
    for (int i = 0; i < 3; ++i) {
        view.pos[i] = pos[i];
        view.native[i] = native[i];
        view.shown[i] = eye[i];
    }
    return changed;
}

float crm_knife_body_seed(uintptr_t main, const uint8_t *player, float wanted)
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (player != *(const uint8_t *const *)(main + PLAYER) || !gameplay(player, game) ||
        !(*(const uint64_t *)(main + HELD) & 0x800u) || left_active(main)) {
        knife_body.player = 0;
        return wanted;
    }

    float actual = *(const float *)(player + PLAYER_YAW);
    if (!(__builtin_fabsf(actual) <= 3.142f && __builtin_fabsf(wanted) <= 3.142f))
        return wanted;
    uint32_t room = *(const uint32_t *)(game + ROOM);
    const Transition *transition = (const Transition *)(main + TRANSITION);
    knife_body.player = player;
    knife_body.game = game;
    knife_body.room = room;
    knife_body.generation = transition->generation;
    knife_body.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    knife_body.angle = actual;
    knife_body.destination = wanted;
    return actual;
}

void crm_knife_body_tick(uintptr_t main)
{
    if (!knife_body.player)
        return;
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    uint8_t *player = *(uint8_t *const *)(main + PLAYER);
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    const Transition *transition = (const Transition *)(main + TRANSITION);
    if (knife_body.player != player || knife_body.game != game || !gameplay(player, game) ||
        knife_body.room != *(const uint32_t *)(game + ROOM) ||
        knife_body.generation != transition->generation || epoch - knife_body.epoch > 2 ||
        (*(const uint64_t *)(main + HELD) & (0x800u | 0x10u)) != 0x800u ||
        *(const uint16_t *)(player + PLAYER_STATE) != KNIFE || player[0x116] != 0 ||
        left_active(main)) {
        knife_body.player = 0;
        return;
    }
    if (epoch == knife_body.epoch)
        return;
    float *body = (float *)(player + PLAYER_YAW);
    float dt = *(const float *)(game + 0xa4);
    // If a native move or right-stick turn already owns the body, yield it.
    if (!(__builtin_fabsf(wrap_angle(*body - knife_body.angle)) < .012f &&
          dt > 0.f && dt <= 3.f)) {
        knife_body.player = 0;
        return;
    }
    float delta = wrap_angle(knife_body.destination - *body);
    float step = clamp_angle(delta, .115f * dt);
    knife_body.angle = *body = wrap_angle(*body + step);
    knife_body.epoch = epoch;
    if (delta == step)
        knife_body.player = 0;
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


// Carry the clear shoulder camera in Leon's coordinate frame while no look
// input is present. His attack can rotate or translate him without stick input.
static int knife_follow_body(uintptr_t main, const float *position, float turn, float pitch_step, float yaw, float *eye)
{
    float dx = knife_view.eye[0] - knife_view.position[0];
    float dz = knife_view.eye[2] - knife_view.position[2];
    float sn = turn ? crm_sinf(turn) : 0.f;
    float cs = turn ? crm_cosf(turn) : 1.f;
    float next[3] = {
        position[0] + dx * cs + dz * sn,
        position[1] + (knife_view.eye[1] - knife_view.position[1]),
        position[2] + dz * cs - dx * sn
    };
    if (pitch_step != 0.f) {
        // Orbit the eye and its ray together around shoulder height.
        float sy = crm_sinf(yaw), cy = crm_cosf(yaw);
        float depth = (next[0]-position[0])*sy + (next[2]-position[2])*cy;
        float height = next[1]-position[1]-1550.f;
        float snp = crm_sinf(pitch_step), csp = crm_cosf(pitch_step);
        float shift = depth*(csp-1.f) - height*snp;
        next[0] += shift*sy;
        next[2] += shift*cy;
        next[1] = position[1]+1550.f + depth*snp + height*csp;
    }
    for (int i = 0; i < 3; ++i)
        if (!(__builtin_fabsf(position[i] - knife_view.position[i]) < 300.f))
            return 0;
    if (eye[0] != next[0] || eye[1] != next[1] || eye[2] != next[2]) {
        cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
        float hit[4], normal[4];
        if ((ray(hit, normal, eye[0], eye[1], eye[2], next[0], next[1], next[2]) & 1u) ||
            (ray(hit, normal, position[0], position[1] + 1450.f, position[2],
                 next[0], next[1], next[2]) & 1u))
            return 0;
    }
    for (int i = 0; i < 3; ++i)
        eye[i] = next[i];
    return 1;
}

// While panning horizontally through a sheath, the native table lowers the
// eye before lifting it again. Carry its previous elevation relative to the
// shoulders, using the native horizontal orbit and collision-safe fallback.
static int knife_pan_elevation(uintptr_t main, const float *position, float *eye)
{
    float x = knife_view.position[0] - knife_view.eye[0];
    float z = knife_view.position[2] - knife_view.eye[2];
    float before = __builtin_sqrtf(x*x + z*z);
    x = position[0] - eye[0];
    z = position[2] - eye[2];
    float after = __builtin_sqrtf(x*x + z*z);
    if (!(before > 1.f && after > 1.f))
        return 0;
    float shoulder = position[1] + 1550.f;
    float height = shoulder + (knife_view.eye[1] - knife_view.position[1] - 1550.f) * after / before;
    if (!(__builtin_fabsf(height - eye[1]) < 5000.f))
        return 0;
    if (__builtin_fabsf(height - eye[1]) > .01f) {
        cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
        float hit[4], normal[4];
        if ((ray(hit, normal, eye[0], eye[1], eye[2], eye[0], height, eye[2]) & 1u) ||
            (ray(hit, normal, position[0], shoulder, position[2], eye[0], height, eye[2]) & 1u))
            return 0;
    }
    eye[1] = height;
    return 1;
}

static float horizontal_fov_scale(float fov)
{
    float half = fov * .00872664626f;
    return (16.f / 9.f) * crm_sinf(half) / crm_cosf(half);
}

static int standing_shoulder_x(const float *eye, const float *position, float yaw,
                               float pitch, float fov, float *screen_x)
{
    if (!(fov >= 20.f && fov <= 95.f))
        return 0;
    float x = position[0] - eye[0], z = position[2] - eye[2];
    float y = position[1] + 1550.f - eye[1];
    float sy = crm_sinf(yaw), cy = crm_cosf(yaw);
    float depth = (x * sy + z * cy) * crm_cosf(pitch) + y * crm_sinf(pitch);
    if (!(depth > 1.f && depth < 10000.f))
        return 0;
    float normalized = (x * cy - z * sy) / (depth * horizontal_fov_scale(fov));
    if (!(__builtin_fabsf(normalized) <= 1.f))
        return 0;
    *screen_x = clamp_angle(normalized, .74f);
    return 1;
}

static int knife_frame_leon(const float *eye, const float *position, float fov, int vertical_input, float *yaw, float *pitch)
{
    if (!(fov >= 20.f && fov <= 95.f))
        return 0;
    float x = position[0] - eye[0], z = position[2] - eye[2];
    float distance = __builtin_sqrtf(x * x + z * z);
    if (!(distance > 1.f && distance < 7000.f))
        return 0;
    // Frame Leon's shoulders, with space above for his head when the eye
    // is compressed by nearby geometry or another character.
    float half_fov = fov * .00872664626f;
    float vertical = crm_sinf(half_fov) / crm_cosf(half_fov);
    float max_yaw = crm_atan2f(vertical * (16.f / 9.f) * .74f, 1.f);
    float max_pitch = crm_atan2f(vertical * .46f, 1.f);
    float body_yaw = crm_atan2f(x, z);
    float delta_yaw = wrap_angle(*yaw - body_yaw);
    float framed_yaw = clamp_angle(delta_yaw, max_yaw);
    float y = position[1] + 1550.f - eye[1];
    float body_pitch = crm_atan2f(y, distance * crm_cosf(framed_yaw));
    float delta_pitch = *pitch - body_pitch;
    float framed_pitch = vertical_input ? delta_pitch : clamp_angle(delta_pitch, max_pitch);
    float next_pitch = body_pitch + framed_pitch;
    if (knife_view.shoulder_valid) {
        // Match the previous standing projection even when pitch, FOV or the
        // collision eye changes. Screen X divides by the pitched view depth.
        float k = knife_view.shoulder_x * vertical * (16.f / 9.f);
        float a = k * crm_cosf(next_pitch);
        float b = k * crm_sinf(next_pitch) * (y / distance);
        float radicand = 1.f + a * a - b * b;
        if (radicand > 0.f) {
            float offset = crm_atan2f(a, 1.f) + crm_atan2f(b, __builtin_sqrtf(radicand));
            float depth = distance * crm_cosf(offset) * crm_cosf(next_pitch) + y * crm_sinf(next_pitch);
            if (depth > 1.f && __builtin_fabsf(offset) < 1.56f)
                framed_yaw = -offset;
        }
    }
    if (__builtin_fabsf(framed_yaw - delta_yaw) < .00001f && framed_pitch == delta_pitch)
        return 0;
    *yaw = wrap_angle(body_yaw + framed_yaw);
    *pitch = next_pitch;
    return 1;
}

// In the native swapped-stick route the common camera helper publishes the
// left stick. Leon's knife still needs the physical right pair captured by
// the same successful poll (R6 frame snapshot at +0x18).
static int knife_physical_input(uintptr_t main, int mode, float *horizontal, float *vertical)
{
    const uint32_t *poll = (const uint32_t *)(main + 0xb2ccc0);
    uint32_t generation = __atomic_load_n(poll + 10, __ATOMIC_ACQUIRE);
    if (!generation || generation != poll[0] || poll[1] != 2 || !poll[11])
        return mode;
    int32_t x = (int32_t)poll[6], y = (int32_t)poll[7];
    if (x < -32768 || x > 32767 || y < -32768 || y > 32767 ||
        generation != __atomic_load_n(poll, __ATOMIC_ACQUIRE))
        return mode;
    float radius = __builtin_sqrtf((float)x*x + (float)y*y);
    const float dead = 32767.f * (8.f / 63.f);
    *horizontal = *vertical = 0.f;
    if (radius <= dead)
        return 1;
    float travel = (__builtin_fminf(radius, 32767.f) - dead) / (32767.f - dead);
    float gain = travel * (.5f + .5f * travel) / radius;
    *horizontal = x * gain;
    *vertical = y * gain;
    return y ? 3 : 2;
}

int crm_knife_stabilize_view(uintptr_t main, float *eye, float *target, int knife_look_idle, float fov, float vertical)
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
    if (!same)
        knife_view.shoulder_valid = 0;
    float horizontal = 0.f;
    if (state == KNIFE)
        knife_look_idle = knife_physical_input(main, knife_look_idle, &horizontal, &vertical);
    float body_yaw = *(const float *)(player + PLAYER_YAW);
    float turn = wrap_angle(body_yaw - knife_view.body_yaw);
    int sheathing = state == KNIFE && player[0x116] == 3;
    float pitch_step = 0.f;
    if (knife_look_idle == 3 && epoch != knife_view.epoch && __builtin_fabsf(vertical) <= 1.f)
        pitch_step = clamp_angle(knife_view.pitch + vertical * .02f * dt, 1.35f) - knife_view.pitch;
    if (horizontal && epoch != knife_view.epoch) {
        // While Leon turns more slowly than the stick, an accumulated
        // stick-only orbit can cross his shoulder and finish in front of him.
        float dx = knife_view.position[0] - knife_view.eye[0];
        float dz = knife_view.position[2] - knife_view.eye[2];
        float orbit = crm_atan2f(dx, dz);
        float relative = wrap_angle(orbit - body_yaw);
        float wanted = wrap_angle(relative - .06f * horizontal * dt);
        float behind = clamp_angle(wanted, 1.f);
        turn = clamp_angle(wrap_angle(behind - relative), .10f * dt);
    }
    int follow_pose = same && state == KNIFE && knife_view.shoulder_valid &&
        (horizontal || knife_look_idle == 3 || (knife_look_idle == 1 && !(sheathing && knife_view.sheathing))) &&
        __builtin_fabsf(turn) < 1.f;
    if (follow_pose && !knife_follow_body(main, position, turn, pitch_step, knife_view.yaw + turn, eye)) {
        // At a rock face a diagonal input may still have one clear axis.
        // Keep the last clear angle if both are blocked. Returning to the
        // native eye here restarts the same blocked orbit every few ticks.
        if (turn && pitch_step && knife_follow_body(main, position, 0.f, pitch_step, knife_view.yaw, eye)) {
            turn = 0.f;
        } else if (turn && pitch_step && knife_follow_body(main, position, turn, 0.f, knife_view.yaw + turn, eye)) {
            pitch_step = 0.f;
        } else {
            follow_pose = (turn || pitch_step) &&
                knife_follow_body(main, position, 0.f, 0.f, knife_view.yaw, eye);
            turn = pitch_step = 0.f;
        }
    }
    if (follow_pose) {
        yaw = wrap_angle(knife_view.yaw + turn);
        pitch = knife_view.pitch + pitch_step;
        set_view_ray(eye, target, yaw, pitch, length);
        changed = 1;
    } else if (same && (state == KNIFE || recovery)) {
        changed = knife_eye_step(main, position, eye, target, dt,
                                 recovery && mode == CHASE && left_active(main));
        // The native camera table can also replace the viewing direction
        // during a draw or sheath. Keep the aim direction continuous.
        float dy = wrap_angle(yaw - knife_view.yaw);
        float dp = pitch - knife_view.pitch;
        // The draw has the same held view as raising a gun until the
        // player pans. The knife table takes over as soon as it is ready.
        int drawing = state == KNIFE && player[0x116] == 0;
        float limit = knife_look_idle == 1 && drawing ? 0.f : .105f * dt;
        float step = __builtin_fmaxf(__builtin_fabsf(dy), __builtin_fabsf(dp));
        if (step > limit) {
            yaw = wrap_angle(knife_view.yaw + dy * (limit / step));
            if (knife_look_idle != 3)
                pitch = knife_view.pitch + dp * (limit / step);
            set_view_ray(eye, target, yaw, pitch, length);
            changed = 1;
        }
    }
    if (same && state == KNIFE && player[0x116] == 3 &&
        knife_look_idle == 2 && !horizontal && knife_view.shoulder_valid &&
        knife_pan_elevation(main, position, eye)) {
        pitch = knife_view.pitch;
        set_view_ray(eye, target, yaw, pitch, length);
        changed = 1;
    }
    if (state == KNIFE && knife_frame_leon(eye, position, fov, knife_look_idle == 3, &yaw, &pitch)) {
        set_view_ray(eye, target, yaw, pitch, length);
        changed = 1;
    }
    if (state != KNIFE)
        knife_view.shoulder_valid = mode == CHASE && (state & 0xfcffu) == 0 &&
            standing_shoulder_x(eye, position, yaw, pitch, fov, &knife_view.shoulder_x);
    knife_view.player = player;
    knife_view.game = game;
    knife_view.room = room;
    knife_view.generation = transition->generation;
    knife_view.epoch = epoch;
    knife_view.sheathing = sheathing;
    knife_view.body_yaw = body_yaw;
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

int crm_gun_return_view(uintptr_t main, const float *eye, float *target,
                        const float *native_eye, const float *native_target, int (*manual)(void))
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const uint8_t *player = *(const uint8_t *const *)(main + PLAYER);
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    if ((mode != CHASE && mode != ACTION_VIEW) || !gameplay(player, game)) {
        gun_return.player = 0;
        return 0;
    }

    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    uint32_t room = *(const uint32_t *)(game + ROOM);
    const Transition *transition = (const Transition *)(main + TRANSITION);
    unsigned state = *(const uint16_t *)(player + PLAYER_STATE);
    uint64_t buttons = *(const uint64_t *)(main + HELD);
    // Mode 17 can be an ordinary gun's outgoing camera, or an active scope.
    // Arm the handoff only from an ordinary held gun in Chase.
    int aiming = (buttons & 0x10u) && state == 0x600 && mode == CHASE;
    int same = gun_return.player == player && gun_return.game == game &&
               gun_return.room == room && gun_return.generation == transition->generation &&
               epoch - gun_return.epoch <= 2;
    int returning = same && !(buttons & (0x10u | 0x800u)) &&
                    (state == 0x600 || (state & 0xfcffu) == 0) &&
                    (epoch - gun_return.aim_epoch <= 48 || gun_return.manual);
    if (!aiming && !returning) {
        gun_return.player = 0;
        return 0;
    }

    float x = target[0] - eye[0], y = target[1] - eye[1], z = target[2] - eye[2];
    float nx = native_target[0] - native_eye[0], ny = native_target[1] - native_eye[1];
    float nz = native_target[2] - native_eye[2];
    float h = __builtin_sqrtf(x * x + z * z), nh = __builtin_sqrtf(nx * nx + nz * nz);
    float length = __builtin_sqrtf(h * h + y * y);
    float dt = *(const float *)(game + 0xa4);
    if (!(h > 1.f && length < 1.e6f && nh > 1.f && nh < 1.e6f &&
          __builtin_fabsf(ny) < 1.e6f && dt > 0.f && dt <= 3.f)) {
        gun_return.player = 0;
        return 0;
    }

    float yaw = crm_atan2f(x, z), pitch = crm_atan2f(y, h);
    float native_yaw = crm_atan2f(nx, nz), native_pitch = crm_atan2f(ny, nh);
    if (aiming) {
        gun_return.aim_epoch = epoch;
        gun_return.manual = 0;
    } else if (!gun_return.manual && manual && manual()) {
        // Take the native stick's current delta from the last visible view.
        // Fade only the existing offset, leaving the stick response intact.
        gun_return.correction_yaw = wrap_angle(gun_return.shown_yaw - gun_return.native_yaw);
        gun_return.correction_pitch = gun_return.shown_pitch - gun_return.native_pitch;
        gun_return.blend_time = 0.f;
        gun_return.manual = 1;
    } else if (gun_return.manual && epoch != gun_return.epoch) {
        gun_return.blend_time += dt;
    }
    if (gun_return.manual) {
        // Blend directly to the current shoulder view. Going via the raw
        // Chase axis first adds a second turn even on steady stick input.
        float t = gun_return.blend_time / 18.f;
        if (t >= 1.f) {
            gun_return.player = 0;
            return 0;
        }
        float remaining = 1.f - t * t * (3.f - 2.f * t);
        float start_yaw = wrap_angle(native_yaw + gun_return.correction_yaw);
        yaw = wrap_angle(yaw + remaining * wrap_angle(start_yaw - yaw));
        pitch += remaining * (native_pitch + gun_return.correction_pitch - pitch);
        pitch = __builtin_fmaxf(-1.56f, __builtin_fminf(1.56f, pitch));
        set_view_ray(eye, target, yaw, pitch, length);
    }

    gun_return.player = player;
    gun_return.game = game;
    gun_return.room = room;
    gun_return.generation = transition->generation;
    gun_return.epoch = epoch;
    gun_return.native_yaw = native_yaw;
    gun_return.native_pitch = native_pitch;
    gun_return.shown_yaw = yaw;
    gun_return.shown_pitch = pitch;
    return gun_return.manual;
}
