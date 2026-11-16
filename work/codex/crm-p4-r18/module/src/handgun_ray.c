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
    if ((slot < 1 || slot > 4) && slot != MATILDA_SLOT)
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

void crm_handgun_fire_ray(uintptr_t player, const Point *muzzle, const Point *endpoint,
                          unsigned slot, unsigned flags, uintptr_t main, float power)
{
    if (laser.gun && laser.player == player && laser.slot == slot &&
        equipped_slot(main) == slot &&
        *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch <= 1u &&
        ready_gun(main, player) == laser.gun) {
        muzzle = &laser.muzzle;
        endpoint = &laser.endpoint;
    }
    ((void (*)(uintptr_t, const Point *, const Point *, unsigned, unsigned, float))
        (main + 0x33b770))(player, muzzle, endpoint, slot, flags, power);
}
