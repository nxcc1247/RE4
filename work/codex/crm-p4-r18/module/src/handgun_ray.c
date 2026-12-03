#include <stdint.h>
#include "campaign.h"
#include "camera.h"

extern uint32_t crm_settings_word;

typedef struct {
    float x, y, z;
} Point;

static struct {
    uintptr_t player, gun, game, handler;
    uint32_t epoch, room;
    enum CrmCampaign campaign;
    Point muzzle, endpoint;
    unsigned slot;
    Point view_endpoint;
    unsigned firing_beam;
} laser;

enum {
    GAME = 0xb1ae08,
    PLAYER = 0x113b398,
    INPUT_EPOCH = 0xb2c7e0,
    HELD_INPUT = 0x124ec50,
    CAMERA_MODE = 0x113176c,
    VIEW_MATRIX = 0xa8,
    WEAPON_SLOT = 0x5034,
    ROOM = 0x5020,
    HANDLER = 0x1265a28,
    HANDGUN_MOVE = 0x31cc60,
    MACHINE_MOVE = 0x3270f0,
    AIM_POSE = 0xb2cd20,
    RECOIL_BASIS = 0x6c,
};

static unsigned equipped_slot(uintptr_t main)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    return game ? *(const uint8_t *)(game + WEAPON_SLOT) : 0;
}

// The retail registration for Wep17 is separate from Wep11 (TMP).
static int matilda_weapon(uintptr_t main, unsigned slot)
{
    return slot == CRM_MATILDA_SLOT && *(const uintptr_t *)(main + HANDLER) == main + CRM_MATILDA_MOVE;
}

static int machine_weapon(uintptr_t main, unsigned slot)
{
    return slot != CRM_MATILDA_SLOT && *(const uintptr_t *)(main + HANDLER) == main + MACHINE_MOVE;
}

int crm_has_calibrated_grip(const uint8_t *game)
{
    enum CrmCampaign campaign = crm_campaign(game);
    return (campaign == CRM_CAMPAIGN_LEON || campaign == CRM_MERC_LEON) &&
           crm_player_controls_available(game);
}

static uintptr_t ready_gun(uintptr_t main, uintptr_t player)
{
    const void *game = *(const void *const *)(main + GAME);
    if (!player || player != *(const uintptr_t *)(main + PLAYER) ||
        !crm_gun_playable_rig(game) ||
        *(const uint8_t *)(main + CAMERA_MODE) != 0x0a ||
        !(*(const uint64_t *)(main + HELD_INPUT) & 0x10u) ||
        *(const uint16_t *)(player + 0x114) != 0x600)
        return 0;

    uintptr_t state = *(const uintptr_t *)(player + 0x938);
    uintptr_t gun = state ? *(const uintptr_t *)(state + 0x38) : 0;
    return gun && *(const uintptr_t *)(gun + 0x3f8) == player ? gun : 0;
}

// PlWepLockRand has just copied the equipped weapon's own four tuning
// values. Limit idle wandering on Wep11; retain the native time step, RNG,
// aim centre and exact player input. After recoil any existing displacement
// is allowed to settle without snapping to the smaller envelope.
void crm_machine_held_sway(uintptr_t player, uintptr_t main, float *tuning,
                           const float *pitch, const float *yaw)
{
    unsigned slot = equipped_slot(main);
    if ((slot != 11 && slot != 12) || !ready_gun(main, player) ||
        *(const uint8_t *)(player + 0x116) != 1)
        return;

    const uint8_t *state = *(const uint8_t *const *)(player + 0x938);
    float pitch_offset = __builtin_fabsf(*pitch - *(const float *)(state + 0x28));
    float yaw_offset = __builtin_fabsf(*yaw - *(const float *)(state + 0x2c));
    float limit = tuning[0];
    const float scale = .25f;
    if (!(limit > 0.f && limit < 1.57f) || !(pitch_offset <= limit && yaw_offset <= limit))
        return;

    float occupied = pitch_offset > yaw_offset ? pitch_offset : yaw_offset;
    tuning[0] = occupied > limit * scale ? occupied : limit * scale;
    tuning[2] *= scale;
    tuning[3] *= scale;
}

// Some original firing clips animate the effect socket sideways independently
// of the barrel. Keep its ready attachment in parent space. The current gun
// still supplies recoil, skinning and all effect sequence offsets each frame.
enum { MAX_READY_PARTS = 32 };
static struct {
    uintptr_t gun, root, game, player;
    uint32_t room, epoch, count, index;
    enum CrmCampaign campaign;
    struct { uintptr_t part, parent; Point offset; } ready[MAX_READY_PARTS];
} flash;

static void place_flash_socket(void)
{
    // The effect can be delivered after a costume or weapon rebuilt its parts.
    // Resolve the socket on the live model before reading any cached bone.
    uintptr_t part = *(const uintptr_t *)(flash.gun + 0x108);
    if (!part || part != flash.root || *(const uint8_t *)(flash.gun + 0x11a) != flash.count)
        return;
    if (*(const uint8_t *)(flash.gun + 9) & 32u) {
        part += flash.index * 0x1f0u;
    } else {
        for (unsigned i = 0; i < flash.index && part; ++i)
            part = *(const uintptr_t *)(part + 0x108);
    }
    if (!part || part != flash.ready[flash.index].part ||
        *(const uintptr_t *)(part + 0x78) != flash.root)
        return;
    const float *parent = (const float *)(flash.root + 0x18);
    const Point *local = &flash.ready[flash.index].offset;
    float *world = (float *)(part + 0x18);
    float *position = (float *)(part + 0x80);
    for (unsigned i = 0; i < 3; ++i) {
        const float *row = parent + 4 * i;
        position[i] = world[4 * i + 3] =
            row[3] + row[0] * local->x + row[1] * local->y + row[2] * local->z;
    }
}

void crm_gun_effect_pose(uintptr_t gun, uintptr_t player, uintptr_t main)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    uintptr_t handler = *(const uintptr_t *)(main + HANDLER);
    if (!gun || handler == main + CRM_KRAUSER_BOW_MOVE || handler == main + CRM_ADA_BOW_MOVE ||
        ready_gun(main, player) != gun) {
        flash.gun = 0;
        return;
    }
    unsigned phase = *(const uint8_t *)(player + 0x116);
    uintptr_t root = *(const uintptr_t *)(gun + 0x108);
    unsigned count = *(const uint8_t *)(gun + 0x11a);
    uint32_t room = *(const uint32_t *)(game + ROOM);
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    enum CrmCampaign campaign = crm_campaign((const void *)game);
    // The ready handler submits the stock laser every tick. Its fire handler
    // still updates aim but omits that submission until the clip is over.
    // Request a native sight update on the equipped model while it recoils.
    if (phase == 2 && (crm_settings_word & 1u) &&
        (handler == main + HANDGUN_MOVE ||
         matilda_weapon(main, equipped_slot(main))) &&
        laser.gun == gun && laser.player == player && laser.game == game &&
        laser.handler == handler && laser.room == room && laser.campaign == campaign &&
        epoch - laser.epoch <= 3)
        *(uint8_t *)(gun + 0x404) |= 1u;
    int same = flash.gun == gun && flash.player == player && flash.root == root && flash.game == game &&
               flash.room == room && flash.campaign == campaign &&
               flash.count == count && epoch - flash.epoch <= 2;
    if (phase == 2 && same) {
        flash.epoch = epoch;
        if (flash.index)
            place_flash_socket();
        return;
    }
    if (phase != 1 || *(const uint8_t *)(player + 0x117) != 1 ||
        !root || !count || count > MAX_READY_PARTS) {
        flash.gun = 0;
        return;
    }
    if (same && flash.epoch == epoch && !flash.index)
        return;
    flash.index = 0;
    flash.gun = gun;
    flash.player = player;
    flash.game = game;
    flash.campaign = campaign;
    flash.root = root;
    flash.room = room;
    flash.epoch = epoch;
    uintptr_t part = root;
    for (flash.count = 0; flash.count < count && part; ++flash.count) {
        const float *local = (const float *)(part + 0x48);
        flash.ready[flash.count].part = part;
        flash.ready[flash.count].parent = *(const uintptr_t *)(part + 0x78);
        flash.ready[flash.count].offset = (Point){local[3], local[7], local[11]};
        part = (*(const uint8_t *)(gun + 9) & 32u) ? part + 0x1f0 : *(const uintptr_t *)(part + 0x108);
    }
}

// Called for the weapon model's own muzzle sequence. Read the actual part
// number from the loaded asset, including replacement weapon models.
void crm_flash_sequence(const uint8_t *sequence, uintptr_t gun, unsigned bank,
                        unsigned variant, unsigned kind, uintptr_t main)
{
    if (kind != 10 || variant > 1 || !sequence || !gun || flash.gun != gun ||
        !*(const uint16_t *)sequence ||
        *(const uintptr_t *)(main + GAME) != flash.game ||
        flash.campaign != crm_campaign((const void *)flash.game) ||
        flash.room != *(const uint32_t *)(flash.game + ROOM) ||
        *(const uint32_t *)(main + INPUT_EPOCH) - flash.epoch > 2)
        return;
    // Match the weapon's muzzle effect bank across the native weapon classes.
    // Several guns select the suppressed or alternate emitter from G+0x5035.
    switch (bank) {
    case 0x38: case 0x39: case 0x3b: case 0x3c: case 0x3d:
    case 0x40: case 0x48: case 0x4b: case 0x4e:
        break;
    case 0x3e: case 0x3f: case 0x4c:
        // Native muzzle calls 34167c/3420ac/344684 use only sequence zero.
        if (variant) return;
        break;
    default:
        return;
    }
    unsigned index = sequence[0x30 + 7];
    if (!index || index >= flash.count || flash.ready[index].parent != flash.root ||
        ready_gun(main, flash.player) != gun)
        return;
    flash.index = index;
    place_flash_socket();
}

// Camera-to-world matrix used by the displayed view. Store the last
// firing beam in camera coordinates so it follows the next turn or strafe.
static int view_basis_ok(const float *m)
{
    for (unsigned row = 0; row < 3; ++row) {
        const float *r = m + row * 4;
        float length2 = r[0]*r[0] + r[1]*r[1] + r[2]*r[2];
        if (!(length2 > .99f && length2 < 1.01f))
            return 0;
    }
    return 1;
}

static void record_firing_beam(uintptr_t main, uintptr_t player)
{
    laser.firing_beam = 0;
    if ((!machine_weapon(main, laser.slot) && !matilda_weapon(main, laser.slot)) ||
        *(const uint8_t *)(player + 0x116) != 2)
        return;
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    const float *m = (const float *)(game + VIEW_MATRIX);
    if (!crm_gun_playable_rig((const uint8_t *)game) || !view_basis_ok(m))
        return;
    Point p = {laser.endpoint.x-m[3], laser.endpoint.y-m[7], laser.endpoint.z-m[11]};
    laser.view_endpoint = (Point){p.x*m[0] + p.y*m[4] + p.z*m[8],
                                  p.x*m[1] + p.y*m[5] + p.z*m[9],
                                  p.x*m[2] + p.y*m[6] + p.z*m[10]};
    laser.firing_beam = 1;
}

void crm_handgun_laser_ray(uintptr_t gun, Point *muzzle, Point *endpoint, uintptr_t main)
{
    ((void (*)(uintptr_t, Point *, Point *))(main + 0x2e8ef0))(gun, muzzle, endpoint);
    laser.gun = 0;
    unsigned slot = equipped_slot(main);
    uintptr_t handler = *(const uintptr_t *)(main + HANDLER);
    if (handler != main + HANDGUN_MOVE && handler != main + MACHINE_MOVE && !matilda_weapon(main, slot))
        return;

    uintptr_t player = *(const uintptr_t *)(main + PLAYER);
    if (!gun || gun != ready_gun(main, player))
        return;

    Point ray = { endpoint->x - muzzle->x, endpoint->y - muzzle->y, endpoint->z - muzzle->z };
    float length2 = ray.x * ray.x + ray.y * ray.y + ray.z * ray.z;
    if (!(length2 > 100.f && length2 < 1.e12f))
        return;

    laser.player = player;
    laser.gun = gun;
    laser.handler = handler;
    laser.game = *(const uintptr_t *)(main + GAME);
    laser.campaign = crm_campaign((const void *)laser.game);
    laser.room = *(const uint32_t *)(laser.game + ROOM);
    laser.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    laser.muzzle = *muzzle;
    laser.endpoint = *endpoint;
    laser.slot = slot;
    record_firing_beam(main, player);
}

static int same_context(uintptr_t main)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    return game && laser.game == game && laser.handler == *(const uintptr_t *)(main + HANDLER) &&
           laser.room == *(const uint32_t *)(game + ROOM) &&
           laser.campaign == crm_campaign((const void *)game);
}

static int current_laser(uintptr_t main, uintptr_t player, unsigned slot)
{
    return laser.gun && laser.player == player && laser.slot == slot && same_context(main) &&
           *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch <= 1u &&
           ready_gun(main, player) == laser.gun;
}

static int owned_tmp_pose(uintptr_t main, uintptr_t player)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    const uintptr_t *pose = (const uintptr_t *)(main + AIM_POSE);
    return crm_gun_playable_rig((const uint8_t *)game) &&
           pose[0] == player && pose[1] == laser.gun;
}

int crm_tmp_keep_held_pose(uintptr_t player, unsigned weapon_class, uintptr_t main)
{
    unsigned slot = equipped_slot(main);
    if (weapon_class != 3 || !machine_weapon(main, slot) ||
        !current_laser(main, player, slot) || laser.endpoint.y >= laser.muzzle.y)
        return 0;
    // The first firing clip has a different neutral transform from ready.
    // Ask the existing pose solver to align that clip once before drawing.
    if (owned_tmp_pose(main, player)) {
        uint32_t *basis = (uint32_t *)(main + AIM_POSE + RECOIL_BASIS);
        if (*basis == 0)
            *basis = 1;
    }
    return 1;
}

void crm_handgun_fire_ray(uintptr_t player, const Point *muzzle, const Point *endpoint,
                          unsigned slot, unsigned flags, uintptr_t main, float power)
{
    if (!machine_weapon(main, slot) && equipped_slot(main) == slot && current_laser(main, player, slot)) {
        muzzle = &laser.muzzle;
        endpoint = &laser.endpoint;
    }
    ((void (*)(uintptr_t, const Point *, const Point *, unsigned, unsigned, float))
        (main + 0x33b770))(player, muzzle, endpoint, slot, flags, power);
}

static float dot(Point a, Point b)
{
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

static Point cross(Point a, Point b)
{
    return (Point){ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z,
                    a.x * b.y - a.y * b.x };
}

static Point scale(Point p, float factor)
{
    return (Point){ p.x * factor, p.y * factor, p.z * factor };
}

// The P.R.L. fires its first beam from part 8. Its normal controller uses
// the barrel axis for that beam and for the initial short-flash search cone.
// Converge those two native inputs on the displayed sight point before the
// game performs its own target search, charge selection and chained beams.
void crm_prl_sight(uintptr_t gun, const Point *muzzle, Point *shot, uintptr_t main, int short_flash)
{
    uintptr_t player = *(const uintptr_t *)(main + PLAYER);
    if (!gun || equipped_slot(main) != CRM_PRL_SLOT ||
        *(const uintptr_t *)(main + HANDLER) != main + CRM_PRL_MOVE ||
        ready_gun(main, player) != gun)
        return;
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const float *m = (const float *)(game + VIEW_MATRIX);
    if (!view_basis_ok(m))
        return;
    Point dir = {-m[2], -m[6], -m[10]};
    Point eye = {m[3], m[7], m[11]};
    Point end = {eye.x + 50000.f*dir.x, eye.y + 50000.f*dir.y, eye.z + 50000.f*dir.z};
    float hit[4], normal[4];
    if (((cam_ray_fn)(main + 0x10940))(hit, normal, eye.x, eye.y, eye.z, end.x, end.y, end.z) & 1u) {
        Point ahead = {hit[0] - muzzle->x, hit[1] - muzzle->y, hit[2] - muzzle->z};
        if (dot(ahead, dir) > 30.f)
            end = (Point){hit[0], hit[1], hit[2]};
    }
    Point to = {end.x - muzzle->x, end.y - muzzle->y, end.z - muzzle->z};
    Point from = *shot;
    if (short_flash)
        from = (Point){from.x - muzzle->x, from.y - muzzle->y, from.z - muzzle->z};
    float len2 = dot(from, from), distance2 = dot(to, to);
    if (!(len2 > 1.f && len2 < 1.e10f && distance2 > 1.f && distance2 < 1.e10f))
        return;
    Point aim = scale(to, __builtin_sqrtf(len2 / distance2));
    if (short_flash)
        aim = (Point){aim.x + muzzle->x, aim.y + muzzle->y, aim.z + muzzle->z};
    *shot = aim;
}

void crm_tmp_spread_ray(const float *muzzle_pose, const Point *direction,
                        Point *world_direction, uintptr_t main, uintptr_t player, unsigned repeat)
{
    // Transform both native random offsets first. The next game instructions own aim assist.
    ((void (*)(const float *, const Point *, Point *))(main + 0x279ab0))
        (muzzle_pose, direction, world_direction);
    unsigned slot = equipped_slot(main);
    // Wep17 keeps its two random offsets and its automatic burst timer.
    // Its in-place shot vector is at sp+0x30, its world muzzle at sp+0x40.
    int matilda = repeat == 2;
    if (matilda ? !matilda_weapon(main, slot) : !machine_weapon(main, slot))
        return;
    Point endpoint = laser.endpoint;
    if (!current_laser(main, player, slot)) {
        // Six poll ticks separate consecutive TMP rounds. Only the native
        // repeat path may use a beam recorded during this same firing clip.
        uint32_t age = *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch;
        if (!repeat || !laser.firing_beam || age > 6 || !laser.gun || !same_context(main) ||
            laser.player != player || laser.slot != slot || !owned_tmp_pose(main, player) ||
            ready_gun(main, player) != laser.gun || *(const uint8_t *)(player + 0x116) != 2 ||
            *(const uint32_t *)(main + AIM_POSE + RECOIL_BASIS) != 2)
            return;
        uintptr_t game = *(const uintptr_t *)(main + GAME);
        const float *m = (const float *)(game + VIEW_MATRIX);
        if (!view_basis_ok(m))
            return;
        Point p = laser.view_endpoint;
        endpoint = (Point){m[0]*p.x + m[1]*p.y + m[2]*p.z + m[3],
                           m[4]*p.x + m[5]*p.y + m[6]*p.z + m[7],
                           m[8]*p.x + m[9]*p.y + m[10]*p.z + m[11]};
    }

    const Point *muzzle = matilda ? (const Point *)((uintptr_t)world_direction + 16) : world_direction - 1;
    Point from = { -muzzle_pose[0], -muzzle_pose[4], -muzzle_pose[8] };
    Point to = { endpoint.x - muzzle->x, endpoint.y - muzzle->y,
                 endpoint.z - muzzle->z };
    float from2 = dot(from, from), to2 = dot(to, to);
    if (!(from2 > 0.25f && from2 < 4.f && to2 > 100.f && to2 < 1.e12f))
        return;
    from = scale(from, 1.f / __builtin_sqrtf(from2));
    to = scale(to, 1.f / __builtin_sqrtf(to2));
    float cosine = dot(from, to);
    if (!(cosine > 0.f))
        return;

    // Rotate the complete shot direction from the native forward axis onto
    // the laser's center. This keeps the offsets from both native random draws.
    Point axis = cross(from, to);
    Point first = cross(axis, *world_direction);
    Point second = scale(cross(axis, first), 1.f / (1.f + cosine));
    world_direction->x += first.x + second.x;
    world_direction->y += first.y + second.y;
    world_direction->z += first.z + second.z;
}
