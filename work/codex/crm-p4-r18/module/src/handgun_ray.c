#include <stdint.h>
#include "campaign.h"

typedef struct {
    float x, y, z;
} Point;

static struct {
    uintptr_t player, gun, game;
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
    TMP_SLOT = 0x0b,
    MATILDA_SLOT = 0x11,
    CHARACTER = 0x503c,
    AIM_POSE = 0xb2cd20,
    RECOIL_BASIS = 0x6c,
};

static unsigned equipped_slot(uintptr_t main)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    return game ? *(const uint8_t *)(game + WEAPON_SLOT) : 0;
}

static uintptr_t ready_gun(uintptr_t main, uintptr_t player)
{
    const void *game = *(const void *const *)(main + GAME);
    if (!player || player != *(const uintptr_t *)(main + PLAYER) ||
        (crm_is_ada_campaign(game) && !crm_ada_controls_available(game)) ||
        *(const uint8_t *)(main + CAMERA_MODE) != 0x0a ||
        !(*(const uint64_t *)(main + HELD_INPUT) & 0x10u) ||
        *(const uint16_t *)(player + 0x114) != 0x600)
        return 0;

    uintptr_t state = *(const uintptr_t *)(player + 0x938);
    uintptr_t gun = state ? *(const uintptr_t *)(state + 0x38) : 0;
    return gun && *(const uintptr_t *)(gun + 0x3f8) == player ? gun : 0;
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
    if (laser.slot != TMP_SLOT || *(const uint8_t *)(player + 0x116) != 2)
        return;
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    const float *m = (const float *)(game + VIEW_MATRIX);
    if (*(const uint8_t *)(game + CHARACTER) || !view_basis_ok(m))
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
    // Punisher, Handgun, Red9 and Blacktail share a firing routine. Matilda has its own.
    if ((slot < 1 || slot > 4) && slot != MATILDA_SLOT && slot != TMP_SLOT)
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
    return game && laser.game == game && laser.room == *(const uint32_t *)(game + ROOM) &&
           laser.campaign == crm_campaign((const void *)game);
}

static int current_laser(uintptr_t main, uintptr_t player, unsigned slot)
{
    return laser.gun && laser.player == player && laser.slot == slot && same_context(main) &&
           *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch <= 1u &&
           ready_gun(main, player) == laser.gun;
}

static int leon_tmp_pose(uintptr_t main, uintptr_t player)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    const uintptr_t *pose = (const uintptr_t *)(main + AIM_POSE);
    return game && *(const uint8_t *)(game + CHARACTER) == 0 &&
           pose[0] == player && pose[1] == laser.gun;
}

int crm_tmp_keep_held_pose(uintptr_t player, unsigned weapon_class, uintptr_t main)
{
    if (weapon_class != 3 || equipped_slot(main) != TMP_SLOT ||
        !current_laser(main, player, TMP_SLOT) || laser.endpoint.y >= laser.muzzle.y)
        return 0;
    // The first firing clip has a different neutral transform from ready.
    // Ask the existing pose solver to align that clip once before drawing.
    if (leon_tmp_pose(main, player)) {
        uint32_t *basis = (uint32_t *)(main + AIM_POSE + RECOIL_BASIS);
        if (*basis == 0)
            *basis = 1;
    }
    return 1;
}

void crm_handgun_fire_ray(uintptr_t player, const Point *muzzle, const Point *endpoint,
                          unsigned slot, unsigned flags, uintptr_t main, float power)
{
    if (slot != TMP_SLOT && equipped_slot(main) == slot && current_laser(main, player, slot)) {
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

void crm_tmp_spread_ray(const float *muzzle_pose, const Point *direction,
                        Point *world_direction, uintptr_t main, uintptr_t player, unsigned repeat)
{
    // The two native TMP shot paths put the world-space muzzle immediately
    // before the in-place direction. The next game instructions own aim assist.
    ((void (*)(const float *, const Point *, Point *))(main + 0x279ab0))
        (muzzle_pose, direction, world_direction);
    if (equipped_slot(main) != TMP_SLOT)
        return;
    Point endpoint = laser.endpoint;
    if (!current_laser(main, player, TMP_SLOT)) {
        // Six poll ticks separate consecutive TMP rounds. Only the native
        // repeat path may use a beam recorded during this same firing clip.
        uint32_t age = *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch;
        if (!repeat || !laser.firing_beam || age > 6 || !laser.gun || !same_context(main) ||
            laser.player != player || laser.slot != TMP_SLOT || !leon_tmp_pose(main, player) ||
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

    const Point *muzzle = (const Point *)((uintptr_t)world_direction - sizeof(Point));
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
