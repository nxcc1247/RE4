#include <stdint.h>
#include "camera.h"
#include "campaign.h"

enum {
    GAME = 0xb1ae08,
    PLAYER = 0x113b398,
    CAMERA_MODE = 0x113176c,
    HELD = 0x124ec50,
    PREVIOUS_BUTTONS = 0x124ec48,
    CAPTURE_GUN_AIM = 0x3b3c64,
    INPUT_EPOCH = 0xb2c7e0,
    LEFT_XY = 0xb2c7b0,
    TRANSITION = 0xb2cc40,
    ORBIT_LOCK = 0xb2c740,
    ORBIT_PITCH = 0xb2c800,
    REAR_TURN = 0xb2cde0,
    ROOM = 0x5020,
    HEALTH = 0x5028,
    CHARACTER = 0x503c,
    CAMERA_POS = 0x14c,
    CAMERA_RAY = 0x10940,
    PLAYER_POS = 0xa4,
    PLAYER_YAW = 0xb4,
    PLAYER_STATE = 0x114,
    PUNISHER_SLOT = 1,
    BLACKTAIL_SLOT = 4,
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
    DRAW_FRAMING_HEIGHT = 1450,  // stable upper-body landmark in player space
};

typedef struct {
    uintptr_t player;
    uint32_t room, generation, flags;
    float remaining, yaw, relative_yaw, pitch;
    uint32_t action;
    float eye_target[6];
} Transition;

_Static_assert(sizeof(Transition) == 0x40, "native camera transition");

typedef struct {
    float entry_x, entry_y, time;
} ShoulderFrame;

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
    uint32_t generation, room, epoch;
    float destination, angle, turn_origin, turn_ticks;
} knife_body;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch;
    float yaw_offset, pitch_offset, pitch;
    float free_distance, entry_distance, held_eye[3], held_yaw, native_yaw;
    ShoulderFrame frame;
    int sampled_yaw;
    uint32_t rear_serial;
    const uint8_t *held_owner;
    float root_framing;
} knife_draw;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, epoch;
    float time, pitch, yaw, native_yaw, yaw_offset, distance, pitch_offset;
    float start[3], obstruction;
    int sampled, seeded;
    float root_framing;
} knife_sheath;

// Consumed by the native ready-clip initializer immediately after draw wait.
__attribute__((visibility("hidden"))) struct {
    const uint8_t *player;
    uint32_t epoch;
} crm_knife_ready;

static struct {
    const uint8_t *player, *game;
    uint32_t room, generation, aim_epoch, epoch;
    enum CrmCampaign campaign;
    float correction_yaw, correction_pitch, blend_time;
    float native_yaw, native_pitch, shown_yaw, shown_pitch;
    float last_gun_yaw, excess_pitch;
    float focus_eye[3];
    int release_focus;
    unsigned state;
    int manual, have_gun_yaw, from_entry;
    uint32_t rear_serial;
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

static float free_pitch_control(float pitch)
{
    float y = crm_sinf(pitch) + .35f;
    return clamp_angle(y / (y >= 0.f ? .65f : .5f), 1.f);
}

static void set_view_ray(const float *eye, float *target, float yaw, float pitch, float length)
{
    float horizontal = crm_cosf(pitch) * length;
    target[0] = eye[0] + crm_sinf(yaw) * horizontal;
    target[1] = eye[1] + crm_sinf(pitch) * length;
    target[2] = eye[2] + crm_cosf(yaw) * horizontal;
}

int crm_gun_playable_rig(const uint8_t *game)
{
    enum CrmCampaign campaign = crm_campaign(game);
    return crm_has_weapon_controls(campaign) && crm_player_controls_available(game);
}

/* Used by the original camera caves that used to compare the actor byte to zero.
 * The caller still validates its own player, room, camera and action flags. */
int crm_camera_role_blocked(const uint8_t *game)
{
    return crm_campaign(game) == CRM_CAMPAIGN_OTHER;
}

enum CameraAction { NORMAL_CAMERA, ENEMY_REACTION, ENTER_RIFLE_SCOPE, PLAYER_KICK };

static int camera_state_allowed(const uint8_t *player, const uint8_t *game, enum CameraAction action)
{
    if (!player || !crm_campaign(game) || !crm_player_controls_available(game) ||
        *(const int16_t *)(game + HEALTH) <= 0 || (*(const uint32_t *)(player + 0x544) & 2u))
        return 0;

    const uint32_t *flags = (const uint32_t *)(game + 0x5090);
    // 145e8 sets these two camera ownership bits immediately before constructing the scope.
    uint32_t blocked0 = action == ENTER_RIFLE_SCOPE ? (0x14149060u & ~0x8040u) : 0x14149060u;
    uint32_t blocked1 = action == ENEMY_REACTION ? 0x10640002u : 0x1064a002u;
    uint32_t blocked2 = action == ENEMY_REACTION || action == PLAYER_KICK ? 0x00008000u : 0x40008000u;
    return !(crm_field_status0(game) & blocked0) && !(flags[1] & blocked1) &&
           !(flags[2] & blocked2) && !(flags[3] & 0x800u) &&
           !(*(const uint32_t *)(game + 0x1a8) & 0x90000000u);
}

static int camera_gameplay(const uint8_t *player, const uint8_t *game)
{
    return camera_state_allowed(player, game, 0);
}

static struct {
    const uint8_t *game, *player, *gun;
    uintptr_t handler;
    uint32_t room, generation, epoch;
    float eye[3], dir[3];
    float matrix[12];
    int queued_draw, kick;
    uint32_t kick_epoch;
    int player_pitch;
} draw_view;

struct {
    const uint8_t *player, *gun;
    uint32_t serial;
} crm_handgun_draw;

static struct {
    const uint8_t *player, *game;
    uint32_t generation, room, epoch;
    float yaw, pitch, previous_yaw, previous_pitch;
    float entry_offset[3], time, obstruction;
    int sampled, weapon_sample;
    // World contact captured by this draw, before the shoulder zoom moves the eye.
    uint32_t capture_epoch;
    int focus;
    const uint8_t *focus_gun;
    float focus_from_root[3], focus_yaw, focus_pitch, boom_yaw, boom_pitch;
    float shoulder_left, shoulder_lift, focus_weight;
    const uint8_t *wall_gun;
    float wall_point[3];
    uint32_t wall_serial, wall_slot;
    int resume_wall;
    float held_left, held_up;
    int settled_shoulder, resume_shoulder;
    const uint8_t *grip_gun;
    uint32_t grip_slot, grip_serial;
    float grip_side, grip_heading;
    int resume_grip, adjusted_grip;
} gun_entry;

static int same_draw(uintptr_t main, const uint8_t *p, const uint8_t *g, unsigned ticks);
static int ordinary_gun_controller(uintptr_t main, const uint8_t *game);
static int neutral_gun_redraw(uintptr_t main, const uint8_t *player, const uint8_t *game);
void crm_gun_entry_seed(uint8_t *player, const uint8_t *game, float *snapshot, uintptr_t main);
static int enemy_reaction(uintptr_t main, const uint8_t *p, const uint8_t *g);
static void resume_queued_draw(uintptr_t main, const uint8_t *p, const uint8_t *g);
static const uint8_t *matched_holster_grip(uintptr_t main, const uint8_t *player,
                                     const uint8_t *draw, const uint16_t *events);

// The native FCV sampler reads channel descriptors and joint numbers from
// separate tables. Replacements can have the same frame/channel counts while
// targeting a different armature, or animate the wrist position in the draw
// and only its rotation in ready. All three sampler layouts must agree.
static const uint8_t *motion_joint_ids(const uint8_t *clip, unsigned bytes, unsigned parts)
{
    if (bytes < 4) return 0;
    unsigned count = clip[2];
    unsigned table = (3 + 3 * count + 7) & ~3u;
    if (!count || table + 8 * count > bytes) return 0;
    const uint8_t *joints = clip + 3 + 2 * count;
    for (unsigned i = 0; i < count; ++i)
        if (joints[i] >= parts) return 0;
    return joints;
}

static const uint16_t *model_motion(const uint32_t *arc, unsigned k, unsigned parts)
{
    if (!arc || arc[0] > 512 || k + 1 >= 4 + arc[0] ||
        arc[k] < 16 + 4 * arc[0] || arc[k] > 0xfffffc ||
        arc[k+1] < arc[k] + 4 || arc[k+1] > 0x1000000)
        return 0;
    const uint8_t *clip = (const uint8_t *)arc + arc[k];
    return motion_joint_ids(clip, arc[k+1] - arc[k], parts) ? (const uint16_t *)clip : 0;
}

static unsigned motion_channel(const uint8_t *clip, unsigned i)
{
    unsigned count = clip[2], k = 3 + 2*i;
    return (unsigned)clip[3 + 2*count + i] << 16 |
           (clip[k+1] & 15u) << 8 | (clip[k] & 15u);
}

static int same_motion_channels(const uint16_t *first, const uint16_t *second, int allow_root)
{
    const uint8_t *a = (const uint8_t *)first, *b = (const uint8_t *)second;
    // PL00 and the other Leon knife banks omit only the leading whole-model
    // channel from their elevation overlays. All wrist/arm channels still align.
    unsigned skip = allow_root && a[2] == b[2] + 1 && motion_channel(a, 0) == 1;
    if (a[2] != b[2] + skip) return 0;
    for (unsigned i = 0; i < b[2]; ++i)
        if (motion_channel(a, i + skip) != motion_channel(b, i)) return 0;
    return 1;
}

void crm_begin_raise_grip(uintptr_t main, uintptr_t player, float sight_y);

/* The retail mixer owns two independent samplers. Keep the actual draw clip
 * and its event clock in the main sampler. The secondary sampler supplies
 * elevation from the equipped character's own ready poses during the raise. */
unsigned crm_start_gun_raise(uintptr_t main, const uint8_t *player, const uint16_t *draw,
                             const uint16_t **tracks)
{
    crm_handgun_draw.player = 0;
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (!draw || !player || !game || !crm_gun_playable_rig(game) || !camera_gameplay(player, game) ||
        player != *(const uint8_t *const *)(main + PLAYER) ||
        (*(const uint32_t *)(player + PLAYER_STATE) & 0xffffffu) != 0x600 ||
        (*(const uint64_t *)(main + HELD) & 0x810u) != 0x10u)
        return 0;
    unsigned first, up, down;
    uintptr_t handler = *(const uintptr_t *)(main + 0x1265a28) - main;
    switch (handler) {
    case 0x31cc60: first = 0x88/4; up = 0x9c/4; down = 0xa0/4; break;
    case 0x3270f0: first = 0x68/4; up = 0x7c/4; down = 0x84/4; break;
    case 0x3351a0: first = 0x60/4; up = 0x80/4; down = 0x88/4; break;
    default: return 0;
    }
    // The two known Ada holster assets require their own compatible bind pose.
    if (handler == 0x31cc60 && draw == tracks[1] && draw == tracks[2]) {
        const uint8_t *ready = matched_holster_grip(main, player, (const uint8_t *)draw, tracks[3]);
        if (ready) {
            for (unsigned i = 0; i < 3; ++i) tracks[i] = (const uint16_t *)ready;
            return 8;
        }
    }
    const uint32_t *arc = *(const uint32_t *const *)(game + 0x58);
    if (!same_draw(main, player, game, 8)) return 0;
    const uint16_t *base = model_motion(arc, first, player[0x11a]);
    const uint16_t *hi = model_motion(arc, up, player[0x11a]);
    const uint16_t *lo = model_motion(arc, down, player[0x11a]);
    // The pump draw carries the wrists down before lifting the barrel. A
    // three-unit cut from idle exposes both movements in the first few ticks.
    // Crossfade the original tracks, including the alternate pitched entry.
    // The Striker's matching draw/ready channels use the normal overlay below.
    if (handler == 0x3351a0 && base == draw && hi && lo && !tracks[3] &&
        ((tracks[1] == draw && tracks[2] == draw) || (tracks[1] == hi && tracks[2] == lo)) &&
        !same_motion_channels(base, hi, 0) && same_motion_channels(hi, lo, 0))
        return 36;
    // Use one continuous grip path through level; selecting a different
    // clip on either side of a small camera angle changes both hands at once.
    if (handler == 0x3270f0 && (game[0x5034] == 11 || game[0x5034] == 12) &&
        base == draw && draw == tracks[1] && draw == tracks[2] && !tracks[3]) {
        const uint16_t *ready = model_motion(arc, 0x6c/4, player[0x11a]);
        if (ready && hi && lo && draw[0] >= 6 && ready[0] >= draw[0] &&
            ready[0] == hi[0] && ready[0] == lo[0] &&
            same_motion_channels(ready, hi, 0) && same_motion_channels(hi, lo, 0)) {
            // The draw's local wrists swing through the level grip. Blend to
            // this gun's neutral ready grip on its actual skeleton, then let
            // the chest solver elevate the whole grip only once. The upper
            // lanes for genuine manual aim resume at the normal ready state.
            tracks[0] = tracks[1] = tracks[2] = ready;
            crm_begin_raise_grip(main, (uintptr_t)player, draw_view.dir[1]);
            return 0x100 | 24;  // keep the outgoing draw's event length
        }
    }
    // Punisher, starter, Red9 and Blacktail already lift the hands in their
    // draw clips. Anchoring them to the lowered muzzle adds a second lift.
    unsigned slot = game[0x5034];
    if (base == draw && handler == 0x31cc60 && (slot < PUNISHER_SLOT || slot > BLACKTAIL_SLOT))
        crm_begin_raise_grip(main, (uintptr_t)player, draw_view.dir[1]);
    if (base != draw || !hi || !lo || draw[0] < 2 || hi[0] < draw[0] || hi[0] != lo[0] ||
        !same_motion_channels(base, hi, 0) || !same_motion_channels(hi, lo, 0))
        return 0;
    tracks[1] = hi;
    tracks[2] = lo;
    return 8;
}

// The knife has a native neutral/up/down set. When draw has its own wrist
// positions, use that complete set and return the original draw event duration.
int crm_start_knife_raise(const uint32_t *arc, const uint8_t *player, const uint16_t **tracks)
{
    unsigned parts = player[0x11a];
    const uint16_t *draw = model_motion(arc, 0x8c/4, parts);
    const uint16_t *ready = model_motion(arc, 0x204/4, parts);
    const uint16_t *up = model_motion(arc, 0x20c/4, parts);
    const uint16_t *down = model_motion(arc, 0x214/4, parts);
    if (!draw || !ready || !up || !down || draw != tracks[0] ||
        (const uint8_t *)tracks[3] != (const uint8_t *)arc + arc[0x90/4] ||
        draw[0] < 2 || ready[0] < draw[0] || ready[0] != up[0] || ready[0] != down[0] ||
        !same_motion_channels(ready, up, 1) || !same_motion_channels(up, down, 0))
        return -1;
    tracks[1] = up;
    tracks[2] = down;
    if (same_motion_channels(draw, ready, 0)) return 0;
    tracks[0] = ready;
    return draw[0];
}

// The rifles leave a free reload through the lowering state for one tick.
// Chase discards its orbit there and allocates a fresh one on the next tick.
enum RifleReloadView { RIFLE_VIEW_NONE, RIFLE_VIEW_FREE, RIFLE_VIEW_SCOPED, RIFLE_VIEW_REENTER, RIFLE_VIEW_LOWER };
static struct {
    const uint8_t *player, *game;
    uintptr_t handler;
    uint32_t room, generation, epoch;
    enum RifleReloadView kind;
    float pin_yaw, orbit_yaw, orbit_pitch, transition_yaw, relative_yaw;
    float scope_yaw, scope_pitch, zoom;
    float shown_yaw, shown_pitch;
    uint32_t shown_epoch, rear_serial;
    int shown;
} rifle_reload;

static int same_reload_view(uintptr_t main, const uint8_t *p, const uint8_t *g, uintptr_t handler)
{
    return p && g && rifle_reload.player == p && rifle_reload.game == g &&
           rifle_reload.handler == handler && rifle_reload.room == *(const uint32_t *)(g + ROOM) &&
           rifle_reload.generation == *(const uint32_t *)(main + TRANSITION + 12) &&
           *(const uint32_t *)(main + INPUT_EPOCH) - rifle_reload.epoch <= 3;
}

static void remember_rifle_reload(uintptr_t main, const uint8_t *p, const uint8_t *g)
{
    uintptr_t handler = *(const uintptr_t *)(main + 0x1265a28);
    if (!p || !g || (handler != main + 0x332cc0 && handler != main + 0x333df0)) {
        rifle_reload.kind = RIFLE_VIEW_NONE;
        return;
    }
    unsigned state = *(const uint32_t *)(p + PLAYER_STATE) & 0xffffffu;
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    int held = (*(const uint64_t *)(main + HELD) & 0x810u) == 0x10u;
    if (rifle_reload.kind == RIFLE_VIEW_NONE && state != 0x40600 && mode != 16)
        return;
    int same = same_reload_view(main, p, g, handler);
    if (!same) rifle_reload.kind = RIFLE_VIEW_NONE;
    unsigned stance = state & 0xffffu;
    if (mode == 16 && (held || (same && rifle_reload.kind == RIFLE_VIEW_SCOPED)) && stance == 0x600 &&
        camera_state_allowed(p, g, ENTER_RIFLE_SCOPE)) {
        const uint8_t *scope = *(const uint8_t *const *)(main + 0x1131ec8);
        if (!scope || scope[0x178] || rifle_reload.kind == RIFLE_VIEW_REENTER)
            return;
        float elevation = *(const float *)(scope + 0x118);
        float magnification = *(const float *)(scope + 0x13c);
        float yaw = *(const float *)(p + PLAYER_YAW);
        if (!(__builtin_fabsf(elevation) <= 1.7f && magnification >= 0.f &&
              magnification <= 1.f && __builtin_fabsf(yaw) <= 6.283186f)) {
            rifle_reload.kind = RIFLE_VIEW_NONE;
            return;
        }
        rifle_reload.scope_pitch = elevation;
        rifle_reload.zoom = magnification;
        rifle_reload.scope_yaw = yaw;
        rifle_reload.kind = RIFLE_VIEW_SCOPED;
        // The scope adds breathing to its model angles. Keep the optical ray
        // actually shown on the last scoped frame for a subsequent holster.
        const float *matrix = (const float *)(g+0xa8);
        float h2 = matrix[2]*matrix[2] + matrix[10]*matrix[10];
        float norm2 = h2 + matrix[6]*matrix[6];
        rifle_reload.shown = h2 > .0001f && norm2 > .98f && norm2 < 1.02f;
        if (rifle_reload.shown) {
            rifle_reload.shown_yaw = crm_atan2f(-matrix[2], -matrix[10]);
            rifle_reload.shown_pitch = crm_atan2f(-matrix[6], __builtin_sqrtf(h2));
            rifle_reload.shown_epoch = *(const uint32_t *)(main+INPUT_EPOCH);
            rifle_reload.rear_serial = *(const uint32_t *)(main+REAR_TURN+0x8c);
        }
    } else if (mode == CHASE && state == 0x40600 && held && same &&
               (rifle_reload.kind == RIFLE_VIEW_SCOPED || rifle_reload.kind == RIFLE_VIEW_REENTER)) {
        rifle_reload.kind = RIFLE_VIEW_REENTER;
    } else if (mode == CHASE && !held && camera_gameplay(p, g)) {
        if (same && rifle_reload.shown &&
            (rifle_reload.kind == RIFLE_VIEW_SCOPED || rifle_reload.kind == RIFLE_VIEW_LOWER) &&
            (state == 0x30600 || !(stance & 0xfcffu))) {
            rifle_reload.kind = RIFLE_VIEW_LOWER;
            rifle_reload.epoch = *(const uint32_t *)(main+INPUT_EPOCH);
            return;
        }
        if (rifle_reload.kind != RIFLE_VIEW_FREE)
            rifle_reload.kind = RIFLE_VIEW_NONE;
        Transition *tr = (Transition *)(main + TRANSITION);
        uint32_t *lock = (uint32_t *)(main + ORBIT_LOCK);
        uint8_t *pin = (uint8_t *)lock, *pitch = (uint8_t *)(main + ORBIT_PITCH);
        if (state != 0x40600 && !(same && rifle_reload.kind == RIFLE_VIEW_FREE &&
            (state == 0x30600 || (state & 0xfcffu) == 0))) {
            rifle_reload.kind = RIFLE_VIEW_NONE;
            return;
        }
        uint32_t expected = 0;
        if (!__atomic_compare_exchange_n(lock, &expected, 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
            return;
        if (tr->player == (uintptr_t)p && tr->room == *(const uint32_t *)(g + ROOM) &&
            !tr->action && (tr->flags & (HAVE | FREE_PITCH)) == (HAVE | FREE_PITCH) &&
            *(const uint8_t **)(pin+8) == p && *(const uint32_t *)(pin+4) &&
            *(const uint8_t **)(pitch+8) == p && *(const uint32_t *)(pitch+4)) {
            if (state == 0x40600) {
                rifle_reload.pin_yaw = *(float *)(pin+0x10);
                rifle_reload.orbit_yaw = *(float *)(pin+0x14);
                rifle_reload.orbit_pitch = *(float *)pitch;
                rifle_reload.transition_yaw = tr->yaw;
                rifle_reload.relative_yaw = tr->relative_yaw;
                rifle_reload.kind = RIFLE_VIEW_FREE;
            } else if ((state & 0xfcffu) == 0) {
                *(float *)(pin+0x10) = rifle_reload.pin_yaw;
                *(float *)(pin+0x14) = rifle_reload.orbit_yaw;
                tr->yaw = rifle_reload.transition_yaw;
                *(float *)pitch = tr->pitch = rifle_reload.orbit_pitch;
                tr->relative_yaw = rifle_reload.relative_yaw;
                rifle_reload.kind = RIFLE_VIEW_NONE;
            }
        }
        __atomic_store_n(lock, 0u, __ATOMIC_RELEASE);
    } else {
        rifle_reload.kind = RIFLE_VIEW_NONE;
        return;
    }
    rifle_reload.player = p;
    rifle_reload.game = g;
    rifle_reload.handler = handler;
    rifle_reload.room = *(const uint32_t *)(g + ROOM);
    rifle_reload.generation = *(const uint32_t *)(main + TRANSITION + 12);
    rifle_reload.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
}

// Registered callbacks for ordinary head/knee kicks, Krauser's variants and
// the two enemy-specific kicks. Other interactions share the routine number.
int crm_player_kick_callback(uintptr_t main)
{
    switch (*(const uintptr_t *)(main + 0xb067a8) - main) {
    case 0xa4950: case 0xa4500: case 0xa5720: case 0x115680: case 0x1241c0:
        return 1;
    default:
        return 0;
    }
}

// The kick animates its own elevation. Keep its exit eye and heading, but
// aim at the elevation the player last saw in Chase before the kick.
static void set_kick_draw_pitch(float vertical)
{
    float x = draw_view.dir[0], z = draw_view.dir[2];
    float h = __builtin_sqrtf(x*x + z*z);
    if (!(h > .01f && __builtin_fabsf(vertical) < 1.f))
        return;
    x /= h;
    z /= h;
    float flat = __builtin_sqrtf(1.f - vertical*vertical);
    float *m = draw_view.matrix;
    m[0] = -z;           m[4] = 0.f;  m[8] = x;
    m[1] = -x*vertical;  m[5] = flat; m[9] = -z*vertical;
    draw_view.dir[0] = x*flat;
    draw_view.dir[1] = vertical;
    draw_view.dir[2] = z*flat;
    for (unsigned i = 0; i < 3; ++i)
        m[4*i+2] = -draw_view.dir[i];
}

// Run immediately before the display hook restores the native camera for
// the next tick. G still contains the exact matrix used for the last picture.
void crm_remember_aim_entry(uintptr_t main)
{
    const uint8_t *p = *(const uint8_t *const *)(main + PLAYER);
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    remember_rifle_reload(main, p, g);
    int reacting = enemy_reaction(main, p, g);
    uint64_t buttons = *(const uint64_t *)(main + HELD);
    uintptr_t handler = *(const uintptr_t *)(main + 0x1265a28);
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    unsigned state = p ? *(const uint16_t *)(p + PLAYER_STATE) : 0;
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    int kick = !reacting && mode == ACTION_VIEW && (state & 0xffu) == 4 &&
               g && ordinary_gun_controller(main, g) && crm_player_kick_callback(main);
    // The kick callback releases the player before mode 17 releases the camera.
    // Keep observing its last picture through those walking frames. Once Chase
    // resumes, the first gun press must still refer to that displayed picture.
    int tail = draw_view.kick && !reacting && (mode == ACTION_VIEW || (mode == CHASE && (buttons & 0x10u))) &&
               ((state & 0xfcffu) == 0 || state == 0x600) && !(buttons & 0x800u) &&
               epoch - draw_view.kick_epoch <= 4 && same_draw(main, p, g, 4) &&
               camera_state_allowed(p, g, PLAYER_KICK);
    if (tail && (mode == CHASE || state == 0x600)) {
        draw_view.queued_draw = (buttons & 0x10u) != 0;
        resume_queued_draw(main, p, g);
        return;
    }
    if (!kick && !tail && draw_view.kick) {
        draw_view.kick = draw_view.queued_draw = 0;
        draw_view.player = 0;
    }
    if ((buttons & 0x10u) && !reacting && !kick && !tail) {
        resume_queued_draw(main, p, g);
        return;
    }
    int keep_pitch = (kick || tail) && draw_view.player_pitch && same_draw(main, p, g, 2);
    float previous_vertical = draw_view.dir[1];
    draw_view.queued_draw = 0;
    draw_view.player = 0;
    enum CameraAction action = reacting ? ENEMY_REACTION : (kick || tail ? PLAYER_KICK : NORMAL_CAMERA);
    if (!handler || !camera_state_allowed(p, g, action) || !crm_gun_playable_rig(g) ||
        (mode != CHASE && !(action != NORMAL_CAMERA && mode == ACTION_VIEW)))
        return;
    const uint8_t *weapon = *(const uint8_t *const *)(p + 0x938);
    const uint8_t *gun = weapon ? *(const uint8_t *const *)(weapon + 0x38) : 0;
    if (!gun || *(const uint8_t *const *)(gun + 0x3f8) != p)
        return;
    const float *view = (const float *)(g + 0xa8);
    const float *eye = (const float *)(g + CAMERA_POS);
    float length2 = 0.f;
    for (unsigned i = 0; i < 3; ++i) {
        if (!(__builtin_fabsf(eye[i]) < 1.e8f))
            return;
        draw_view.eye[i] = eye[i];
        draw_view.dir[i] = -view[4*i+2];
        length2 += draw_view.dir[i] * draw_view.dir[i];
    }
    if (!(length2 > .99f && length2 < 1.01f))
        return;
    __builtin_memcpy(draw_view.matrix, view, sizeof draw_view.matrix);
    if (keep_pitch)
        set_kick_draw_pitch(previous_vertical);
    draw_view.player_pitch = keep_pitch || (mode == CHASE && action == NORMAL_CAMERA && (state & 0xfcffu) == 0);
    draw_view.game = g;
    draw_view.gun = gun;
    draw_view.handler = handler;
    draw_view.room = *(const uint32_t *)(g + ROOM);
    draw_view.generation = *(const uint32_t *)(main + 0xb2cc4c);
    draw_view.epoch = epoch;
    draw_view.kick = kick || tail;
    if (kick)
        draw_view.kick_epoch = epoch;
    draw_view.queued_draw = (reacting || draw_view.kick) && (buttons & 0x810u) == 0x10u;
    draw_view.player = p;
}

static int same_draw(uintptr_t main, const uint8_t *p, const uint8_t *g, unsigned ticks)
{
    if (!p || !g || p != draw_view.player || g != draw_view.game ||
        p != *(const uint8_t *const *)(main + PLAYER) ||
        *(const uintptr_t *)(main + 0x1265a28) != draw_view.handler ||
        *(const uint32_t *)(g + ROOM) != draw_view.room ||
        *(const uint32_t *)(main + 0xb2cc4c) != draw_view.generation ||
        *(const uint32_t *)(main + INPUT_EPOCH) - draw_view.epoch > ticks)
        return 0;
    const uint8_t *state = *(const uint8_t *const *)(p + 0x938);
    return state && *(const uint8_t *const *)(state + 0x38) == draw_view.gun;
}

// A held trigger can outlive an action. The ordinary input producer only
// captures the optical target on a press edge with a walking camera.
static void resume_queued_draw(uintptr_t main, const uint8_t *p, const uint8_t *g)
{
    if (!draw_view.queued_draw || !p || p != draw_view.player)
        return;
    int kick = draw_view.kick;
    if (kick) {
        if (*(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
            *(const uint16_t *)(p + PLAYER_STATE) != 0x600 || !camera_gameplay(p, g))
            return;
        draw_view.kick = 0;
    } else if (*(const uint32_t *)(p + PLAYER_STATE) != 0x600)
        return;
    draw_view.queued_draw = 0;
    if (!same_draw(main, p, g, 4) ||
        (kick ? *(const uint32_t *)(main + INPUT_EPOCH) - draw_view.kick_epoch > 4 :
                !(*(const uint64_t *)(main + PREVIOUS_BUTTONS) & 0x10u)) ||
        !crm_ordinary_gun_aim(main, p, g))
        return;
    // A fresh press can already have gone through the native walking input
    // path in the recovery gap. Its live capture owns this draw.
    if (gun_entry.player == p && gun_entry.game == g && gun_entry.room == draw_view.room &&
        gun_entry.generation == draw_view.generation && (kick || !gun_entry.sampled) &&
        *(const uint32_t *)(main+INPUT_EPOCH)-gun_entry.epoch <= 2)
        return;
    // Same capture as the regular shoulder press, with its native wall ray,
    // owner, assist and room checks; crm_gun_entry_seed reads the saved view.
    ((void (*)(const uint8_t *, const uint8_t *))(main + CAPTURE_GUN_AIM))(p, g);
}

// The camera can converge on a close point from the shoulder. The native
// initializer must consume the facing chosen for the hands, not that optical angle again.
static float draw_body_heading(uintptr_t main, const uint8_t *p)
{
    if (gun_entry.adjusted_grip && gun_entry.player == p && gun_entry.game == draw_view.game &&
        gun_entry.room == draw_view.room && gun_entry.generation == draw_view.generation &&
        gun_entry.grip_gun == draw_view.gun && gun_entry.grip_slot == draw_view.game[0x5034] &&
        gun_entry.grip_serial == gun_entry.capture_epoch &&
        *(const uint32_t *)(main+INPUT_EPOCH) - gun_entry.capture_epoch <= 12)
        return gun_entry.grip_heading;
    return crm_atan2f(draw_view.dir[0], draw_view.dir[2]);
}

// Wep17 alone reads CameraPitch without consuming the pending draw turn.
float crm_matilda_draw_pitch(uintptr_t main, uint8_t *p, const void *camera)
{
    float pitch = ((float (*)(const void *))(main + 0x13b90))(camera);
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    resume_queued_draw(main, p, g);
    if (same_draw(main, p, g, 12) && draw_view.handler == main + CRM_MATILDA_MOVE &&
        g[0x5034] == CRM_MATILDA_SLOT && camera_gameplay(p, g) &&
        (*(const uint32_t *)(p + PLAYER_STATE) & 0xffffffu) == 0x600 &&
        (*(const uint64_t *)(main + HELD) & 0x810u) == 0x10u)
        *(float *)(p + PLAYER_YAW) = draw_body_heading(main, p);
    return pitch;
}

static int special_shoulder(uintptr_t main, const uint8_t *p, const uint8_t *g)
{
    if (!p || !g || !crm_gun_playable_rig(g))
        return 0;
    uintptr_t handler = *(const uintptr_t *)(main+0x1265a28);
    if (handler == main+0x342f90)
        return g[0x5034] == 14 && !(g[0x5035] & 1u);
    if (handler == main+0x31b9f0)
        return 1;
    return (handler == main+CRM_ADA_BOW_MOVE || handler == main+CRM_KRAUSER_BOW_MOVE) &&
           crm_bow_owner(main, g, p);
}

__attribute__((visibility("hidden"))) const uint8_t *crm_mine_pitch_owner;
static int throw_pitch_pending;

int crm_take_throw_pitch(uintptr_t main, uintptr_t p, float *normalized)
{
    const uint8_t *g = *(const uint8_t *const *)(main+GAME);
    if (!throw_pitch_pending || !same_draw(main, (const uint8_t *)p, g, 4) ||
        *(const uintptr_t *)(main+0x1265a28) != main+0x31b9f0 ||
        (*(const uint64_t *)(main+HELD) & 0x810u) != 0x10u ||
        gun_entry.player != (const uint8_t *)p || gun_entry.capture_epoch != *(const uint32_t *)(main+INPUT_EPOCH))
        return 0;
    throw_pitch_pending = 0;
    // The throw initializer has just sampled its own motion clip. Both
    // normalized values are subsequently cleared by the retail instruction.
    // Its other entry helper can also publish a world-target heading here.
    *(float *)(p+PLAYER_YAW) = gun_entry.yaw;
    *normalized = clamp_angle(gun_entry.pitch * CRM_AIM_CONTROL_GAIN, 1.57079633f) * .63661977f;
    return 1;
}

float crm_special_shoulder_pitch(const void *camera, uint8_t *p, uintptr_t main)
{
    float original = ((float (*)(const void *))(main+0x13b90))(camera);
    const uint8_t *g = *(const uint8_t *const *)(main+GAME);
    crm_mine_pitch_owner = 0;
    throw_pitch_pending = 0;
    if (!same_draw(main, p, g, 4) || !special_shoulder(main, p, g) || !camera_gameplay(p, g) ||
        *(const uint8_t *)(main+CAMERA_MODE) != CHASE ||
        (*(const uint64_t *)(main+HELD) & 0x810u) != 0x10u ||
        *(const uint32_t *)(p+PLAYER_STATE) != 0x600)
        return original;
    // These native controllers query 13b90 (which returns zero on Switch).
    // Seed their OWN upper-body input, leaving their clips, sights and shots
    // to their respective weapon handlers. No ordinary pose ticket is created.
    float snapshot[6];
    crm_gun_entry_seed(p, g, snapshot, main);
    if (gun_entry.player != p)
        return original;
    if (draw_view.handler == main+0x342f90)
        crm_mine_pitch_owner = p;
    throw_pitch_pending = draw_view.handler == main+0x31b9f0;
    float control = clamp_angle(gun_entry.pitch * CRM_AIM_CONTROL_GAIN, 1.57079633f);
    // All three callers double positive values before writing the controller.
    return control > 0.f ? control * .5f : control;
}

float crm_native_draw_turn(uintptr_t main, uint8_t *p)
{
    // The retail accessor consumes CameraMgr's pending rotation exactly once.
    float original = ((float (*)(void))(main + 0x14380))();
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    resume_queued_draw(main, p, g);
    if (!same_draw(main, p, g, 12) || !camera_gameplay(p, g) ||
        (*(const uint64_t *)(main + HELD) & 0x810u) != 0x10u ||
        (*(const uint32_t *)(p + PLAYER_STATE) & 0xffffffu) != 0x600)
        return original;
    float facing = *(const float *)(p + PLAYER_YAW);
    if (!(__builtin_fabsf(facing) <= 6.283186f))
        return original;
    float heading = draw_body_heading(main, p);
    if (draw_view.handler == main+0x342f90 && !special_shoulder(main, p, g))
        return original;  // Wep14's scope attachment belongs to its native zoom.
    int crossbow = draw_view.handler == main + CRM_ADA_BOW_MOVE;
    if (crossbow && !crm_bow_owner(main, g, p))
        return original;
    int prl = draw_view.handler == main + CRM_PRL_MOVE && g[0x5034] == CRM_PRL_SLOT;
    if (crossbow || prl || special_shoulder(main, p, g) ||
        draw_view.handler == main + 0x332cc0 || draw_view.handler == main + 0x333df0) {
        *(float *)(p + PLAYER_YAW) = heading;
        // The rifles and crossbow enqueue the return value on the draw animation.
        // The heading is already committed; a second turn would overshoot.
        return 0.f;
    }
    return wrap_angle(heading - facing);
}

static int rifle_draw(uintptr_t main, const uint8_t *p, const uint8_t *g)
{
    return (draw_view.handler == main + 0x332cc0 || draw_view.handler == main + 0x333df0) &&
           same_draw(main, p, g, 120) && (*(const uint64_t *)(main + HELD) & 0x810u) == 0x10u &&
           *(const uint16_t *)(p + PLAYER_STATE) == 0x600 && camera_state_allowed(p, g, ENTER_RIFLE_SCOPE);
}

// A collision can shorten the zoom, but the wall distance is only valid
// for the current position of the player and camera.
static float zoom_clearance(uintptr_t main, const float *eye, const float *dir, float depth)
{
    if (depth <= 1.f)
        return depth;
    float end[3], hit[4], normal[4];
    for (unsigned i = 0; i < 3; ++i)
        end[i] = eye[i] + depth*dir[i];
    if (!(((cam_ray_fn)(main + CAMERA_RAY))(hit, normal, eye[0], eye[1], eye[2],
                                           end[0], end[1], end[2]) & 1u))
        return depth;
    float along = 0.f;
    for (unsigned i = 0; i < 3; ++i)
        along += (hit[i]-eye[i])*dir[i];
    return __builtin_fmaxf(0.f, __builtin_fminf(depth, along - 24.f));
}

static struct {
    const uint8_t *player, *game;
    uint8_t *scope;
    uint32_t room, generation;
    float start[3], dir[3], depth, shown;
    uint32_t epoch;
} rifle_wall;

int crm_rifle_raise_view(uintptr_t main, float *eye, float *target)
{
    const uint8_t *p = draw_view.player;
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    if ((mode != CHASE && mode != ACTION_VIEW) || !rifle_draw(main, p, g))
        return 0;
    float distance = 0.f;
    for (unsigned i = 0; i < 3; ++i)
        distance += (eye[i] - draw_view.eye[i]) * draw_view.dir[i];
    if (!(distance > -5000.f && distance < 5000.f))
        return 0;
    distance = zoom_clearance(main, draw_view.eye, draw_view.dir, distance);
    for (unsigned i = 0; i < 3; ++i) {
        eye[i] = draw_view.eye[i] + distance * draw_view.dir[i];
        target[i] = eye[i] + 4096.f * draw_view.dir[i];
    }
    return 1;
}

void crm_rifle_enter(uintptr_t main, uint8_t *scope)
{
    rifle_wall.scope = 0;
    const uint8_t *p = draw_view.player;
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    if (!rifle_draw(main, p, g))
        return;
    draw_view.player = 0;
    const float *dir = draw_view.dir, *eye = draw_view.eye;
    const float *body = (const float *)(p + PLAYER_POS);
    float *lens = (float *)(scope + 0x100);
    float yaw = crm_atan2f(dir[0], dir[2]);
    float pitch = -crm_atan2f(dir[1], __builtin_sqrtf(dir[0]*dir[0] + dir[2]*dir[2]));
    float length = __builtin_sqrtf(lens[3]*lens[3] + lens[4]*lens[4] + lens[5]*lens[5]);
    float sn = crm_sinf(yaw), cs = crm_cosf(yaw);
    float offset[3] = {cs*lens[0] + sn*lens[2], lens[1], cs*lens[2] - sn*lens[0]};
    float depth = 0.f;
    for (unsigned i = 0; i < 3; ++i)
        depth += (body[i] + offset[i] - eye[i]) * dir[i];
    if (!(length > 1.f && length < 1.e6f && depth > -5000.f && depth < 5000.f))
        return;
    // Zoom along the old centre ray. Rotating the body towards a nearby
    // intersection produces a very different heading at shoulder distance.
    depth = __builtin_fmaxf(0.f, depth);
    float clear = zoom_clearance(main, eye, dir, depth);
    if (clear < depth) {
        float x = eye[0] - body[0], z = eye[2] - body[2];
        rifle_wall.start[0] = cs*x - sn*z;
        rifle_wall.start[1] = eye[1] - body[1];
        rifle_wall.start[2] = sn*x + cs*z;
        rifle_wall.dir[0] = cs*dir[0] - sn*dir[2];
        rifle_wall.dir[1] = dir[1];
        rifle_wall.dir[2] = sn*dir[0] + cs*dir[2];
        rifle_wall.depth = depth;
        rifle_wall.shown = clear;
        rifle_wall.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
        rifle_wall.room = draw_view.room;
        rifle_wall.generation = draw_view.generation;
        rifle_wall.player = p;
        rifle_wall.game = g;
        rifle_wall.scope = scope;
        depth = clear;
    }
    for (unsigned i = 0; i < 3; ++i) offset[i] = eye[i] + depth*dir[i] - body[i];
    lens[0] = cs*offset[0] - sn*offset[2];
    lens[1] = offset[1];
    lens[2] = sn*offset[0] + cs*offset[2];
    lens[3] = lens[4] = 0.f;
    lens[5] = length;
    *(float *)(p + PLAYER_YAW) = yaw;
    *(float *)(scope + 0x118) = clamp_angle(pitch, *(const float *)(scope + 0x130));
}

// Called by the native scope update even with gyro disabled. Move both
// optical endpoints through the native lens origin, leaving aim and zoom alone.
void crm_recover_scope_wall(uintptr_t main, uint8_t *scope)
{
    if (rifle_reload.kind == RIFLE_VIEW_REENTER && scope) {
        const uint8_t *p = *(const uint8_t *const *)(main + PLAYER);
        const uint8_t *g = *(const uint8_t *const *)(main + GAME);
        if (same_reload_view(main, p, g, *(const uintptr_t *)(main + 0x1265a28)) &&
            (*(const uint64_t *)(main + HELD) & 0x810u) == 0x10u &&
            scope == *(const uint8_t *const *)(main + 0x1131ec8) &&
            camera_state_allowed(p, g, ENTER_RIFLE_SCOPE)) {
            *(float *)(scope + 0x118) = rifle_reload.scope_pitch;
            *(float *)(scope + 0x13c) = rifle_reload.zoom;
            *(float *)(p + PLAYER_YAW) = rifle_reload.scope_yaw;
        }
        rifle_reload.kind = RIFLE_VIEW_NONE;
    }
    if (scope != rifle_wall.scope || !scope)
        return;
    const uint8_t *p = *(const uint8_t *const *)(main + PLAYER);
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    if (p != rifle_wall.player || g != rifle_wall.game ||
        *(const uint32_t *)(g + ROOM) != rifle_wall.room ||
        *(const uint32_t *)(main + 0xb2cc4c) != rifle_wall.generation) {
        rifle_wall.scope = 0;
        return;
    }
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    if (epoch == rifle_wall.epoch)
        return;
    rifle_wall.epoch = epoch;
    float dt = *(const float *)(g + 0xa4);
    if (!(dt > 0.f && dt <= 3.f))
        return;
    float yaw = *(const float *)(p + PLAYER_YAW);
    float sn = crm_sinf(yaw), cs = crm_cosf(yaw);
    const float *pos = (const float *)(p + PLAYER_POS), *a = rifle_wall.start, *v = rifle_wall.dir;
    float start[3] = {pos[0]+cs*a[0]+sn*a[2], pos[1]+a[1], pos[2]+cs*a[2]-sn*a[0]};
    float dir[3] = {cs*v[0]+sn*v[2], v[1], cs*v[2]-sn*v[0]};
    float clear = zoom_clearance(main, start, dir, rifle_wall.depth);
    rifle_wall.shown = __builtin_fminf(clear, rifle_wall.shown + 120.f*dt);
    float *lens = (float *)(scope + 0x100);
    for (unsigned i = 0; i < 3; ++i)
        lens[i] = a[i] + rifle_wall.shown*v[i];
    if (rifle_wall.shown >= rifle_wall.depth)
        rifle_wall.scope = 0;
}

static int ordinary_gun_controller(uintptr_t main, const uint8_t *game)
{
    uintptr_t handler = *(const uintptr_t *)(main + 0x1265a28) - main;
    return handler == 0x31cc60 || handler == 0x3270f0 || handler == 0x3351a0 ||
           (handler == CRM_MATILDA_MOVE && game[0x5034] == CRM_MATILDA_SLOT) ||
           (handler == CRM_PRL_MOVE && game[0x5034] == CRM_PRL_SLOT);
}

int crm_ordinary_gun_aim(uintptr_t main, const uint8_t *player, const uint8_t *game)
{
    if (!player || player != *(const uint8_t *const *)(main + PLAYER) ||
        *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        *(const uint16_t *)(player + PLAYER_STATE) != 0x600 || player[0x116] > 2 ||
        (*(const uint64_t *)(main + HELD) & 0x810u) != 0x10u ||
        !crm_has_weapon_controls(crm_campaign(game)) || !camera_gameplay(player, game))
        return 0;
    return ordinary_gun_controller(main, game);
}

void crm_center_gun_stance(uintptr_t main, uint8_t *player)
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (!crm_ordinary_gun_aim(main, player, game) || player[0x116] == 0)
        return;
    float *relative = (float *)(player + 0x524);
    float *body = (float *)(player + PLAYER_YAW);
    const float shoulder = .20943951f;  // 12 degrees of upper-body turn
    float dt = *(const float *)(game + 0xa4);
    if (!(__builtin_fabsf(*relative) > shoulder && __builtin_fabsf(*relative) <= .8f &&
          __builtin_fabsf(*body) <= 6.283186f && dt > 0.f && dt <= 3.f))
        return;
    // Native moving aim turns the arms relative to the hips. Transfer the
    // excess to the hips before the pose and shot solvers sample either angle.
    float step = clamp_angle(*relative - clamp_angle(*relative, shoulder), .07f * dt);
    *body = wrap_angle(*body + step);
    *relative -= step;
}


// The early bore solve corrects the changing draw clip to a world point.
// Carry the stock PlWepLockRand offset into that point until the solver
// releases it. After handoff the very same offset is already in the pose.
void crm_raise_native_sway(uintptr_t main, const uint8_t *p, const uint8_t *gun,
                           const float *muzzle, float *target)
{
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    if (!crm_ordinary_gun_aim(main, p, g) || p[0x116] != 1)
        return;
    const uint8_t *state = *(const uint8_t *const *)(p + 0x938);
    if (!state || !gun || *(const uint8_t *const *)(state + 0x38) != gun)
        return;
    // main+33e5ec writes the randomized, normalized pitch to the requested
    // controller value. Its neutral pitch and yaw are stored in radians.
    float pitch = *(const float *)(main + 0x1265a0c) * 1.57079633f -
                  *(const float *)(state + 0x28);
    float yaw = *(const float *)(p + 0x524) - *(const float *)(state + 0x2c);
    float limit = *(const float *)(gun + 0x3e0) + .00001f;
    if (!(limit > 0.f && limit < 1.57f && __builtin_fabsf(pitch) <= limit &&
          __builtin_fabsf(yaw) <= limit) || (pitch == 0.f && yaw == 0.f))
        return;
    pitch /= CRM_AIM_CONTROL_GAIN;
    float x = target[0] - muzzle[0], y = target[1] - muzzle[1], z = target[2] - muzzle[2];
    float flat = __builtin_sqrtf(x*x + z*z);
    if (!(flat > 1.f))
        return;
    float sp = crm_sinf(pitch), cp = crm_cosf(pitch);
    float sy = crm_sinf(yaw), cy = crm_cosf(yaw);
    float ratio = (flat*cp - y*sp) / flat;
    target[0] = muzzle[0] + (cy*x + sy*z)*ratio;
    target[1] = muzzle[1] + y*cp + flat*sp;
    target[2] = muzzle[2] + (cy*z - sy*x)*ratio;
}

static uint32_t hash_bytes(uint32_t hash, const uint8_t *data, unsigned size)
{
    for (unsigned i = 0; i < size; ++i)
        hash = (hash ^ data[i]) * 16777619u;
    return hash;
}

static uint32_t motion_hash(const uint8_t *data, unsigned size, unsigned table, unsigned channels)
{
    uint32_t hash = hash_bytes(2166136261u, data, table);
    // On first decode the game relocates the FCV's channel offsets in place.
    // Preserve every byte in the fingerprint, using file-relative addresses.
    for (unsigned i = 0; i < channels; ++i) {
        uint64_t offset;
        __builtin_memcpy(&offset, data + table, sizeof offset);
        if (offset >= (uintptr_t)data && offset - (uintptr_t)data < size)
            offset -= (uintptr_t)data;
        if (offset >= size)
            return 0;
        hash = hash_bytes(hash, (const uint8_t *)&offset, sizeof offset);
        table += sizeof offset;
    }
    return hash_bytes(hash, data + table, size - table);
}

static const uint8_t *matched_holster_grip(uintptr_t main, const uint8_t *player,
                                     const uint8_t *draw, const uint16_t *events)
{
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    const uint8_t *pose = (const uint8_t *)(main + 0xb2cd20);
    crm_handgun_draw.player = 0;
    if (!player || !draw || !events || !crm_gun_playable_rig(g) || !camera_gameplay(player, g) ||
        player != *(const uint8_t *const *)(main + PLAYER) ||
        player != *(const uint8_t *const *)pose || *(const uint32_t *)(pose + 0x18) != 1 ||
        *(const uintptr_t *)(main + 0x1265a28) != main + 0x31cc60 ||
        (*(const uint32_t *)(player + PLAYER_STATE) & 0xffffffu) != 0x600u ||
        *(const uint32_t *)(pose + 0x1c) != *(const uint32_t *)(main + 0xb2cf60))
        return 0;
    const uint32_t *arc = *(const uint32_t *const *)(g + 0x58);
    if (!arc || arc[0] < 37 || arc[0] > 512 ||
        arc[0x88/4] < 16 + 4 * arc[0] || arc[0x9c/4] > 0x1000000 ||
        arc[0x88/4] >= arc[0x8c/4] || arc[0x8c/4] > arc[0x98/4] ||
        arc[0x98/4] >= arc[0x9c/4] || arc[0x8c/4] - arc[0x88/4] != 3840 ||
        arc[0x9c/4] - arc[0x98/4] != 5728 ||
        draw != (const uint8_t *)arc + arc[0x88/4] ||
        (const uint8_t *)events != (const uint8_t *)arc + arc[0x8c/4] || events[0] != 15)
        return 0;
    // WEP38 and WEP54 share the same two FCVs. The stock Leon clips have
    // different contents. Model/texture replacements may move these entries.
    const uint8_t *ready = (const uint8_t *)arc + arc[0x98/4];
    if (!motion_joint_ids(ready, 5728, player[0x11a]) ||
        motion_hash(draw, 3840, 76, 22) != 0x77e1fabeu ||
        motion_hash(ready, 5728, 80, 24) != 0x72773941u)
        return 0;
    crm_handgun_draw.gun = *(const uint8_t *const *)(pose + 8);
    crm_handgun_draw.serial = *(const uint32_t *)(pose + 0x1c);
    crm_handgun_draw.player = player;
    return ready;
}

static int left_active(uintptr_t main)
{
    const int32_t *left = (const int32_t *)(main + LEFT_XY);
    return left[0] || left[1];
}

// The outgoing draw loops one frame before the native ready handler installs
// its clip. Keep the last sampled pose for that tick; the caller consumes
// the completion flag and performs its usual state change.
static unsigned finish_draw_before_wrap(uint8_t *p, const uint8_t *g)
{
    float frame = *(const float *)(p + 0x2fc);
    unsigned count = *(const uint16_t *)(p + 0x300);
    float speed = *(const float *)(p + 0x304);
    float dt = *(const float *)(g + 0xa4);
    float step = speed * dt;
    // The native interpolator blends the last key back to key zero.
    if (count > 1 && frame >= 0.f && frame < count && dt > 0.f && dt <= 3.f &&
        step > 0.f && step < count && frame + step > (float)(count - 1) + .001f) {
        uint16_t *flags = (uint16_t *)(p + 0x27e);
        *flags |= 1u;
        return *flags;
    }
    return 0;
}

unsigned crm_handgun_draw_end(uint8_t *p, uintptr_t main)
{
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    if (p == *(const uint8_t *const *)(main + PLAYER) && crm_gun_playable_rig(g) && camera_gameplay(p, g) &&
        *(const uint32_t *)(p + PLAYER_STATE) == 0x04010600u && !g[0x86ff] &&
        *(const uintptr_t *)(main + 0x1265a28) == main + 0x31cc60 &&
        (*(const uint64_t *)(main + HELD) & 0x810u) == 0x10u) {
        unsigned done = finish_draw_before_wrap(p, g);
        if (done)
            return done;
    }
    return ((unsigned (*)(uint8_t *))(main + 0x2b6400))(p);
}

// Native knife input at 0x338330 has the same actor/availability checks
// for both control layouts. Evaluate them independently of the held button
// so the same owner can finish its outgoing sheath.
int crm_knife_playable_rig(const uint8_t *g)
{
    if (!crm_gun_playable_rig(g))
        return 0;
    unsigned actor = g[CHARACTER];
    return actor == 0 || actor == 4 || (actor == 2 && !g[0x84f1]);
}

int crm_knife_owner(uintptr_t main, const uint8_t *p, const uint8_t *g)
{
    if (p != *(const uint8_t *const *)(main + PLAYER) ||
        !crm_knife_playable_rig(g) || !camera_gameplay(p, g))
        return 0;
    const int8_t *weapon = *(const int8_t *const *)(p + 0x938);
    return weapon && weapon[0x4e] <= 0;
}

unsigned crm_knife_draw_end(uint8_t *p, void *argument, uintptr_t main)
{
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    crm_knife_ready.player = 0;
    if (crm_knife_owner(main, p, g) &&
        *(const uint32_t *)(p + PLAYER_STATE) == 0x04010b00u && !g[0x86ff] &&
        (*(const uint64_t *)(main + HELD) & 0x810u) == 0x800u) {
        crm_knife_ready.player = p;
        crm_knife_ready.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
        unsigned done = finish_draw_before_wrap(p, g);
        if (done)
            return done;
    }
    return ((unsigned (*)(uint8_t *, void *))(main + 0x2b7c60))(p, argument);
}

void crm_action_camera_observe(unsigned classification, const uint8_t *player,
                               uint32_t room, const Transition *transition, uintptr_t main)
{
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (!classification || (mode != CHASE && mode != ACTION_VIEW) ||
        !camera_gameplay(player, game) || player != *(const uint8_t *const *)(main + PLAYER)) {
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
    if (!match || !camera_gameplay(player, game) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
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
    if (kind == KNIFE && knife_sheath.player == player && knife_sheath.game == game &&
        knife_sheath.room == action.room && knife_sheath.generation == action.generation) {
        // Invert the native free-look curve (sin pitch is -0.35 at centre).
        // Also hand back vertical movement made while the blade was raised.
        transition->pitch = free_pitch_control(knife_sheath.pitch);
        transition->flags |= FREE_PITCH;
    }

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
        !camera_gameplay(player, game) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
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

float crm_knife_stick_y(uintptr_t main);
float crm_aim_stick_axis(uintptr_t main, unsigned vertical);

static struct {
    const uint8_t *p, *g;
    enum CrmCampaign campaign;
    uint32_t room, epoch, generation;
    float yaw, pitch, offset[3], last_pos[3], shown_offset[3], pivot, obstruction;
    unsigned active, free_frames, health, grab;
    unsigned field_action, rear_serial;
    float settled;
} damage_view;

static int settle_release_yaw(uintptr_t main, const uint8_t *player, uint32_t room,
                              uint32_t generation, uint32_t serial, float yaw);

// Routine 4 is shared by enemy holds and player-initiated actions. A native
// catch flag or a loss of health identifies an enemy hold. Keep recognizing
// its remaining animation frames after the one-tick evidence has cleared.
static int enemy_reaction(uintptr_t main, const uint8_t *p, const uint8_t *g)
{
    unsigned routine = p ? p[PLAYER_STATE] : 0;
    if (routine != 4 || !g)
        return routine >= 1 && routine <= 3;
    if (*(const uint32_t *)(g+0x5094) & 0xa000u)
        return 1;
    return damage_view.p == p && damage_view.g == g &&
           damage_view.room == *(const uint32_t *)(g+ROOM) &&
           damage_view.campaign == crm_campaign(g) &&
           damage_view.generation == *(const uint32_t *)(main+TRANSITION+12) &&
           *(const uint32_t *)(main+INPUT_EPOCH) - damage_view.epoch <= 2 &&
           (damage_view.grab || *(const uint16_t *)(g+HEALTH) < damage_view.health);
}

/* Keep the last displayed field camera across damage. A reaction can stay in
 * Chase the whole time while the native table rotates both the eye and ray. */
static int damage_orbit(uintptr_t main, const uint8_t *p, const uint8_t *g, float *eye,
                        float *target, int (*manual)(void))
{
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    unsigned state = p ? *(const uint16_t *)(p + PLAYER_STATE) : 0;
    unsigned reaction = state & 0xff;
    unsigned health = g ? *(const uint16_t *)(g+HEALTH) : 0;
    int hit = enemy_reaction(main, p, g);
    if (!camera_state_allowed(p,g,hit || (damage_view.active && !damage_view.field_action &&
                                          damage_view.p == p && !reaction)) ||
        (mode != CHASE && mode != ACTION_VIEW)) {
        damage_view.p = 0;
        return 0;
    }
    const float *pos = (const float *)(p + PLAYER_POS);
    float x = target[0]-eye[0], y = target[1]-eye[1], z = target[2]-eye[2];
    float h = __builtin_sqrtf(x*x + z*z), length = __builtin_sqrtf(h*h + y*y);
    float dt = *(const float *)(g+0xa4);
    if (!(h > 1.f && length < 1.e6f && dt > 0.f && dt <= 3.f)) {
        damage_view.p = 0;
        return 0;
    }
    uint32_t room = *(const uint32_t *)(g+ROOM);
    uint32_t epoch = *(const uint32_t *)(main+INPUT_EPOCH);
    Transition *tr = (Transition *)(main+TRANSITION);
    enum CrmCampaign campaign = crm_campaign(g);
    uint32_t gap = epoch-damage_view.epoch;
    int same = damage_view.p == p && damage_view.g == g && damage_view.campaign == campaign && room == damage_view.room &&
               tr->generation == damage_view.generation && gap <= 2;
    for (int i=0; same && i<3; ++i)
        same = __builtin_fabsf(pos[i]-damage_view.last_pos[i]) < 850.f;
    damage_view.grab = reaction == 4 && same && hit;
    damage_view.health = health;
    if (!same)
        damage_view.active = 0;
    uint64_t buttons = *(const uint64_t *)(main+HELD);
    int free = (state & 0xfcffu) == 0 && !(buttons & 0x810u);
    // Field doors and partner catches use the player callback (routine 4).
    // Climbing, vaulting and dropping use Move's own action routines. In
    // camera 17 these actions author the picture, even for the last one or
    // two already-walkable frames. Observe it without changing the shot.
    int field = mode == ACTION_VIEW && !hit && camera_gameplay(p,g) &&
                (state == 4 || state == 0x104 || state == 0x700 || state == 0x800 ||
                 state == 0xc00 || state == 0xe00 || state == 0x1000 ||
                 (same && damage_view.field_action && free));
    if (!hit && (field || (same && damage_view.field_action))) {
        const uint8_t *manager = *(const uint8_t *const *)(main+0xb25e30);
        if (manager && *(const uintptr_t *)(manager+0x278) && !(*(const uint32_t *)(manager+0x50) & 0x40)) {
            // CameraMain copies this shot over the field camera at FE3C.
            damage_view.p = 0;
            return 0;
        }
    }
    if (mode == ACTION_VIEW && !hit && !field) {
        damage_view.p = 0;
        return 0;
    }
    // Damage can return to idle for one display copy before the weapon
    // accepts a buffered draw. Keep the hit orbit through this short handoff.
    int queued = (state & 0xfcffu) == 0 && same && damage_view.active && !damage_view.field_action &&
                 (buttons & 0x810u) == 0x10u &&
                 same_draw(main,p,g,2) && camera_gameplay(p,g) && ordinary_gun_controller(main,g);
    if (queued)
        draw_view.queued_draw = 1;
    float native_yaw = crm_atan2f(x,z), native_pitch = crm_atan2f(y,h);
    if (field || !(same && (hit || queued || (free && damage_view.active)))) {
        /* Events, scopes, death and reloads own their native camera. A clean
         * chase or aimed frame can subsequently be interrupted by damage. */
        if (!field && (hit || !(free || state == 0x600 || state == KNIFE))) {
            damage_view.p = 0;
            return 0;
        }
        damage_view.p = p;
        damage_view.g = g;
        damage_view.room = room;
        damage_view.campaign = campaign;
        damage_view.generation = tr->generation;
        damage_view.epoch = epoch;
        damage_view.active = damage_view.field_action = field;
        damage_view.free_frames = 0;
        damage_view.rear_serial = *(const uint32_t *)(main+REAR_TURN+0x8c);
        damage_view.settled = 0.f;
        damage_view.obstruction = 0.f;
        damage_view.yaw = native_yaw;
        damage_view.pitch = native_pitch;
        for (int i=0; i<3; ++i) {
            damage_view.last_pos[i] = pos[i];
            damage_view.shown_offset[i] = damage_view.offset[i] = eye[i]-pos[i];
        }
        float depth = -(damage_view.offset[0]*x + damage_view.offset[2]*z)/h;
        damage_view.pivot = __builtin_fmaxf(400.f,__builtin_fminf(2100.f,damage_view.offset[1]+depth*y/h));
        return 0;
    }

    damage_view.active = 1;
    damage_view.epoch = epoch;
    damage_view.free_frames = (hit || queued) ? 0 : damage_view.free_frames+gap;
    if (free && *(const uint32_t *)(main+REAR_TURN+0x8c) != damage_view.rear_serial &&
        settle_release_yaw(main,p,room,tr->generation,damage_view.rear_serial,damage_view.yaw) == 1) {
        damage_view.p = 0;
        return 0;  // The player explicitly requested a new rear view.
    }
    int stick = manual && manual();
    if (stick && gap) {
        float yaw_step = -.06f * crm_aim_stick_axis(main,0) * dt * gap;
        damage_view.yaw = wrap_angle(damage_view.yaw+yaw_step);
        damage_view.pitch = clamp_angle(damage_view.pitch + .025f*crm_knife_stick_y(main)*dt*gap, 1.3f);
        float s = crm_sinf(yaw_step), c = crm_cosf(yaw_step);
        float ox = damage_view.offset[0], oz = damage_view.offset[2];
        damage_view.offset[0] = c*ox + s*oz;
        damage_view.offset[2] = c*oz - s*ox;
    }
    /* Chase creates a fresh horizontal pin and pitch filter after the hit.
     * Adjust its two yaw bases by the same angle, preserving their separation.
     * Release ownership only after the displayed native ray agrees. */
    if (free) {
        float walk_pitch = __builtin_fmaxf(-1.0159853f,__builtin_fminf(.30469265f,damage_view.pitch));
        damage_view.pitch += clamp_angle(walk_pitch-damage_view.pitch,.025f*dt*gap);
    }
    int ready = 0;
    if (free && tr->player == (uintptr_t)p && tr->room == room && tr->action == 0) {
        uint32_t *lock = (uint32_t *)(main+ORBIT_LOCK);
        uint32_t unlocked = 0;
        if (__atomic_compare_exchange_n(lock,&unlocked,1u,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) {
            uint8_t *pin = (uint8_t *)lock, *pitch = (uint8_t *)(main+ORBIT_PITCH);
            if (*(const uint8_t **)(pin+8) == p && *(uint32_t *)(pin+4) &&
                *(const uint8_t **)(pitch+8) == p && *(uint32_t *)(pitch+4)) {
                float correction = wrap_angle(damage_view.yaw-*(float *)(pin+0x10));
                *(float *)(pin+0x14) = wrap_angle(*(float *)(pin+0x14)+correction);
                *(float *)(pin+0x10) = damage_view.yaw;
                *(float *)pitch = tr->pitch = free_pitch_control(damage_view.pitch);
                tr->flags |= FREE_PITCH;
                ready = 1;
            }
            __atomic_store_n(lock,0u,__ATOMIC_RELEASE);
        }
    }
    // The orbit pins can still contain the former body heading on the first
    // walking frame. A native eye on that side is unsafe to combine with the
    // direction on screen. Start easing the boom once its axes agree.
    int aligned = ready && __builtin_fabsf(wrap_angle(native_yaw-damage_view.yaw)) < .012f &&
                   __builtin_fabsf(native_pitch-damage_view.pitch) < .012f;
    if (aligned)
        damage_view.settled += dt*gap;
    else if (damage_view.settled > 0.f) {
        __builtin_memcpy(damage_view.offset,damage_view.shown_offset,sizeof damage_view.offset);
        damage_view.settled = 0.f;
    }
    float proposed[3], point[4], normal[4];
    for (int i=0; i<3; ++i) {
        proposed[i] = pos[i]+damage_view.offset[i];
        damage_view.last_pos[i] = pos[i];
    }
    /* Once the field solver is back, ease its collision-resolved boom in.
     * Keep the old boom relative to the moving player during the flinch. */
    float t = __builtin_fminf(1.f,damage_view.settled/9.f);
    t *= t*(3.f-2.f*t);
    for (int i=0; i<3; ++i)
        proposed[i] += t*(eye[i]-proposed[i]);
    cam_ray_fn ray = (cam_ray_fn)(main+CAMERA_RAY);
    float pivot[3] = {pos[0], pos[1]+damage_view.pivot, pos[2]};
    int contact = ray(point,normal,pivot[0],pivot[1],pivot[2],proposed[0],proposed[1],proposed[2]) & 1u;
    if (contact || damage_view.obstruction > 0.f) {
        // The native impact camera can point the opposite way. Keep the eye
        // on this boom and shorten it to the wall, with native safety margin.
        float d[3] = {proposed[0]-pivot[0], proposed[1]-pivot[1], proposed[2]-pivot[2]};
        float n = __builtin_sqrtf(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]);
        if (!(n > 1.f && n < 1.e5f)) {
            damage_view.active = 0;
            return 0;
        }
        float clear = n;
        if (contact) {
            float along = ((point[0]-pivot[0])*d[0]+(point[1]-pivot[1])*d[1]+(point[2]-pivot[2])*d[2])/n;
            if (!(along >= 0.f && along <= n+1.f)) {
                damage_view.active = 0;
                return 0;
            }
            clear = __builtin_fmaxf(1.f, along-45.f);
        }
        damage_view.obstruction = __builtin_fmaxf(n-clear, damage_view.obstruction-120.f*dt*gap);
        float scale = __builtin_fmaxf(1.f, n-damage_view.obstruction)/n;
        for (unsigned i=0; i<3; ++i)
            proposed[i] = pivot[i]+scale*d[i];
    }
    for (unsigned i=0; i<3; ++i) {
        eye[i] = proposed[i];
        damage_view.shown_offset[i] = eye[i] - pos[i];
    }
    set_view_ray(eye,target,damage_view.yaw,damage_view.pitch,length);
    if (t >= 1.f) {
        damage_view.active = 0;
        damage_view.field_action = 0;
    }
    return 1;
}

// A native hit reaction may leave its last display eye fixed briefly while
// Chase has already allowed Leon to walk. Observe the final display copy so
// camera-table movement and earlier copies cannot seed a second correction.
int crm_hit_return_view(uintptr_t main, float *eye, float *target, int (*manual)(void))
{
    static struct {
        const uint8_t *player, *game;
        uint32_t room, generation, hit_epoch, epoch;
        enum CrmCampaign campaign;
        float pos[3], native[3], shown[3];
        float release_pitch, shown_pitch, pitch_time;
        int carrying, pitch_pending, pitch_seeded;
    } view;
    const uint8_t *p = *(const uint8_t *const *)(main + PLAYER);
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    unsigned state = p ? *(const uint16_t *)(p + PLAYER_STATE) : 0;
    int hit = (state & 0xffu) == 1 || (state & 0xffu) == 2;
    if (damage_orbit(main, p, g, eye, target, manual)) {
        view.player = 0;
        return 1;
    }
    if (!hit && !view.player)
        return 0;
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    if (!camera_gameplay(p, g) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (!hit && ((state & 0xfcffu) != 0 || (*(const uint64_t *)(main + HELD) & 0x810u)))) {
        view.player = 0;
        return 0;
    }
    const float *pos = (const float *)(p + PLAYER_POS);
    uint32_t room = *(const uint32_t *)(g + ROOM);
    uint32_t gen = ((const Transition *)(main + TRANSITION))->generation;
    enum CrmCampaign campaign = crm_campaign(g);
    if (!hit && (view.player != p || view.game != g || view.campaign != campaign || room != view.room ||
        gen != view.generation || epoch - view.epoch > 2 || (epoch - view.hit_epoch > 72 && !view.pitch_seeded))) {
        view.player = 0;
        return 0;
    }
    float native[3] = {eye[0], eye[1], eye[2]};
    int changed = 0, pitch_changed = 0;
    if (hit) {
        view.hit_epoch = epoch;
        view.campaign = campaign;
        float x = target[0] - eye[0], y = target[1] - eye[1], z = target[2] - eye[2];
        float h = __builtin_sqrtf(x*x + z*z);
        view.pitch_seeded = 0;
        view.pitch_time = 0.f;
        view.pitch_pending = campaign != CRM_CAMPAIGN_OTHER && h > 1.f && h < 1.e6f &&
                             __builtin_fabsf(y) < 2.f*h;
        if (view.pitch_pending) {
            view.shown_pitch = crm_atan2f(y, h);
            view.release_pitch = free_pitch_control(view.shown_pitch);
        }
    } else {
        if ((view.pitch_pending || view.pitch_seeded) && manual && manual())
            view.pitch_pending = view.pitch_seeded = 0;
        if (epoch - view.hit_epoch > MAX_RETURN_TICKS)
            view.pitch_pending = 0;
        // Chase allocates a fresh, level orbit after damage. Seed that orbit
        // once from the actual last reaction frame, before its filter settles.
        if (view.pitch_pending) {
            uint32_t *lock = (uint32_t *)(main + ORBIT_LOCK);
            uint32_t expected = 0;
            if (__atomic_compare_exchange_n(lock, &expected, 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
                uint8_t *orbit = (uint8_t *)(main + ORBIT_PITCH);
                Transition *tr = (Transition *)(main + TRANSITION);
                if (*(const uint8_t *const *)(orbit + 8) == p && *(const uint32_t *)(orbit + 4) == 1 &&
                    tr->player == (uintptr_t)p && tr->room == room && tr->generation == gen &&
                    tr->action == 0 && (tr->flags & HAVE)) {
                    *(float *)orbit = tr->pitch = view.release_pitch;
                    tr->flags |= FREE_PITCH;
                    view.pitch_pending = 0;
                    view.pitch_seeded = 1;
                }
                __atomic_store_n(lock, 0u, __ATOMIC_RELEASE);
            }
        }
        // The first neutral Chase tables are already tilted for the hit.
        // Applying the newly seeded orbit to those tables tilts them twice.
        // Publish the reaction slope until the free table has taken over.
        if (view.pitch_seeded) {
            float dt = *(const float *)(g + 0xa4);
            float step = (epoch - view.epoch) * dt;
            view.pitch_time += step;
            if (!(dt > 0.f && dt <= 3.f)) {
                view.pitch_seeded = 0;
            } else {
                float x = target[0] - eye[0], z = target[2] - eye[2];
                float h = __builtin_sqrtf(x*x + z*z);
                if (h > 1.f && h < 1.e6f) {
                    if (view.pitch_time > 12.f) {
                        // A short camera boom can take longer to settle. Join
                        // its live direction at a bounded rate instead of
                        // exposing whatever angle it has on a timeout frame.
                        float delta = crm_atan2f(target[1] - eye[1], h) - view.shown_pitch;
                        if (__builtin_fabsf(delta) <= .0005f)
                            view.pitch_seeded = 0;
                        else
                            view.shown_pitch += clamp_angle(delta, .015f * step);
                    }
                    if (view.pitch_seeded) {
                        target[1] = eye[1] + h * crm_sinf(view.shown_pitch) / crm_cosf(view.shown_pitch);
                        pitch_changed = 1;
                    }
                } else
                    view.pitch_seeded = 0;
            }
        }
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
                float pivot_y = target[1];
                if (!(ray(point, normal, native[0], native[1], native[2], next[0], next[1], next[2]) & 1u) &&
                    !(ray(point, normal, pos[0], pivot_y, pos[2], next[0], next[1], next[2]) & 1u)) {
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
    return changed || pitch_changed;
}

// Keep Leon's framing through the draw while the native eye changes shoulder
// and his body turns. Store the angular separation from his upper body, so
// turning or walking during the draw can still move the camera immediately.
static int knife_angles(const float *eye, const float *point, float height,
                        float *yaw, float *pitch, float *length)
{
    float x = point[0] - eye[0], y = point[1] + height - eye[1], z = point[2] - eye[2];
    float h = __builtin_sqrtf(x*x + z*z);
    *length = __builtin_sqrtf(h*h + y*y);
    if (!(h > 1.f && *length < 1.e6f))
        return 0;
    *yaw = crm_atan2f(x, z);
    *pitch = crm_atan2f(y, h);
    return 1;
}

// When a back wall forces the eye inside Leon's upper body, use the clear
// space above his shoulder along the wall. The optical ray stays unchanged.
static float visible_slide(float max_move, float margin, float towards_edge)
{
    if (towards_edge > .001f)
        return __builtin_fminf(max_move, __builtin_fmaxf(0.f, margin) / towards_edge);
    return max_move;
}

// Ready animations move the head while the player stands still. Use the
// same character-relative reference as the open shoulder camera. Knife
// attack and holster still need the animated head for close-wall clearance.
static const float *framing_head(const uint8_t *player, float *reference, float root_framing)
{
    if (root_framing >= 1.f || player[0x11a] < 5)
        return reference;
    uintptr_t joint = *(const uintptr_t *)(player + 0x108);
    for (unsigned i = 0; i < 4 && joint; ++i)
        joint = player[9] & 32u ? joint + 0x1f0 : *(const uintptr_t *)(joint + 0x108);
    if (!joint)
        return reference;
    const float *head = (const float *)(joint + 0x80);
    float dx = head[0]-reference[0], dy = head[1]-reference[1], dz = head[2]-reference[2];
    if (!(dx*dx + dy*dy + dz*dz < 2000.f*2000.f))
        return reference;
    if (root_framing <= 0.f)
        return head;
    // An attack can start/end without a change in the physical head. Avoid
    // changing the wall slide by switching anchors on just that frame.
    float t = root_framing*root_framing*(3.f-2.f*root_framing);
    for (unsigned i = 0; i < 3; ++i)
        reference[i] += (1.f-t)*(head[i]-reference[i]);
    return reference;
}

// A pivot ray can already be off the shoulder before the wall slide,
// especially when a second draw starts from a collision-shortened return.
// Move the eye parallel to the screen, preserving the player's look angles.
static void blade_close_frame(cam_ray_fn ray, const uint8_t *p, const float *pivot,
                              float *eye, float yaw, float pitch, float root_framing)
{
    float dx = eye[0]-pivot[0], dy = eye[1]-pivot[1], dz = eye[2]-pivot[2];
    if (dx*dx + dy*dy + dz*dz > 750.f*750.f)
        return;
    float reference[3] = {pivot[0], pivot[1]+100.f, pivot[2]};
    const float *head = framing_head(p, reference, root_framing);
    if (!head)
        return;
    float sy = crm_sinf(yaw), cy = crm_cosf(yaw), sp = crm_sinf(pitch), cp = crm_cosf(pitch);
    float x = head[0]-eye[0], y = head[1]+105.f-eye[1], z = head[2]-eye[2];
    float flat = x*sy + z*cy, depth = __builtin_fmaxf(1.f, flat*cp + y*sp);
    float right = -x*cy+z*sy, up = y*cp-flat*sp;
    float side = right - clamp_angle(right, .56f*depth);
    float lift = up - clamp_angle(up, .30f*depth);
    if (__builtin_fabsf(side) + __builtin_fabsf(lift) < 1.f)
        return;
    float next[3] = {eye[0]-cy*side-sy*sp*lift, eye[1]+cp*lift, eye[2]+sy*side-cy*sp*lift};
    float hit[4], normal[4];
    if (!(ray(hit, normal, pivot[0], pivot[1], pivot[2], next[0], next[1], next[2]) & 1u))
        for (unsigned i = 0; i < 3; ++i)
            eye[i] = next[i];
}

static void blade_wall_clearance(cam_ray_fn ray, const uint8_t *player, const float *pivot, float *eye,
                                 float view_yaw, float view_pitch, const float *normal, float root_framing)
{
    float delta[3];
    float length2 = 0.f;
    for (unsigned i = 0; i < 3; ++i) {
        delta[i] = eye[i] - pivot[i];
        length2 += delta[i]*delta[i];
    }
    if (length2 >= 700.f*700.f)
        return;
    float sy = crm_sinf(view_yaw), cy = crm_cosf(view_yaw);
    float side[3] = {-.65f*cy, 1.f, .65f*sy};
    if (normal) {
        float n2 = normal[0]*normal[0] + normal[1]*normal[1] + normal[2]*normal[2];
        if (n2 > .01f && n2 < 100.f) {
            float dot = (side[0]*normal[0] + side[1]*normal[1] + side[2]*normal[2]) / n2;
            for (unsigned i = 0; i < 3; ++i)
                side[i] -= dot*normal[i];
        }
    }
    float room = 700.f - __builtin_sqrtf(length2), trial[3], hit[4], surface[4];
    // Bound the wall slide against the visible head, not just the boom
    // length. Otherwise a wall tangent nearly parallel to the screen can
    // move the whole character out of frame even when the scene is clear.
    float reference[3] = {pivot[0], pivot[1]+100.f, pivot[2]};
    const float *head = framing_head(player, reference, root_framing);
    if (head) {
        float x = head[0]-eye[0], y = head[1]+105.f-eye[1], z = head[2]-eye[2];
        float sp = crm_sinf(view_pitch), cp = crm_cosf(view_pitch);
        float flat = x*sy+z*cy, side_flat = side[0]*sy+side[2]*cy;
        float depth = flat*cp + y*sp, along = side_flat*cp + side[1]*sp;
        float right = -x*cy+z*sy, across = -side[0]*cy+side[2]*sy;
        float up = y*cp-flat*sp, lift = side[1]*cp-side_flat*sp;
        room = visible_slide(room, .62f*depth + right, .62f*along + across);
        room = visible_slide(room, .62f*depth - right, .62f*along - across);
        room = visible_slide(room, .31f*depth + up, .31f*along + lift);
    }
    for (unsigned i = 0; i < 3; ++i) {
        delta[i] += room*side[i];
        trial[i] = pivot[i] + delta[i];
    }
    float reach = __builtin_sqrtf(delta[0]*delta[0] + delta[1]*delta[1] + delta[2]*delta[2]);
    if (reach <= 1.f)
        return;
    float scale = 1.f;
    if (ray(hit, surface, pivot[0], pivot[1], pivot[2], trial[0], trial[1], trial[2]) & 1u) {
        float along = ((hit[0]-pivot[0])*delta[0] + (hit[1]-pivot[1])*delta[1] +
                       (hit[2]-pivot[2])*delta[2]) / reach;
        scale = __builtin_fmaxf(0.f, __builtin_fminf(1.f, (along - 45.f)/reach));
    }
    if (scale*scale*reach*reach > length2)
        for (unsigned i = 0; i < 3; ++i)
            eye[i] = pivot[i] + scale*delta[i];
}

// Rotate the collision-resolved shoulder boom about Leon, so keeping the
// horizon also keeps his upper body in the picture. Clip the new boom to
// scenery and check the path from the existing eye before moving it.
static void shoulder_eye_direction(uintptr_t main, float *eye, const uint8_t *player, float distance,
                                   float yaw, float pitch, float view_yaw, float view_pitch,
                                   float *obstruction, float elapsed, float root_framing)
{
    const float *pos = (const float *)(player + PLAYER_POS);
    float y = pos[1] + DRAW_FRAMING_HEIGHT;
    float length = distance;
    if (!(distance > 0.f)) {
        float x = eye[0] - pos[0], z = eye[2] - pos[2], dy = eye[1] - y;
        float horizontal2 = x*x + z*z;
        length = __builtin_sqrtf(horizontal2 + dy*dy);
        if (!(horizontal2 > 1.f && length < 1.e5f))
            return;
    }
    float scale = -crm_cosf(pitch);
    float dir[3] = {crm_sinf(yaw) * scale, -crm_sinf(pitch), crm_cosf(yaw) * scale};
    float dest[3] = {pos[0] + length*dir[0], y + length*dir[1], pos[2] + length*dir[2]};
    if (!obstruction && __builtin_fabsf(dest[0] - eye[0]) + __builtin_fabsf(dest[1] - eye[1]) +
        __builtin_fabsf(dest[2] - eye[2]) < 1.f)
        return;
    const cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
    float hit[4], normal[4];
    float clear = length;
    int contact = ray(hit, normal, pos[0], y, pos[2], dest[0], dest[1], dest[2]) & 1u;
    if (contact) {
        float along = (hit[0]-pos[0])*dir[0] + (hit[1]-y)*dir[1] + (hit[2]-pos[2])*dir[2] - 45.f;
        if (along <= 1.f && distance <= 0.f)
            return;
        clear = __builtin_fmaxf(1.f, __builtin_fminf(length, along));
    }
    if (obstruction) {
        // Clip immediately on contact, then release toward the current shoulder.
        // An extra display copy in the same tick must not advance the return.
        *obstruction = __builtin_fmaxf(length-clear, *obstruction - 120.f*elapsed);
        clear = __builtin_fmaxf(1.f, length-*obstruction);
    }
    if (clear < length) {
        dest[0] = pos[0] + clear*dir[0];
        dest[1] = y + clear*dir[1];
        dest[2] = pos[2] + clear*dir[2];
        if (distance > 0.f) {
            float pivot[3] = {pos[0], y, pos[2]};
            blade_wall_clearance(ray, player, pivot, dest, view_yaw, view_pitch, contact ? normal : 0, root_framing);
        }
    }
    if (distance > 0.f || !(ray(hit, normal, eye[0], eye[1], eye[2], dest[0], dest[1], dest[2]) & 1u))
        for (unsigned i = 0; i < 3; ++i)
            eye[i] = dest[i];
}

// Knife shoulder framing. Positive pitch looks up.
static const float knife_min_pitch = -.69813170f, knife_max_pitch = .61086524f;

static float knife_pitch_limit(float pitch)
{
    return __builtin_fmaxf(knife_min_pitch, __builtin_fminf(knife_max_pitch, pitch));
}

static float knife_shoulder_pitch(float current, float delta, float elapsed)
{
    float bound = knife_pitch_limit(current);
    if (current == bound)
        return knife_pitch_limit(current + delta);
    float next = current + clamp_angle(bound - current, .065f * elapsed);
    if (delta * (bound - current) > 0.f) {
        next += delta;
        if ((next - bound) * (current - bound) <= 0.f)
            next = knife_pitch_limit(next);
    }
    return next;
}

static void capture_shoulder_frame(ShoulderFrame *frame, const uint8_t *player, const float *m)
{
    float torso[3];
    for (unsigned i = 0; i < 3; ++i) {
        torso[i] = ((const float *)(player + PLAYER_POS))[i] - m[i*4+3];
    }
    torso[1] += DRAW_FRAMING_HEIGHT;
    float depth = -(torso[0]*m[2] + torso[1]*m[6] + torso[2]*m[10]);
    frame->entry_x = .48f;
    frame->entry_y = .075f;
    if (depth > 1.f) {
        float x = -(torso[0]*m[0] + torso[1]*m[4] + torso[2]*m[8]) / depth;
        float y = -(torso[0]*m[1] + torso[1]*m[5] + torso[2]*m[9]) / depth;
        frame->entry_x = __builtin_fmaxf(0.f, __builtin_fminf(.54f, x));
        frame->entry_y = clamp_angle(y, .18f);
    }
    frame->time = 0.f;
}

static void shoulder_eye(uintptr_t main, float *eye, const uint8_t *p, float yaw, float pitch,
                         const ShoulderFrame *frame, float entry_distance)
{
    // Projection of Leon's upper torso in the settled level Red9 shot, in
    // camera coordinates divided by depth. Preserve this projection even as
    // the vertical view axis tilts. Reuse the collision-tested shoulder boom.
    float t = __builtin_fminf(1.f, frame->time / 7.f);
    t *= t * (3.f - 2.f*t);
    float left = frame->entry_x + t * (.48f - frame->entry_x);
    float down = frame->entry_y + t * (.075f - frame->entry_y);
    float sp = crm_sinf(pitch), cp = crm_cosf(pitch);
    float forward = cp + down * sp;
    float vertical = sp - down * cp;
    float horizontal = __builtin_sqrtf(forward * forward + left * left);
    // The knife has a different native zoom. Match the settled ordinary
    // pistol distance measured at the upper torso; collision still clips it.
    float distance = entry_distance > 0.f ? entry_distance + t * (1370.f - entry_distance) : 0.f;
    shoulder_eye_direction(main, eye, p, distance,
                           yaw + crm_atan2f(left, forward), crm_atan2f(vertical, horizontal), yaw, pitch, 0, 0.f, knife_draw.root_framing);
}

float crm_knife_stick_y(uintptr_t main);
float crm_aim_stick_axis(uintptr_t main, unsigned vertical);

static float knife_turn_step(float stick, float elapsed, float native_step)
{
    float commanded = -stick * .05f * elapsed;
    // The native transition can briefly turn the opposite way or jump
    // towards the body. Accept its rate only when it follows this stick.
    if (commanded * native_step > 0.f && __builtin_fabsf(native_step) < 2.f * __builtin_fabsf(commanded))
        return native_step;
    return commanded;
}

int crm_knife_draw_view(uintptr_t main, float *eye, float *target)
{
    const uint8_t *p = knife_draw.player;
    if (!p)
        return 0;
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    uint32_t gap = epoch - knife_draw.epoch;
    if (p != *(const uint8_t *const *)(main + PLAYER) || g != knife_draw.game ||
        !crm_knife_owner(main, p, g) || *(const uint32_t *)(g + ROOM) != knife_draw.room ||
        ((const Transition *)(main + TRANSITION))->generation != knife_draw.generation ||
        gap > 2 || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (*(const uint64_t *)(main + HELD) & 0x810u) != 0x800u ||
        *(const uint16_t *)(p + PLAYER_STATE) != KNIFE || p[0x116] > 2) {
        knife_draw.player = 0;
        return 0;
    }
    float dt = *(const float *)(g + 0xa4);
    if (!(dt > 0.f && dt <= 3.f)) {
        knife_draw.player = 0;
        return 0;
    }
    knife_draw.epoch = epoch;
    if (gap) {
        // Same mapped stick response and pitch rate as the knife release path.
        float delta = crm_knife_stick_y(main) * .02f * dt * gap;
        knife_draw.frame.time += dt * gap;
        float step = dt*gap/6.f;
        knife_draw.root_framing = p[0x116] < 2 ? __builtin_fminf(1.f,knife_draw.root_framing+step)
                                                : __builtin_fmaxf(0.f,knife_draw.root_framing-step);
        knife_draw.pitch = knife_shoulder_pitch(knife_draw.pitch, delta, dt * gap);
    }
    float yaw, pitch, length;
    if (!knife_angles(eye, target, 0.f, &yaw, &pitch, &length))
        return 0;
    const float *pos = (const float *)(p + PLAYER_POS);
    // Preserve the game's own horizontal stick speed and inversion. Its
    // draw/strike shoulder corrections must not turn a neutral camera.
    if (gap) {
        float native_step = knife_draw.sampled_yaw ? wrap_angle(yaw - knife_draw.native_yaw) : 0.f;
        knife_draw.held_yaw = wrap_angle(knife_draw.held_yaw +
            knife_turn_step(crm_aim_stick_axis(main, 0), dt*gap, native_step));
    }
    knife_draw.native_yaw = yaw;
    knife_draw.sampled_yaw = 1;
    shoulder_eye(main, eye, p, knife_draw.held_yaw, knife_draw.pitch,
                 &knife_draw.frame, knife_draw.entry_distance);
    float pivot[3] = {pos[0], pos[1]+DRAW_FRAMING_HEIGHT, pos[2]};
    blade_close_frame((cam_ray_fn)(main + CAMERA_RAY), p, pivot, eye, knife_draw.held_yaw, knife_draw.pitch, knife_draw.root_framing);
    set_view_ray(eye, target, knife_draw.held_yaw, knife_draw.pitch, length);
    knife_draw.rear_serial = *(const uint32_t *)(main + REAR_TURN + 0x8c);
    for (unsigned i = 0; i < 3; ++i)
        knife_draw.held_eye[i] = eye[i] - pos[i];
    knife_draw.held_owner = p;
    return 1;
}

// The native routine queues a turn towards the body when an aim ends.
// A separate request from the recenter button must keep its own target.
static int settle_release_yaw(uintptr_t main, const uint8_t *player, uint32_t room,
                              uint32_t generation, uint32_t serial, float yaw)
{
    uint32_t *lock = (uint32_t *)(main + ORBIT_LOCK);
    uint32_t expected = 0;
    if (!__atomic_compare_exchange_n(lock, &expected, 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
        return 0;
    uint8_t *turn = (uint8_t *)(main + REAR_TURN);
    int reason = 0;
    if (*(const uint32_t *)(turn + 0x8c) != serial &&
        *(const uint8_t *const *)(turn + 0x58) == player &&
        *(const uint32_t *)(turn + 0x60) == room &&
        *(const uint32_t *)(turn + 0x64) == generation) {
        reason = *(const uint32_t *)(turn + 0x68);
        if (reason == 2)
            *(float *)(turn + 0x6c) = yaw;
    }
    __atomic_store_n(lock, 0u, __ATOMIC_RELEASE);
    return reason;
}

// Move from the last shoulder eye straight to the free orbit. Native Chase
// briefly selects a level camera table while Leon puts the knife away.
// The free orbit is measured before the draw, including any wall clearance.
int crm_knife_sheath_view(uintptr_t main, float *eye, float *target)
{
    if (!knife_draw.held_owner && !knife_sheath.player)
        return 0;
    const uint8_t *p = *(const uint8_t *const *)(main + PLAYER);
    const uint8_t *g = *(const uint8_t *const *)(main + GAME);
    unsigned state = p ? *(const uint16_t *)(p + PLAYER_STATE) : 0;
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    uint32_t gen = ((const Transition *)(main + TRANSITION))->generation;
    unsigned held = *(const uint64_t *)(main + HELD) & 0x810u;
    // The engine can queue the next draw while the old sheath still owns
    // the view. Its actual draw initializer consumes this return ticket.
    int queued_draw = held == 0x800u && knife_sheath.player == p && !knife_draw.player;
    if ((held && !queued_draw) || !crm_knife_owner(main, p, g) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (state == KNIFE ? p[0x116] > 3 : (state & 0xfcffu) != 0)) {
        knife_sheath.player = 0;
        if (held != 0x800u)
            knife_draw.held_owner = 0;
        return 0;
    }
    uint32_t room = *(const uint32_t *)(g + ROOM);
    if (knife_draw.held_owner) {
        if (p == knife_draw.held_owner &&
            g == knife_draw.game && room == knife_draw.room && gen == knife_draw.generation &&
            epoch - knife_draw.epoch <= 2) {
            knife_sheath.player = p;
            knife_sheath.game = g;
            knife_sheath.room = room;
            knife_sheath.generation = gen;
            knife_sheath.epoch = epoch;
            knife_sheath.time = 0.f;
            knife_sheath.root_framing = knife_draw.root_framing;
            knife_sheath.sampled = knife_sheath.seeded = 0;
            knife_sheath.yaw = knife_draw.held_yaw;
            knife_sheath.pitch = knife_draw.pitch;
            knife_sheath.distance = knife_draw.free_distance;
            knife_sheath.yaw_offset = knife_draw.yaw_offset;
            knife_sheath.pitch_offset = knife_draw.pitch_offset;
            knife_sheath.obstruction = 0.f;
            for (unsigned i = 0; i < 3; ++i)
                knife_sheath.start[i] = knife_draw.held_eye[i];
        }
        knife_draw.held_owner = 0;
    }
    uint32_t gap = epoch - knife_sheath.epoch;
    float dt = *(const float *)(g + 0xa4);
    if (knife_sheath.player != p || knife_sheath.game != g || knife_sheath.room != room ||
        knife_sheath.generation != gen || gap > 2 || !(dt > 0.f && dt <= 3.f)) {
        knife_sheath.player = 0;
        return 0;
    }
    float yaw, pitch, length;
    if (!knife_angles(eye, target, 0.f, &yaw, &pitch, &length))
        return 0;
    knife_sheath.epoch = epoch;
    float elapsed = gap * dt;
    knife_sheath.time = __builtin_fminf(23.f, knife_sheath.time + elapsed);
    knife_sheath.root_framing = __builtin_fmaxf(0.f, knife_sheath.root_framing - elapsed/6.f);
    if (settle_release_yaw(main, p, room, gen, knife_draw.rear_serial, knife_sheath.yaw) == 1) {
        // The explicit recenter button gives Chase control immediately.
        knife_sheath.player = 0;
        return 0;
    }
    // Walking translates the camera with Leon. Only the stick axis the
    // player actually moved can rotate it during the handoff.
    float horizontal_input = crm_aim_stick_axis(main, 0);
    float vertical_input = crm_knife_stick_y(main);
    if (gap && horizontal_input != 0.f) {
        float native_step = knife_sheath.sampled && state != KNIFE ? wrap_angle(yaw - knife_sheath.native_yaw) : 0.f;
        knife_sheath.yaw = wrap_angle(knife_sheath.yaw + knife_turn_step(horizontal_input, elapsed, native_step));
    }
    if (gap && vertical_input != 0.f) {
        // Chase's free-look pitch is asin(-.85) .. asin(.30). Carry a
        // higher last aim until the player deliberately looks down.
        float lower = __builtin_fminf(-1.01599f, knife_sheath.pitch);
        float upper = __builtin_fmaxf(.304693f, knife_sheath.pitch);
        knife_sheath.pitch = __builtin_fmaxf(lower, __builtin_fminf(upper,
            knife_sheath.pitch + vertical_input * .02f * elapsed));
    }
    knife_sheath.native_yaw = yaw;
    knife_sheath.sampled = 1;
    if (!knife_sheath.seeded || state == KNIFE) {
        // Seed the return ticket on release, then the live orbit as soon as
        // Chase owns it. A stationary release needs the same handoff as a turn.
        uint32_t *lock = (uint32_t *)(main + ORBIT_LOCK);
        uint32_t expected = 0;
        if (__atomic_compare_exchange_n(lock, &expected, 1u, 1, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
            uint8_t *orbit = (uint8_t *)(main + ORBIT_PITCH);
            Transition *tr = (Transition *)(main + TRANSITION);
            if (tr->player == (uintptr_t)p && tr->generation == gen && tr->room == room) {
                tr->pitch = free_pitch_control(knife_sheath.pitch);
                tr->flags |= FREE_PITCH;
                if (*(const uint8_t **)(orbit+8) == p && *(uint32_t *)(orbit+4) == 1) {
                    *(float *)orbit = tr->pitch;
                    knife_sheath.seeded = state != KNIFE;
                }
            }
            __atomic_store_n(lock, 0u, __ATOMIC_RELEASE);
        }
    }
    // The ordinary holster crosses halfway back after about 12 game ticks.
    // Start and finish at rest, including if the knife was tapped briefly.
    float t = __builtin_fmaxf(0.f, (knife_sheath.time - 1.f) / 22.f);
    t = t*t*t * (10.f + t * (6.f*t - 15.f));
    const float *pos = (const float *)(p + PLAYER_POS);
    float next[3], hit[4], normal[4];
    if (t >= 1.f && state != KNIFE && (state & 0x300u) && left_active(main)) {
        // A first draw beside a wall can start with an already shortened
        // walking boom. Follow the free camera's clearance as Leon walks out.
        float x = eye[0]-pos[0], y = eye[1]-pos[1]-DRAW_FRAMING_HEIGHT, z = eye[2]-pos[2];
        float available = __builtin_sqrtf(x*x + y*y + z*z);
        if (available > knife_sheath.distance && available < 1.e4f)
            knife_sheath.distance += __builtin_fminf(available - knife_sheath.distance, 100.f * elapsed);
    }
    // One return from the last blade eye to walking distance. Never use a
    // second blend through the native sheath animation's temporary eye.
    float boom_yaw = knife_sheath.yaw - knife_sheath.yaw_offset;
    float boom_pitch = clamp_angle(knife_sheath.pitch - knife_sheath.pitch_offset, 1.5f);
    float horizontal = knife_sheath.distance * crm_cosf(boom_pitch);
    float end[3] = {-horizontal * crm_sinf(boom_yaw),
                    DRAW_FRAMING_HEIGHT - knife_sheath.distance * crm_sinf(boom_pitch),
                    -horizontal * crm_cosf(boom_yaw)};
    for (unsigned i = 0; i < 3; ++i) {
        float v = knife_sheath.start[i] + t * (end[i] - knife_sheath.start[i]);
        next[i] = pos[i] + v;
    }
    cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
    // Resolve the boom on the current sight line. Sweeping only from the
    // previous eye can strand it behind a corner while Leon keeps walking.
    float pivot[3] = {pos[0], pos[1] + DRAW_FRAMING_HEIGHT, pos[2]};
    float dx = next[0]-pivot[0], dy = next[1]-pivot[1], dz = next[2]-pivot[2];
    float radius = __builtin_sqrtf(dx*dx + dy*dy + dz*dz);
    if (radius > 1.f) {
        float blocked = 0.f;
        int contact = ray(hit, normal, pivot[0], pivot[1], pivot[2], next[0], next[1], next[2]) & 1u;
        if (contact) {
            float along = ((hit[0]-pivot[0])*dx + (hit[1]-pivot[1])*dy + (hit[2]-pivot[2])*dz) / radius;
            if (along >= 0.f && along <= radius)
                blocked = radius - __builtin_fmaxf(1.f, along - 45.f);
        }
        // Contract on contact, ease back out as the path clears.
        knife_sheath.obstruction = __builtin_fmaxf(blocked, knife_sheath.obstruction - 100.f * elapsed);
        float scale = __builtin_fmaxf(1.f, radius - knife_sheath.obstruction) / radius;
        next[0] = pivot[0] + dx*scale;
        next[1] = pivot[1] + dy*scale;
        next[2] = pivot[2] + dz*scale;
        if (knife_sheath.obstruction > 0.f)
            blade_wall_clearance(ray, p, pivot, next, knife_sheath.yaw, knife_sheath.pitch, contact ? normal : 0, knife_sheath.root_framing);
    }
    float native_gap2 = 0.f;
    blade_close_frame(ray, p, pivot, next, knife_sheath.yaw, knife_sheath.pitch, knife_sheath.root_framing);
    for (unsigned i = 0; i < 3; ++i) {
        float displacement = eye[i] - next[i];
        native_gap2 += displacement*displacement;
        eye[i] = next[i];
    }
    // Hand the native camera back only on a real camera input, when both
    // its position and ray already match the picture the player sees.
    if (state != KNIFE && t >= 1.f && (horizontal_input != 0.f || vertical_input != 0.f) &&
        __builtin_fabsf(wrap_angle(yaw - knife_sheath.yaw)) < .004f &&
        __builtin_fabsf(pitch - knife_sheath.pitch) < .004f &&
        native_gap2 < 100.f) {
        knife_sheath.player = 0;
    }
    set_view_ray(eye, target, knife_sheath.yaw, knife_sheath.pitch, length);
    return 1;
}

float crm_knife_body_seed(uintptr_t main, const uint8_t *player, float wanted)
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const uint8_t *returning = knife_sheath.player;
    knife_draw.player = 0;
    knife_draw.held_owner = 0;
    knife_sheath.player = 0;
    knife_body.player = 0;
    if (!crm_knife_owner(main, player, game) ||
        (*(const uint64_t *)(main + HELD) & 0x810u) != 0x800u)
        return wanted;
    const Transition *transition = (const Transition *)(main + TRANSITION);
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    uint32_t room = *(const uint32_t *)(game + ROOM);
    // At the start of the input poll the native Eye/Target are restored.
    // The preceding frame's rendered transform still contains the shown view.
    const float *matrix = (const float *)(game + 0xa8);
    float eye[3] = {matrix[3], matrix[7], matrix[11]};
    float horizontal = __builtin_sqrtf(matrix[2]*matrix[2] + matrix[10]*matrix[10]);
    float norm2 = horizontal*horizontal + matrix[6]*matrix[6];
    float body_yaw, body_pitch, length;
    if (horizontal > .01f && norm2 > .98f && norm2 < 1.02f &&
        knife_angles(eye, (const float *)(player + PLAYER_POS), DRAW_FRAMING_HEIGHT, &body_yaw, &body_pitch, &length)) {
        float yaw = crm_atan2f(-matrix[2], -matrix[10]);
        float pitch = crm_atan2f(-matrix[6], horizontal);
        knife_draw.player = player;
        knife_draw.game = game;
        knife_draw.room = room;
        knife_draw.generation = transition->generation;
        knife_draw.epoch = epoch;
        knife_draw.yaw_offset = wrap_angle(yaw - body_yaw);
        knife_draw.pitch_offset = pitch - body_pitch;
        knife_draw.entry_distance = length;
        knife_draw.free_distance = length;
        knife_draw.root_framing = 1.f;
        if (returning == player && knife_sheath.game == game && knife_sheath.room == room &&
            knife_sheath.generation == transition->generation && epoch - knife_sheath.epoch <= 2) {
            // A redraw starts at the current picture, but still ends at the
            // original walking distance after the next release.
            knife_draw.free_distance = knife_sheath.distance;
            knife_draw.root_framing = knife_sheath.root_framing;
            knife_draw.yaw_offset = knife_sheath.yaw_offset;
            knife_draw.pitch_offset = knife_sheath.pitch_offset;
        }
        capture_shoulder_frame(&knife_draw.frame, player, matrix);
        knife_draw.pitch = pitch;
        knife_draw.held_yaw = yaw;
        knife_draw.sampled_yaw = 0;
        wanted = yaw;
    }
    float actual = *(const float *)(player + PLAYER_YAW);
    if (!(__builtin_fabsf(actual) <= 3.142f && __builtin_fabsf(wanted) <= 3.142f))
        return wanted;
    // A moving draw already steers the body once per poll in prepare_stride.
    // Start that turn at the current heading, keeping the captured optical
    // direction for the shoulder and the original fallback for other draws.
    if (left_active(main))
        return knife_draw.player == player ? actual : wanted;
    knife_body.player = player;
    knife_body.game = game;
    knife_body.room = room;
    knife_body.generation = transition->generation;
    knife_body.epoch = epoch;
    knife_body.angle = actual;
    knife_body.destination = wanted;
    // The native draw can enter ready before a fixed-rate turn has covered
    // even half an about-face. Ease large turns through the draw itself.
    int pivot = *(const uint16_t *)(player + PLAYER_STATE) == 0x400 ||
                __builtin_fabsf(wrap_angle(wanted - actual)) >= .75f;
    knife_body.turn_ticks = pivot ? 0.f : -1.f;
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
    if (knife_body.player != player || knife_body.game != game || !crm_knife_owner(main, player, game) ||
        knife_body.room != *(const uint32_t *)(game + ROOM) ||
        knife_body.generation != transition->generation || epoch - knife_body.epoch > 2 ||
        (*(const uint64_t *)(main + HELD) & (0x800u | 0x10u)) != 0x800u ||
        *(const uint16_t *)(player + PLAYER_STATE) != KNIFE ||
        (player[0x116] != 0 && !(player[0x116] == 1 && player[0x117] == 4)) ||
        left_active(main)) {
        knife_body.player = 0;
        return;
    }
    if (epoch == knife_body.epoch)
        return;
    float *body = (float *)(player + PLAYER_YAW);
    float dt = *(const float *)(game + 0xa4);
    // The outgoing standing turn commits its last animation step after the
    // input poll that seeds the draw. Start from that actual heading.
    float tolerance = knife_body.turn_ticks == 0.f ? .08f : .012f;
    if (!(__builtin_fabsf(wrap_angle(*body - knife_body.angle)) < tolerance &&
          dt > 0.f && dt <= 3.f)) {
        knife_body.player = 0;
        return;
    }
    if (knife_body.turn_ticks >= 0.f) {
        if (knife_body.turn_ticks == 0.f)
            knife_body.turn_origin = *body;
        knife_body.turn_ticks += dt;
        float t = __builtin_fminf(1.f, knife_body.turn_ticks / 8.f);
        float span = wrap_angle(knife_body.destination - knife_body.turn_origin);
        knife_body.angle = *body = wrap_angle(knife_body.turn_origin + span*t*t*(3.f - 2.f*t));
        knife_body.epoch = epoch;
        if (t == 1.f)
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

float crm_knife_draw_basis_yaw(uintptr_t main, const uint8_t *p)
{
    if (knife_body.player != p || !p || *(const uint16_t *)(p + PLAYER_STATE) != KNIFE ||
        p[0x116] != 0 || (*(const uint64_t *)(main + HELD) & 0x810u) != 0x800u ||
        *(const uint32_t *)(main + INPUT_EPOCH) - knife_body.epoch > 2 ||
        *(const uint8_t *const *)(main + GAME) != knife_body.game ||
        ((const Transition *)(main + TRANSITION))->generation != knife_body.generation ||
        *(const uint32_t *)(knife_body.game + ROOM) != knife_body.room)
        return 0.f;
    // The body turns over several frames. Building the shoulder around each
    // intermediate heading swings the eye towards Leon's old facing, then
    // back. Let the boom use the destination without changing the animation.
    float body = *(const float *)(p + PLAYER_YAW);
    if (!(__builtin_fabsf(body) <= 3.142f))
        return 0.f;
    return wrap_angle(knife_body.destination - body);
}

// An ordinary native knife can own the shoulder at draw, ready and strike.
// A frame first seen in ready may lack a draw ticket after a load.
int crm_knife_aim_camera(uintptr_t main, const uint8_t *player)
{
    if (!player || *(const uint16_t *)(player + PLAYER_STATE) != KNIFE ||
        player[0x116] > 2 || *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        (*(const uint64_t *)(main + HELD) & (0x800u | 0x10u)) != 0x800u)
        return 0;
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (!crm_knife_owner(main, player, game))
        return 0;
    if (player[0x116] == 1 && player[0x117] <= 1)
        return 1;
    const uint8_t *(*identity)(void) = (const uint8_t *(*)(void))(main + 0x63a7f4);
    return identity() == player;
}

int crm_bow_aim_camera(uintptr_t main, const uint8_t *player)
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (!crm_bow_owner(main, game, player) || !camera_gameplay(player, game) ||
        *(const uint16_t *)(player + PLAYER_STATE) != 0x600 ||
        *(const uint8_t *)(main + CAMERA_MODE) != CHASE ||
        !(*(const uint64_t *)(main + HELD) & 0x10u))
        return 0;
    unsigned phase = player[0x116], substate = player[0x117];
    return (phase == 1 && substate <= 4) || (phase == 2 && substate <= 1);
}

/* The original Chase return restores the pitch it saved before the draw.
 * Keep that snapshot current while an ordinary gun owns the visible ray. */
static void save_gun_return_pitch(uintptr_t main, const uint8_t *player,
                                  uint32_t room, uint32_t generation, float pitch)
{
    uint32_t *lock = (uint32_t *)(main + ORBIT_LOCK);
    uint32_t expected = 0;
    if (!__atomic_compare_exchange_n(lock, &expected, 1u, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
        return;
    Transition *tr = (Transition *)(main + TRANSITION);
    if (tr->player == (uintptr_t)player && tr->room == room && tr->generation == generation &&
        tr->action == 2 && (tr->flags & (HAVE | AIM)) == (HAVE | AIM)) {
        tr->pitch = free_pitch_control(pitch);
        tr->flags |= FREE_PITCH;
    }
    __atomic_store_n(lock, 0u, __ATOMIC_RELEASE);
}

// Invert the settled shoulder projection around the player. This preserves
// both the optical hit and the actor's ordinary left/lower framing as the eye
// moves from free look to its shoulder. All inputs are before model animation.
static int gun_draw_focus(uintptr_t main, const uint8_t *p)
{
    const uint8_t *pose = (const uint8_t *)(main + 0xb2cd20);
    const uint8_t *state = *(const uint8_t *const *)(p + 0x938);
    if (!state || !*(const uintptr_t *)(pose + 8) || *(const uint8_t *const *)pose != p ||
        *(const uint8_t *const *)(pose + 8) != *(const uint8_t *const *)(state + 0x38) ||
        *(const uint32_t *)(pose + 0x10) != gun_entry.room ||
        *(const uint32_t *)(pose + 0x14) != gun_entry.generation ||
        *(const uint32_t *)(pose + 0x1c) != gun_entry.capture_epoch ||
        *(const uint32_t *)(pose + 0x18) < 1 || *(const uint32_t *)(pose + 0x18) > 3 ||
        *(const uint32_t *)(pose + 0x2c) - 1u > 2u)
        return -1;
    const float *hit = (const float *)(pose + 0x20), *root = (const float *)(pose + 0xa0);
    if (*(const uint32_t *)(pose + 0x2c) == 1 && *(const uintptr_t *)(main + 0x1265a28) == main + 0x31cc60) {
        gun_entry.wall_gun = *(const uint8_t *const *)(pose + 8);
        gun_entry.wall_slot = gun_entry.game[0x5034];
        gun_entry.wall_serial = gun_entry.capture_epoch;
        __builtin_memcpy(gun_entry.wall_point, hit, sizeof gun_entry.wall_point);
    }
    float *at = gun_entry.focus_from_root;
    for (unsigned i = 0; i < 3; ++i)
        at[i] = hit[i] - root[i];
    at[1] -= DRAW_FRAMING_HEIGHT;
    float x = at[0] - gun_entry.entry_offset[0], y = at[1] - gun_entry.entry_offset[1];
    float z = at[2] - gun_entry.entry_offset[2];
    float cap_yaw = crm_atan2f(x,z), cap_pitch = crm_atan2f(y,__builtin_sqrtf(x*x+z*z));
    // A clipped point behind the shoulder or off the pressed ray must never
    // pull the camera toward the player or an unrelated object.
    if (!(__builtin_fabsf(wrap_angle(cap_yaw-gun_entry.yaw)) < .015f &&
          __builtin_fabsf(cap_pitch-gun_entry.pitch) < .015f))
        return -1;
    float h2 = at[0]*at[0] + at[2]*at[2];
    float range2 = h2 + at[1]*at[1];
    int machine = *(const uintptr_t *)(main+0x1265a28) == main+0x3270f0;
    if (!machine && range2 >= (3.f*1370.f)*(3.f*1370.f))
        return 0;  // The usual shoulder and independent free-look ray already fit.
    float focus_weight = machine ? 1.f : 0.f;
    float left = .48f, up = .075f;
    if (range2 < (3.f*1370.f)*(3.f*1370.f)) {
        // A close tabletop exposes the lateral movement of the stock zoom:
        // rotating the view to compensate looks across the gun. Advance on
        // the pressed sightline while leaving the actor on the visible shoulder.
        float sy = crm_sinf(cap_yaw), cy = crm_cosf(cap_yaw);
        float side = -gun_entry.entry_offset[0]*cy + gun_entry.entry_offset[2]*sy;
        float flat = gun_entry.entry_offset[0]*sy + gun_entry.entry_offset[2]*cy;
        float lift = gun_entry.entry_offset[1]*crm_cosf(cap_pitch) - flat*crm_sinf(cap_pitch);
        float depth2 = 1370.f*1370.f - side*side - lift*lift;
        if (depth2 > 500.f*500.f) {
            float depth = __builtin_sqrtf(depth2);
            float near = __builtin_fminf(1.f, 3.f - __builtin_sqrtf(range2)/1370.f);
            if (!machine) {
                // Only narrow the pistol shoulder when the zoom can advance
                // along the old ray. A wall-shortened eye can already be in
                // front of the aim pose, with almost no lateral offset.
                float pressed_depth = -(flat*crm_cosf(cap_pitch) + gun_entry.entry_offset[1]*crm_sinf(cap_pitch));
                float travel = pressed_depth - depth;
                float zoom = __builtin_fmaxf(0.f, __builtin_fminf(1.f, travel / (left*depth)));
                // A long walking boom can still point straight through the torso.
                // Only advance on its ray when it already provides shoulder clearance.
                float clearance = __builtin_fmaxf(0.f, __builtin_fminf(1.f, side / (.20f*depth)));
                zoom *= clearance;
                focus_weight = near * (1.f - zoom);
                near *= zoom;
            }
            left += near * (__builtin_fmaxf(0.f, __builtin_fminf(.54f, side/depth)) - left);
            up += near * (clamp_angle(lift/depth, .18f) - up);
        }
    }
    // The lowering eye can be much nearer the actor than the original
    // walking eye. Deriving a fresh shoulder width from it on each press
    // walks the head across the screen even with a stationary aim mark.
    int repeat = gun_entry.resume_shoulder && !machine && *(const uint32_t *)(pose+0x2c) == 1;
    if (repeat) {
        left = gun_entry.held_left;
        up = gun_entry.held_up;
        focus_weight = 1.f;
    }
    float depth = 1370.f / __builtin_sqrtf(1.f + left*left + up*up);
    float side = depth * left, lift = depth * up;
    float along2 = h2 - side*side;
    // Points beside/inside the actor do not admit a good forward shoulder.
    if (!(along2 > 500.f*500.f && h2 + at[1]*at[1] < 51000.f*51000.f))
        return -1;
    float along = __builtin_sqrtf(along2);
    float yaw = wrap_angle(crm_atan2f(at[0],at[2]) + crm_atan2f(side,along));
    float pitch = crm_atan2f(at[1],along) - crm_atan2f(lift,__builtin_sqrtf(along2 + at[1]*at[1] - lift*lift));
    if (!(__builtin_fabsf(wrap_angle(yaw-gun_entry.yaw)) < .6f &&
          __builtin_fabsf(pitch-gun_entry.pitch) < .45f))
        return -1;
    gun_entry.shoulder_left = left;
    gun_entry.shoulder_lift = up;
    // A full forward pistol zoom retains the pressed heading. With less
    // travel, use the collision-resolved eye to keep the same point in sight.
    if (focus_weight <= 0.f)
        return 0;
    gun_entry.focus_weight = focus_weight;
    gun_entry.focus_gun = *(const uint8_t *const *)(pose + 8);
    gun_entry.focus_yaw = machine || repeat ? yaw : gun_entry.yaw;
    gun_entry.focus_pitch = machine || repeat ? pitch : gun_entry.pitch;
    return 1;
}

// Interpolate a single boom in character-relative space. Reading the current
// animated camera distance during the lift lets the native zoom and the
// shoulder transition each move the same picture in a different direction.
static void gun_raise_eye(uintptr_t main, float *eye, const uint8_t *p, float yaw, float pitch, float elapsed)
{
    float sy = crm_sinf(yaw), cy = crm_cosf(yaw), sp = crm_sinf(pitch), cp = crm_cosf(pitch);
    // Shoulder ratios measured from the settled pistol framing.
    const float left = gun_entry.shoulder_left, down = gun_entry.shoulder_lift;
    const float depth = 1370.f / __builtin_sqrtf(1.f + left*left + down*down);
    float forward = cp + down*sp, vertical = sp - down*cp;
    float end[3] = {-depth*(sy*forward + cy*left), -depth*vertical, -depth*(cy*forward - sy*left)};
    float t = gun_entry.time / 10.f;
    t = t*t*(3.f - 2.f*t);
    float boom[3];
    for (unsigned i = 0; i < 3; ++i)
        boom[i] = gun_entry.entry_offset[i] + t*(end[i] - gun_entry.entry_offset[i]);
    float flat = __builtin_sqrtf(boom[0]*boom[0] + boom[2]*boom[2]);
    float len = __builtin_sqrtf(flat*flat + boom[1]*boom[1]);
    if (len > 1.f && len < 10000.f) {
        shoulder_eye_direction(main, eye, p, len, crm_atan2f(-boom[0], -boom[2]),
                               crm_atan2f(-boom[1], flat), yaw, pitch, &gun_entry.obstruction, elapsed, 1.f);
    }
}

void crm_gun_entry_seed(uint8_t *player, const uint8_t *game, float *snapshot, uintptr_t main)
{
    gun_entry.player = 0;
    gun_entry.resume_wall = 0;
    gun_entry.adjusted_grip = gun_entry.resume_grip = 0;
    crm_handgun_draw.player = 0;
    crm_arm_hit_sight(main, 0, 0, 0);
    if (!camera_gameplay(player, game) || *(const uint8_t *)(main + CAMERA_MODE) != CHASE)
        return;
    int saved = same_draw(main, player, game, 4);
    const float *m = saved ? draw_view.matrix : (const float *)(game + 0xa8);
    float h2 = m[2]*m[2] + m[10]*m[10], n2 = h2 + m[6]*m[6];
    if (!(h2 > .0001f && n2 > .98f && n2 < 1.02f))
        return;
    for (unsigned i = 0; i < 3; ++i)
        if (!(__builtin_fabsf(m[i*4+3]) < 1.e7f))
            return;
    const float *pos = (const float *)(player + PLAYER_POS);
    // A shove can move the player after the last published camera and before
    // the draw consumes it. Carry the collision-resolved eye relative to the
    // same player, only in the immediate transition out of their reaction.
    int from_hit = saved && damage_view.active && damage_view.p == player && damage_view.g == game &&
                   damage_view.room == draw_view.room && damage_view.generation == draw_view.generation &&
                   damage_view.campaign == crm_campaign(game) && !damage_view.field_action &&
                   *(const uint32_t *)(main+INPUT_EPOCH)-damage_view.epoch <= 2 &&
                   ordinary_gun_controller(main,game);
    for (unsigned i=0; from_hit && i<3; ++i)
        from_hit = __builtin_fabsf(pos[i]-damage_view.last_pos[i]) < 850.f;
    if (from_hit)
        crm_arm_hit_sight(main, player, game, draw_view.gun);
    for (unsigned i = 0; i < 3; ++i) {
        snapshot[i] = from_hit ? pos[i]+damage_view.shown_offset[i] : m[i*4+3];
        gun_entry.entry_offset[i] = snapshot[i] - pos[i];
    }
    gun_entry.entry_offset[1] -= DRAW_FRAMING_HEIGHT;
    gun_entry.time = 0.f;
    gun_entry.obstruction = 0.f;
    gun_entry.game = game;
    gun_entry.room = *(const uint32_t *)(game + ROOM);
    gun_entry.generation = ((const Transition *)(main + TRANSITION))->generation;
    gun_entry.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    gun_entry.yaw = crm_atan2f(-m[2], -m[10]);
    gun_entry.pitch = crm_atan2f(-m[6], __builtin_sqrtf(h2));
    // The native draw just seeded body yaw from a cached Chase vector.
    // Use the picture the player actually saw, including on a rapid redraw.
    *(float *)(player + PLAYER_YAW) = gun_entry.yaw;
    set_view_ray(snapshot, snapshot + 3, gun_entry.yaw, gun_entry.pitch, 4096.f);
    gun_entry.boom_yaw = gun_entry.boom_pitch = 0.f;
    gun_entry.resume_wall = !from_hit && gun_entry.wall_serial && gun_entry.wall_serial == gun_entry.capture_epoch;
    int previous_grip = gun_entry.grip_serial && gun_entry.grip_serial == gun_entry.capture_epoch;
    gun_entry.grip_serial = 0;
    gun_entry.wall_serial = 0;
    gun_entry.capture_epoch = gun_entry.epoch;
    gun_entry.shoulder_left = .48f;
    gun_entry.shoulder_lift = .075f;
    uintptr_t handler = *(const uintptr_t *)(main+0x1265a28) - main;
    gun_entry.focus = (handler == 0x31cc60 ||
                       (handler == 0x3270f0 && (game[0x5034] == 11 || game[0x5034] == 12))) ? -1 : 0;
    gun_entry.sampled = 0;
    gun_entry.player = player;
    gun_entry.resume_grip = previous_grip && saved && !from_hit && !draw_view.kick &&
                            gun_entry.grip_gun == draw_view.gun && gun_entry.grip_slot == game[0x5034] &&
                            neutral_gun_redraw(main, player, game);
    gun_entry.resume_shoulder = saved && gun_entry.settled_shoulder &&
                                crm_handgun_redraw_wall(main, player, game, draw_view.gun);
    gun_entry.settled_shoulder = 0;
}

void crm_gyro_view_step(const uint8_t *owner, float *yaw, float *pitch);

// The capture runs before the native gun pose replaces its previous target.
// Only a live, unsteered return from the same shoulder can reuse that target.
static int neutral_gun_redraw(uintptr_t main, const uint8_t *player, const uint8_t *game)
{
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    int neutral = player && game && gun_entry.player == player && gun_entry.game == game &&
           gun_entry.capture_epoch == epoch && gun_return.player == player && gun_return.game == game &&
           gun_return.from_entry && !gun_return.manual && gun_return.state == 0x600 &&
           gun_return.campaign == crm_campaign(game) && gun_return.room == gun_entry.room &&
           gun_return.generation == gun_entry.generation && epoch - gun_return.epoch <= 2 &&
           epoch - gun_return.aim_epoch <= 48 && !(*(const uint16_t *)(player + PLAYER_STATE) & 0xfcffu) &&
           crm_aim_stick_axis(main, 0) == 0.f && crm_knife_stick_y(main) == 0.f;
    if (!neutral)
        return 0;
    float turn = 0.f, lift = 0.f;
    crm_gyro_view_step(player, &turn, &lift);
    return turn == 0.f && lift == 0.f;
}

const float *crm_handgun_redraw_wall(uintptr_t main, const uint8_t *player, const uint8_t *game, const uint8_t *gun)
{
    return gun_entry.resume_wall && gun && gun_entry.wall_gun == gun && game &&
           gun_entry.wall_slot == game[0x5034] && neutral_gun_redraw(main, player, game) ? gun_entry.wall_point : 0;
}

// Keep the previous grip's lateral distance from the player's centreline.
// The target is the newly queried world contact. Solving the body heading
// here leaves the pressed optical ray, both hands and the muzzle cast intact.
void crm_draw_grip_contact(uintptr_t main, unsigned slot, unsigned kind, float hit_x, float hit_z)
{
    const uint8_t *game = *(const uint8_t *const *)(main+GAME);
    uint8_t *p = *(uint8_t *const *)(main+PLAYER);
    if (!p || !game || p != gun_entry.player || game != gun_entry.game ||
        gun_entry.capture_epoch != *(const uint32_t *)(main+INPUT_EPOCH) ||
        slot != game[0x5034] || !ordinary_gun_controller(main, game))
        return;
    const uint8_t *weapon = *(const uint8_t *const *)(p+0x938);
    const uint8_t *gun = weapon ? *(const uint8_t *const *)(weapon+0x38) : 0;
    if (!gun || *(const uint8_t *const *)(gun+0x3f8) != p)
        return;
    const float *root = (const float *)(p+PLAYER_POS);
    float x = hit_x-root[0], z = hit_z-root[2], flat2 = x*x + z*z;
    float view = gun_entry.yaw, sy = crm_sinf(view), cy = crm_cosf(view);
    if (!(flat2 > 16.f*16.f && flat2 < 55000.f*55000.f && x*sy + z*cy > 16.f))
        return;
    float side = x*cy - z*sy;
    if (!kind && gun_entry.resume_grip) {
        // No finite target needs convergence, even when a gap in a fence
        // briefly exposes open space between two close contacts.
        side = gun_entry.grip_side;
    } else if (kind && gun_entry.resume_grip && gun_entry.grip_gun == gun) {
        float old_side = gun_entry.grip_side;
        float forward2 = flat2 - old_side*old_side;
        if (forward2 > 16.f*16.f) {
            float heading = wrap_angle(crm_atan2f(x,z) - crm_atan2f(old_side,__builtin_sqrtf(forward2)));
            if (__builtin_fabsf(wrap_angle(heading-view)) < .8f) {
                *(float *)(p+PLAYER_YAW) = gun_entry.grip_heading = heading;
                gun_entry.adjusted_grip = 1;
                side = old_side;
            }
        }
    }
    gun_entry.grip_side = side;
    gun_entry.grip_gun = gun;
    gun_entry.grip_slot = slot;
    gun_entry.grip_serial = gun_entry.capture_epoch;
}

static int scope_return_view(uintptr_t main, const uint8_t *p, const uint8_t *g,
                             float *eye, float *target, int (*manual)(void))
{
    if ((rifle_reload.kind != RIFLE_VIEW_SCOPED && rifle_reload.kind != RIFLE_VIEW_LOWER) ||
        !rifle_reload.shown || (*(const uint64_t *)(main+HELD) & 0x810u) ||
        !same_reload_view(main, p, g, *(const uintptr_t *)(main+0x1265a28)))
        return 0;
    unsigned state = *(const uint32_t *)(p+PLAYER_STATE) & 0xffffffu;
    int free = (state & 0xfcffu) == 0;
    if (state != 0x30600 && !free)
        return 0;
    uint32_t epoch = *(const uint32_t *)(main+INPUT_EPOCH);
    float dt = *(const float *)(g+0xa4);
    uint32_t gap = epoch - rifle_reload.shown_epoch;
    float yaw, pitch, length;
    if (gap > 3 || !(dt > 0.f && dt <= 3.f) || !knife_angles(eye, target, 0.f, &yaw, &pitch, &length))
        return 0;
    rifle_reload.shown_epoch = epoch;
    if (settle_release_yaw(main, p, rifle_reload.room, rifle_reload.generation,
                           rifle_reload.rear_serial, rifle_reload.shown_yaw) == 1) {
        rifle_reload.kind = RIFLE_VIEW_NONE;
        return 0;
    }
    if (gap && manual && manual()) {
        rifle_reload.shown_yaw = wrap_angle(rifle_reload.shown_yaw
                                             + knife_turn_step(crm_aim_stick_axis(main,0), gap*dt, 0.f));
        rifle_reload.shown_pitch = clamp_angle(rifle_reload.shown_pitch + .02f*gap*dt*crm_knife_stick_y(main), 1.56f);
    }
    if (free) {
        uint32_t *lock = (uint32_t *)(main+ORBIT_LOCK), unlocked = 0;
        if (__atomic_compare_exchange_n(lock,&unlocked,1u,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) {
            uint8_t *pin = (uint8_t *)lock, *vertical = (uint8_t *)(main+ORBIT_PITCH);
            Transition *tr = (Transition *)(main+TRANSITION);
            if (tr->player == (uintptr_t)p && tr->room == rifle_reload.room && !tr->action &&
                *(const uint8_t **)(pin+8) == p && *(uint32_t *)(pin+4) &&
                *(const uint8_t **)(vertical+8) == p && *(uint32_t *)(vertical+4)) {
                float correction = wrap_angle(rifle_reload.shown_yaw - *(float *)(pin+0x10));
                *(float *)(pin+0x14) = wrap_angle(*(float *)(pin+0x14) + correction);
                *(float *)(pin+0x10) = rifle_reload.shown_yaw;
                *(float *)vertical = tr->pitch = free_pitch_control(rifle_reload.shown_pitch);
                tr->flags |= FREE_PITCH;
                if (__builtin_fabsf(wrap_angle(yaw-rifle_reload.shown_yaw)) < .012f &&
                    __builtin_fabsf(pitch-rifle_reload.shown_pitch) < .012f)
                    rifle_reload.kind = RIFLE_VIEW_NONE;
            }
            __atomic_store_n(lock,0u,__ATOMIC_RELEASE);
        }
    }
    set_view_ray(eye, target, rifle_reload.shown_yaw, rifle_reload.shown_pitch, length);
    return 1;
}

// Place the walking orbit on the ray actually seen as the eye moves away
// from a finite hit. Carrying only the shoulder angles would select a new
// object on every neutral lower/redraw.
static void walk_focus_orbit(uintptr_t main, const uint8_t *p, uint32_t room, uint32_t generation,
                             float yaw, float pitch)
{
    uint32_t *lock = (uint32_t *)(main + ORBIT_LOCK), unlocked = 0;
    if (!__atomic_compare_exchange_n(lock,&unlocked,1u,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED))
        return;
    Transition *tr = (Transition *)(main + TRANSITION);
    uint8_t *pin = (uint8_t *)lock, *vertical = (uint8_t *)(main + ORBIT_PITCH);
    if (tr->player == (uintptr_t)p && tr->room == room && tr->generation == generation && !tr->action &&
        *(const uint8_t **)(pin+8) == p && *(uint32_t *)(pin+4) &&
        *(const uint8_t **)(vertical+8) == p && *(uint32_t *)(vertical+4)) {
        float correction = wrap_angle(yaw - *(float *)(pin+0x10));
        *(float *)(pin+0x14) = wrap_angle(*(float *)(pin+0x14) + correction);
        *(float *)(pin+0x10) = yaw;
        *(float *)vertical = tr->pitch = free_pitch_control(pitch);
        tr->flags |= FREE_PITCH;
    }
    __atomic_store_n(lock,0u,__ATOMIC_RELEASE);
}

// Fade the parallax correction at the boundary of a close, compressed pistol
// draw. Use the same optical direction on the way back to the walking orbit.
static void gun_focus_view(float *yaw, float *pitch)
{
    float weight = gun_entry.focus_weight;
    if (weight < 1.f) {
        *yaw = wrap_angle(gun_entry.yaw + weight * wrap_angle(*yaw - gun_entry.yaw));
        *pitch = gun_entry.pitch + weight * (*pitch - gun_entry.pitch);
    }
}

static int lower_gun_focus(uintptr_t main, const uint8_t *p, float *eye, float *yaw, float *pitch,
                           int walking, float elapsed)
{
    const float *root = (const float *)(p + PLAYER_POS);
    float point[3], next[3], gap2 = 0.f;
    float weight = elapsed / (2.f + elapsed);
    for (unsigned i = 0; i < 3; ++i) {
        point[i] = root[i] + gun_entry.focus_from_root[i];
        float gap = eye[i] - root[i] - gun_return.focus_eye[i];
        next[i] = root[i] + gun_return.focus_eye[i] + weight*gap;
        gap2 += gap*gap;
    }
    if (elapsed > 0.f && gap2 < 1.f)
        __builtin_memcpy(next,eye,sizeof next);
    point[1] += DRAW_FRAMING_HEIGHT;
    float range, goal_yaw, goal_pitch;
    if (!knife_angles(next,point,0.f,&goal_yaw,&goal_pitch,&range) || range <= 600.f ||
        __builtin_fabsf(wrap_angle(goal_yaw-*yaw)) > .6f || __builtin_fabsf(goal_pitch-*pitch) > .5f)
        return 0;
    // Test the interpolated eye too: endpoints on opposite sides of a corner
    // can both be valid individually. Native eye already cleared the room.
    float hit[4], normal[4];
    const cam_ray_fn ray = (cam_ray_fn)(main + CAMERA_RAY);
    if (elapsed > 0.f && gap2 >= 1.f && (ray(hit,normal,root[0],root[1]+DRAW_FRAMING_HEIGHT,root[2],next[0],next[1],next[2]) & 1u)) {
        if (!knife_angles(eye,point,0.f,&goal_yaw,&goal_pitch,&range) || range <= 600.f)
            return 0;
        for (unsigned i = 0; i < 3; ++i)
            next[i] = eye[i];
    }
    for (unsigned i = 0; i < 3; ++i) {
        eye[i] = next[i];
        gun_return.focus_eye[i] = next[i]-root[i];
    }
    *yaw = goal_yaw;
    *pitch = goal_pitch;
    gun_focus_view(yaw, pitch);
    if (walking)
        walk_focus_orbit(main,p,gun_return.room,gun_return.generation,*yaw,*pitch);
    return 1;
}

int crm_gun_return_view(uintptr_t main, float *eye, float *target,
                        const float *native_eye, const float *native_target, int (*manual)(void))
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const uint8_t *player = *(const uint8_t *const *)(main + PLAYER);
    unsigned mode = *(const uint8_t *)(main + CAMERA_MODE);
    resume_queued_draw(main, player, game);
    if ((mode != CHASE && mode != ACTION_VIEW) || !camera_gameplay(player, game)) {
        gun_return.player = 0;
        return 0;
    }
    if (mode == CHASE && scope_return_view(main, player, game, eye, target, manual)) {
        gun_return.player = 0;
        return 1;
    }

    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    uint32_t room = *(const uint32_t *)(game + ROOM);
    const Transition *transition = (const Transition *)(main + TRANSITION);
    unsigned state = *(const uint16_t *)(player + PLAYER_STATE);
    uint64_t buttons = *(const uint64_t *)(main + HELD);
    // Mode 17 can be an ordinary gun's outgoing camera, or an active scope.
    // Both held stances use this handoff when they return to Chase.
    int aiming = ((buttons & 0x10u) && state == 0x600 && mode == CHASE) ||
                 crm_knife_aim_camera(main, player);
    enum CrmCampaign campaign = crm_campaign(game);
    int same = gun_return.player == player && gun_return.game == game && gun_return.campaign == campaign &&
               gun_return.room == room && gun_return.generation == transition->generation &&
               epoch - gun_return.epoch <= 2;
    int returning = same && !(buttons & (0x10u | 0x800u)) &&
                    (state == gun_return.state || (state & 0xfcffu) == 0) &&
                    (epoch - gun_return.aim_epoch <= 48 || gun_return.manual || gun_return.excess_pitch != 0.f ||
                     (gun_return.release_focus && mode == CHASE));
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
    int anchored = aiming && state == 0x600 && mode == CHASE && player == gun_entry.player &&
                   game == gun_entry.game && room == gun_entry.room &&
                   transition->generation == gun_entry.generation && epoch - gun_entry.epoch <= 2;
    if (anchored) {
        // Wall clearance and the sight ray intersecting a close surface can
        // rotate the displayed vector even while the gun points straight ahead.
        // The ordinary gun controllers save their desired upper-body angles
        // before applying breathing. Measure stick travel in those angles.
        float input_yaw = yaw, input_pitch = pitch;
        int ordinary = crm_ordinary_gun_aim(main, player, game) || special_shoulder(main, player, game);
        const uint8_t *weapon = *(const uint8_t *const *)(player + 0x938);
        int weapon_sample = ordinary && weapon && player[0x116] != 0;
        if (weapon_sample) {
            float body = *(const float *)(player + PLAYER_YAW);
            float relative = *(const float *)(weapon + 0x2c);
            float elevation = *(const float *)(weapon + 0x28);
            weapon_sample = __builtin_fabsf(body) <= 6.283186f &&
                __builtin_fabsf(relative) <= .8f && __builtin_fabsf(elevation) <= 1.570797f;
            if (weapon_sample) {
                input_yaw = wrap_angle(body + relative);
                input_pitch = elevation / CRM_AIM_CONTROL_GAIN;
            }
        }
        float elapsed = gun_entry.sampled ? dt * (epoch - gun_entry.epoch) : 0.f;
        if (elapsed > 0.f) {
            gun_entry.time = __builtin_fminf(10.f, gun_entry.time + elapsed);
            float turn = 0.f, lift = 0.f;
            crm_gyro_view_step(player, &turn, &lift);
            // The analog solver already incorporates both devices on a moving
            // stick axis. A neutral axis consumes the measured angle directly.
            int steering = 0;
            if ((!ordinary || weapon_sample) && weapon_sample == gun_entry.weapon_sample) {
                float horizontal = crm_aim_stick_axis(main, 0), vertical = crm_knife_stick_y(main);
                if (horizontal != 0.f)
                    turn = wrap_angle(input_yaw - gun_entry.previous_yaw);
                if (vertical != 0.f)
                    lift = input_pitch - gun_entry.previous_pitch;
                steering = horizontal != 0.f || vertical != 0.f;
            }
            if (steering || turn != 0.f || lift != 0.f ||
                (gun_entry.focus == 1 && (!weapon || *(const uint8_t *const *)(weapon + 0x38) != gun_entry.focus_gun))) {
                // Release the recorded point immediately on deliberate input.
                // Continue from the image just shown, including a wall clip.
                if (gun_entry.focus == 1 && same) {
                    // Keep the shoulder's offset from the optical ray for this
                    // draw. Returning to the same heading then also returns
                    // the eye to the same place, including after a stick tap.
                    gun_entry.boom_yaw = wrap_angle(gun_entry.focus_yaw - gun_return.shown_yaw);
                    gun_entry.boom_pitch = gun_entry.focus_pitch - gun_return.shown_pitch;
                    gun_entry.yaw = gun_return.shown_yaw;
                    gun_entry.pitch = gun_return.shown_pitch;
                }
                gun_entry.focus = 0;
            }
            gun_entry.yaw = wrap_angle(gun_entry.yaw + turn);
            gun_entry.pitch = clamp_angle(gun_entry.pitch + lift, 1.57079633f);
        }
        gun_entry.previous_yaw = input_yaw;
        gun_entry.previous_pitch = input_pitch;
        gun_entry.weapon_sample = weapon_sample;
        gun_entry.epoch = epoch;
        gun_entry.sampled = 1;
        yaw = gun_entry.yaw;
        pitch = gun_entry.pitch;
        if (gun_entry.focus < 0) {
            gun_entry.focus = gun_draw_focus(main, player);
            if (gun_entry.focus < 0 && epoch - gun_entry.capture_epoch > 2)
                gun_entry.focus = 0;
        }
        if (gun_entry.focus == 1) {
            gun_raise_eye(main, eye, player, gun_entry.focus_yaw, gun_entry.focus_pitch, elapsed);
            const float *pos = (const float *)(player + PLAYER_POS);
            float point[3];
            for (unsigned i = 0; i < 3; ++i)
                point[i] = pos[i] + gun_entry.focus_from_root[i];
            point[1] += DRAW_FRAMING_HEIGHT;
            float fyaw, fpitch, range;
            if (knife_angles(eye, point, 0.f, &fyaw, &fpitch, &range) && range > 600.f &&
                __builtin_fabsf(wrap_angle(fyaw-yaw)) < .65f && __builtin_fabsf(fpitch-pitch) < .55f) {
                yaw = fyaw;
                pitch = fpitch;
                gun_focus_view(&yaw, &pitch);
            } else {
                gun_entry.focus = 0;
                if (same) {
                    yaw = gun_entry.yaw = gun_return.shown_yaw;
                    pitch = gun_entry.pitch = gun_return.shown_pitch;
                }
                gun_raise_eye(main, eye, player, yaw, pitch, 0.f);
            }
        } else
            gun_raise_eye(main, eye, player, yaw + gun_entry.boom_yaw, pitch + gun_entry.boom_pitch, elapsed);
        if (gun_entry.wall_serial == gun_entry.capture_epoch && gun_entry.time >= 10.f) {
            const float *root = (const float *)(player + PLAYER_POS);
            float x = eye[0]-root[0], z = eye[2]-root[2], y = eye[1]-root[1]-DRAW_FRAMING_HEIGHT;
            float sy = crm_sinf(yaw), cy = crm_cosf(yaw), sp = crm_sinf(pitch), cp = crm_cosf(pitch);
            float flat = x*sy + z*cy, depth = -(flat*cp + y*sp);
            if (depth > 1.f) {
                gun_entry.held_left = __builtin_fminf(.54f, __builtin_fmaxf(.22f, (z*sy-x*cy)/depth));
                gun_entry.held_up = clamp_angle((y*cp-flat*sp)/depth, .18f);
                gun_entry.settled_shoulder = 1;
            }
        }
        set_view_ray(eye, target, yaw, pitch, length);
    } else {
        gun_entry.player = 0;
    }
    if (aiming) {
        gun_return.from_entry = anchored;
        gun_return.release_focus = anchored && gun_entry.focus == 1;
        if (gun_return.release_focus) {
            const float *root = (const float *)(player + PLAYER_POS);
            for (unsigned i = 0; i < 3; ++i)
                gun_return.focus_eye[i] = eye[i]-root[i];
        }
        // Chase's vertical input maps to asin(-.85) .. asin(.30). An
        // anchored shoulder can look farther than either end of that orbit.
        float walk_pitch = __builtin_fmaxf(-1.0159853f, __builtin_fminf(.30469265f, pitch));
        gun_return.excess_pitch = anchored ? pitch - walk_pitch : 0.f;
        gun_return.blend_time = 0.f;
        gun_return.have_gun_yaw = campaign != CRM_CAMPAIGN_OTHER && state == 0x600 &&
            ((player[0x116] == 1 && (player[0x117] == 1 || crm_bow_owner(main, game, player))) ||
             player[0x116] == 2);
        if (gun_return.have_gun_yaw) {
            save_gun_return_pitch(main, player, room, transition->generation, pitch);
            gun_return.last_gun_yaw = yaw;
            gun_return.rear_serial = *(const uint32_t *)(main + REAR_TURN + 0x8c);
        }
        gun_return.state = state;
        gun_return.aim_epoch = epoch;
        gun_return.manual = 0;
    } else if (!gun_return.manual && ((manual && manual()) ||
               (gun_return.release_focus && (crm_aim_stick_axis(main,0) != 0.f || crm_knife_stick_y(main) != 0.f)))) {
        // Take the native stick's current delta from the last visible view.
        // Fade only the existing offset, leaving the stick response intact.
        gun_return.correction_yaw = wrap_angle(gun_return.shown_yaw - gun_return.native_yaw);
        gun_return.correction_pitch = gun_return.shown_pitch - gun_return.native_pitch;
        gun_return.blend_time = 0.f;
        gun_return.manual = 1;
    } else if (gun_return.manual && epoch != gun_return.epoch) {
        gun_return.blend_time += dt;
    }
    if (!aiming && gun_return.have_gun_yaw && !gun_return.manual && mode == CHASE) {
        int reason = settle_release_yaw(main, player, room, gun_return.generation, gun_return.rear_serial,
                                        gun_return.last_gun_yaw);
        if (reason) {
            gun_return.have_gun_yaw = 0;
            if (reason == 1)
                gun_return.release_focus = 0;
        }
    }
    int neutral_release = returning && gun_return.from_entry && !gun_return.manual;
    if (neutral_release) {
        float ordinary_yaw = yaw, ordinary_pitch = pitch;
        yaw = gun_return.shown_yaw;
        pitch = gun_return.shown_pitch;
        int walking = (state & 0xfcffu) == 0 && mode == CHASE;
        if (mode != CHASE || (walking && left_active(main)))
            gun_return.release_focus = 0;
        if (gun_return.release_focus) {
            gun_return.release_focus = lower_gun_focus(main,player,eye,&yaw,&pitch,walking,
                                                      dt*(epoch-gun_return.epoch));
            if (gun_return.release_focus) {
                gun_return.last_gun_yaw = yaw;
                gun_return.excess_pitch = 0.f;
                if (walking && epoch - gun_return.aim_epoch >= 36) {
                    float limit = __builtin_fmaxf(-1.0159853f,__builtin_fminf(.30469265f,pitch));
                    if (pitch != limit) {
                        gun_return.release_focus = 0;
                        gun_return.excess_pitch = pitch-limit;
                        gun_return.blend_time = 0.f;
                    } else if (player[0x116] == 1 &&
                               __builtin_fabsf(wrap_angle(ordinary_yaw-yaw)) < .0003f &&
                               __builtin_fabsf(ordinary_pitch-pitch) < .0003f) {
                        // A steep walking orbit can take well over 48 input
                        // ticks to settle. A fixed timeout loses the point.
                        gun_return.release_focus = gun_return.from_entry = 0;
                    }
                }
            }
        }
        if (!gun_return.release_focus && gun_return.excess_pitch != 0.f && walking) {
            // The lowering animation may itself last longer than the normal
            // handoff. Start when walking actually takes control and advance
            // once per input tick, including when rendering twice in a tick.
            float excess = gun_return.excess_pitch;
            gun_return.blend_time += dt * (epoch - gun_return.epoch);
            float t = __builtin_fminf(1.f, gun_return.blend_time / (8.f + 48.f*__builtin_fabsf(excess)));
            float end = excess > 0.f ? .30469265f : -1.0159853f;
            pitch = end + excess * (1.f - t*t*(3.f - 2.f*t));
            if (t == 1.f)
                gun_return.excess_pitch = 0.f;
        }
        set_view_ray(eye, target, yaw, pitch, length);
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
    gun_return.campaign = campaign;
    gun_return.room = room;
    gun_return.generation = transition->generation;
    gun_return.epoch = epoch;
    gun_return.native_yaw = native_yaw;
    gun_return.native_pitch = native_pitch;
    gun_return.shown_yaw = yaw;
    gun_return.shown_pitch = pitch;
    return anchored || neutral_release || gun_return.manual;
}
