#include <stdint.h>

typedef struct {
    float x, y, z;
} Point;

static struct {
    uintptr_t player, gun;
    uint32_t epoch;
    Point muzzle, endpoint;
    unsigned slot;
} laser;

enum {
    GAME = 0xb1ae08,
    PLAYER = 0x113b398,
    INPUT_EPOCH = 0xb2c7e0,
    HELD_INPUT = 0x124ec50,
    CAMERA_MODE = 0x113176c,
    WEAPON_SLOT = 0x5034,
    TMP_SLOT = 0x0b,
    MATILDA_SLOT = 0x11,
};

static unsigned equipped_slot(uintptr_t main)
{
    uintptr_t game = *(const uintptr_t *)(main + GAME);
    return game ? *(const uint8_t *)(game + WEAPON_SLOT) : 0;
}

static uintptr_t ready_gun(uintptr_t main, uintptr_t player)
{
    if (!player || player != *(const uintptr_t *)(main + PLAYER) ||
        *(const uint8_t *)(main + CAMERA_MODE) != 0x0a ||
        !(*(const uint64_t *)(main + HELD_INPUT) & 0x10u) ||
        *(const uint16_t *)(player + 0x114) != 0x600)
        return 0;

    uintptr_t state = *(const uintptr_t *)(player + 0x938);
    uintptr_t gun = state ? *(const uintptr_t *)(state + 0x38) : 0;
    return gun && *(const uintptr_t *)(gun + 0x3f8) == player ? gun : 0;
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
    laser.epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    laser.muzzle = *muzzle;
    laser.endpoint = *endpoint;
    laser.slot = slot;
}

static int current_laser(uintptr_t main, uintptr_t player, unsigned slot)
{
    return laser.gun && laser.player == player && laser.slot == slot &&
           *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch <= 1u &&
           ready_gun(main, player) == laser.gun;
}

int crm_tmp_keep_held_pose(uintptr_t player, unsigned weapon_class, uintptr_t main)
{
    // Near the floor the old shot-only solve can alternately accept and
    // reject its close target during a burst. With the downward TMP beam
    // available, use the existing held pose and correct the shot ray below.
    return weapon_class == 3 && equipped_slot(main) == TMP_SLOT &&
           current_laser(main, player, TMP_SLOT) && laser.endpoint.y < laser.muzzle.y;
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
                        Point *world_direction, uintptr_t main, uintptr_t player)
{
    // The two native TMP shot paths put the world-space muzzle immediately
    // before the in-place direction. The next game instructions own aim assist.
    ((void (*)(const float *, const Point *, Point *))(main + 0x279ab0))
        (muzzle_pose, direction, world_direction);
    if (equipped_slot(main) != TMP_SLOT || !current_laser(main, player, TMP_SLOT))
        return;

    const Point *muzzle = (const Point *)((uintptr_t)world_direction - sizeof(Point));
    Point from = { -muzzle_pose[0], -muzzle_pose[4], -muzzle_pose[8] };
    Point to = { laser.endpoint.x - muzzle->x, laser.endpoint.y - muzzle->y,
                 laser.endpoint.z - muzzle->z };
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
