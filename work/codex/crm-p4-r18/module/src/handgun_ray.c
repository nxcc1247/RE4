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

// An enemy hitting the player can still be directly across the shoulder view
// on the first frame of the next draw. That frame normally calibrates the
// torso for the entire aim hold, even after the enemy has walked away.
static struct {
    uintptr_t player, game, gun, handler;
    uint32_t room, generation, serial, checked;
    enum CrmCampaign campaign;
    unsigned active;
    Point eye_offset, direction, contact;
} hit_sight;

void crm_arm_hit_sight(uintptr_t main, const uint8_t *player, const uint8_t *game, const uint8_t *gun)
{
    hit_sight.player = 0;
    hit_sight.active = 0;
    if (!player || !gun || !game)
        return;
    uintptr_t handler = *(const uintptr_t *)(main + HANDLER);
    if (handler != main + HANDGUN_MOVE && !machine_weapon(main, game[WEAPON_SLOT]) &&
        !matilda_weapon(main, game[WEAPON_SLOT]))
        return;
    hit_sight.game = (uintptr_t)game;
    hit_sight.gun = (uintptr_t)gun;
    hit_sight.handler = handler;
    hit_sight.campaign = crm_campaign(game);
    hit_sight.room = *(const uint32_t *)(game + ROOM);
    hit_sight.generation = *(const uint32_t *)(main + 0xb2cc4c);
    hit_sight.serial = *(const uint32_t *)(main + INPUT_EPOCH);
    hit_sight.player = (uintptr_t)player;
}

typedef unsigned (*target_query)(const Point *, Point *, unsigned, unsigned, uintptr_t *, unsigned *);

static int same_hit_sight(uintptr_t main, int first)
{
    if (!hit_sight.player || (!first && !hit_sight.active) ||
        *(const uintptr_t *)(main + PLAYER) != hit_sight.player ||
        *(const uintptr_t *)(main + GAME) != hit_sight.game ||
        *(const uintptr_t *)(main + HANDLER) != hit_sight.handler ||
        crm_campaign((const void *)hit_sight.game) != hit_sight.campaign ||
        *(const uint32_t *)(hit_sight.game + ROOM) != hit_sight.room ||
        *(const uint32_t *)(main + 0xb2cc4c) != hit_sight.generation)
        return 0;
    if (first)
        return hit_sight.serial == *(const uint32_t *)(main + INPUT_EPOCH);
    const uint8_t *pose = (const uint8_t *)(main + AIM_POSE);
    return *(const uintptr_t *)pose == hit_sight.player &&
           *(const uintptr_t *)(pose + 8) == hit_sight.gun &&
           *(const uint32_t *)(pose + 0x1c) == hit_sight.serial;
}

static int within_hit_reach(const Point *contact)
{
    const Point *pos = (const Point *)(hit_sight.player + 0xa4);
    float x = contact->x - pos->x, y = contact->y - pos->y - 1450.f, z = contact->z - pos->z;
    return x*x + y*y + z*z < 2200.f*2200.f;
}

static float distance2(Point a, Point b)
{
    float x = a.x-b.x, y = a.y-b.y, z = a.z-b.z;
    return x*x + y*y + z*z;
}

// A retreating shoulder translates the eye even with a neutral stick. At a
// side wall that small parallax can move the hands across the body. Reuse
// the last reachable wall point only while it is still the first surface.
static void redraw_wall_contact(uintptr_t main, const Point *eye, Point *end, unsigned mode, unsigned slot)
{
    if (*(const uintptr_t *)(main + HANDLER) != main + HANDGUN_MOVE)
        return;
    const uint8_t *player = *(const uint8_t *const *)(main + PLAYER);
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    const uint8_t *weapon = player ? *(const uint8_t *const *)(player + 0x938) : 0;
    const uint8_t *gun = weapon ? *(const uint8_t *const *)(weapon + 0x38) : 0;
    const float *previous = crm_handgun_redraw_wall(main, player, game, gun);
    if (!previous)
        return;
    Point chest = *(const Point *)(player + 0xa4);
    chest.y += 1450.f;
    if (!(distance2(*end, chest) < 1450.f*1450.f))
        return;

    target_query query = (target_query)(main + 0x1d1980);
    Point wall = {previous[0], previous[1], previous[2]};
    uintptr_t actor = 0;
    unsigned attribute = 0;
    // The old pose's manual flag survives until this capture publishes.
    // After aiming by hand, use the most recent physical beam instead.
    if (*(const uint32_t *)(main + AIM_POSE + 0x4c)) {
        if (laser.gun != (uintptr_t)gun || laser.player != (uintptr_t)player ||
            laser.game != (uintptr_t)game || laser.slot != slot ||
            *(const uint32_t *)(main + INPUT_EPOCH) - laser.epoch > 48)
            return;
        wall = laser.endpoint;
        if (query(&laser.muzzle, &wall, mode, slot, &actor, &attribute) != 1 || actor)
            return;
    }
    if (!(distance2(wall, chest) < 1450.f*1450.f && distance2(wall, *end) < 750.f*750.f))
        return;
    float ax = wall.x-chest.x, az = wall.z-chest.z, bx = end->x-chest.x, bz = end->z-chest.z;
    float forward = ax*bx + az*bz, side = ax*bz - az*bx;
    // Ignore ordinary frontal parallax. The measured faulty draws differ
    // by over 15 degrees horizontally as seen from the upper body.
    if (!(forward > 0.f && __builtin_fabsf(side) > .176327f*forward))
        return;

    // A wall also intersects a parallel sightline slightly above the mark.
    // A floor or tabletop seen at a steep angle must keep its new target.
    Point check = {wall.x + .02f*(wall.x-eye->x), wall.y + .02f*(wall.y-eye->y),
                   wall.z + .02f*(wall.z-eye->z)};
    Point upper_eye = *eye, upper_end = check, upper_wall = wall;
    upper_eye.y += 64.f;
    upper_end.y += 64.f;
    upper_wall.y += 64.f;
    if (query(&upper_eye, &upper_end, mode, slot, &actor, &attribute) != 1 || actor ||
        !(distance2(upper_end, upper_wall) < 16.f*16.f))
        return;
    if (query(eye, &check, mode, slot, &actor, &attribute) == 1 && !actor &&
        distance2(check, wall) < 16.f*16.f)
        *end = check;
}

unsigned crm_hit_pose_contact(const Point *eye, Point *end, unsigned mode, unsigned slot,
                              uintptr_t *actor, unsigned *attribute, uintptr_t main, int first)
{
    target_query query = (target_query)(main + 0x1d1980);
    Point far = *end;
    if (!same_hit_sight(main, first)) {
        unsigned kind = query(eye, end, mode, slot, actor, attribute);
        if (first && kind == 1 && (!actor || !*actor))
            redraw_wall_contact(main, eye, end, mode, slot);
        if (first && kind <= 3) {
            const Point *goal = kind ? end : &far;
            crm_draw_grip_contact(main, slot, kind, goal->x, goal->z);
        }
        return kind;
    }
    unsigned kind = query(eye, end, mode, slot, actor, attribute);
    if ((kind != 2 && kind != 3) || !actor || !*actor || !within_hit_reach(end))
        return kind;
    if (first) {
        const Point *pos = (const Point *)(hit_sight.player + 0xa4);
        Point delta = {far.x-eye->x, far.y-eye->y, far.z-eye->z};
        float length = __builtin_sqrtf(delta.x*delta.x + delta.y*delta.y + delta.z*delta.z);
        if (!(length > 100.f && length < 1.e6f))
            return kind;
        hit_sight.eye_offset = (Point){eye->x-pos->x, eye->y-pos->y, eye->z-pos->z};
        hit_sight.direction = (Point){delta.x/length, delta.y/length, delta.z/length};
        hit_sight.contact = *end;
        hit_sight.checked = hit_sight.serial;
        hit_sight.active = 1;
    }
    // Use GetWepTargetPos's own EatMgr query and obstruction mask to
    // calibrate the hands. Its enemy intersection remains the live shot goal.
    Point surface;
    uintptr_t manager = *(const uintptr_t *)(main + 0xb25e80);
    unsigned wall = ((unsigned (*)(uintptr_t, const Point *, const Point *, Point *, void *,
                                   unsigned, unsigned))(main + 0x8330))
                    (manager, eye, &far, &surface, 0, 0, 0x400000);
    *end = wall ? surface : far;
    *actor = 0;
    if (attribute) *attribute = wall;
    return wall != 0;
}

static void recover_hit_laser(uintptr_t main, uintptr_t gun, Point *muzzle, Point *end)
{
    if (!hit_sight.active || hit_sight.gun != gun)
        return;
    if (!same_hit_sight(main, 0) || ready_gun(main, hit_sight.player) != gun) {
        hit_sight.active = 0;
        return;
    }
    uint32_t epoch = *(const uint32_t *)(main + INPUT_EPOCH);
    if (hit_sight.checked != epoch) {
        const Point *pos = (const Point *)(hit_sight.player + 0xa4);
        Point eye = {pos->x+hit_sight.eye_offset.x, pos->y+hit_sight.eye_offset.y, pos->z+hit_sight.eye_offset.z};
        const float *m = (const float *)(hit_sight.game + VIEW_MATRIX);
        Point dir = hit_sight.direction;
        // Once manual aim moves the reticle, use the displayed optical ray.
        if (*(const uint32_t *)(main + AIM_POSE + 0x4c)) {
            dir = (Point){-m[2], -m[6], -m[10]};
            eye = (Point){m[3], m[7], m[11]};
        }
        Point actual = {eye.x+50000.f*dir.x, eye.y+50000.f*dir.y, eye.z+50000.f*dir.z};
        uintptr_t actor = 0;
        unsigned kind = ((target_query)(main + 0x1d1980))
                        (&eye, &actual, 0, equipped_slot(main), &actor, 0);
        if (!actor || (kind != 2 && kind != 3) || !within_hit_reach(&actual)) {
            hit_sight.active = 0;
            return;
        }
        hit_sight.checked = epoch;
        hit_sight.contact = actual;
    }
    Point to = {hit_sight.contact.x-muzzle->x, hit_sight.contact.y-muzzle->y, hit_sight.contact.z-muzzle->z};
    Point from = {end->x-muzzle->x, end->y-muzzle->y, end->z-muzzle->z};
    float n2 = to.x*to.x + to.y*to.y + to.z*to.z;
    float r2 = from.x*from.x + from.y*from.y + from.z*from.z;
    if (!(n2 > 1.f && r2 > 1.f && r2 < 1.e12f && to.x*from.x+to.y*from.y+to.z*from.z > 0.f))
        return;
    float scale = __builtin_sqrtf(r2/n2);
    *end = (Point){muzzle->x+scale*to.x, muzzle->y+scale*to.y, muzzle->z+scale*to.z};
    // The caller's unmodified 2e87e0 ray from this actual muzzle still
    // chooses the FIRST obstacle. Fire and burst reuse the same native ray.
}

// Some draw clips move the grip through level before reaching a pitched target. Blending
// a fraction of the changing clip's correction retains that reversal. Pick
// the visible bore path once, and let the existing chest solver put both hands
// and the weapon on its intermediate point. The first ready laser takes over.
static struct {
    uintptr_t player, gun;
    uint32_t room, generation, serial;
    float start_frame, ready_frame;
    Point initial_axis;
    float machine_lift, cross_body;
} grip_raise;

static int same_raise(uintptr_t player, uintptr_t gun, const uint8_t *pose)
{
    return gun && grip_raise.player == player && grip_raise.gun == gun &&
           *(const uintptr_t *)pose == player && *(const uintptr_t *)(pose + 8) == gun &&
           grip_raise.serial == *(const uint32_t *)(pose + 0x1c) &&
           grip_raise.room == *(const uint32_t *)(pose + 0x10) &&
           grip_raise.generation == *(const uint32_t *)(pose + 0x14);
}

int crm_has_calibrated_grip(const uint8_t *game, uintptr_t player, uintptr_t main)
{
    enum CrmCampaign campaign = crm_campaign(game);
    if ((campaign != CRM_CAMPAIGN_LEON && campaign != CRM_MERC_LEON) ||
        !crm_player_controls_available(game))
        return 0;
    // This table was measured with the handgun already raised. During the
    // draw the retail fallback instead obtains the current gun marker and
    // chest from the animated model, so both inputs belong to this frame.
    const uint8_t *pose = (const uint8_t *)(main + AIM_POSE);
    return grip_raise.player != player || !same_raise(player, ready_gun(main, player), pose);
}

static float unit_weight(float x)
{
    return __builtin_fminf(1.f, __builtin_fmaxf(0.f, x));
}

void crm_begin_raise_grip(uintptr_t main, uintptr_t player, float sight_y)
{
    const uint8_t *pose = (const uint8_t *)(main + AIM_POSE);
    grip_raise.player = player;
    grip_raise.gun = ready_gun(main, player);
    grip_raise.serial = *(const uint32_t *)(pose + 0x1c);
    grip_raise.room = *(const uint32_t *)(pose + 0x10);
    grip_raise.generation = *(const uint32_t *)(pose + 0x14);
    uintptr_t handler = *(const uintptr_t *)(main + HANDLER) - main;
    // First laser in the handgun and machine-gun controllers (native FCV units).
    grip_raise.ready_frame = handler == HANDGUN_MOVE ? 4.f : 6.f;
    // A deep downward raise starts at the visible low grip. Near level and
    // above, let the equipped gun's own shoulder motion lift both wrists.
    grip_raise.machine_lift = handler == MACHINE_MOVE ? unit_weight(1.f + 2.f*sight_y) : -1.f;
    grip_raise.cross_body = 0.f;
    grip_raise.start_frame = -1.f;
}

// The TMP is carried across the body while the Chicago starts facing ahead.
// Measure that difference from the actual first pose. Following a changing
// azimuth while correcting elevation can make the wrists kick the other way.
static int machine_raise_target(const Point *muzzle, const Point *far, const Point *delta,
                                float reach, float t, int first, Point *goal)
{
    const Point *start = &grip_raise.initial_axis;
    float rx = far->x - muzzle->x, ry = far->y - muzzle->y, rz = far->z - muzzle->z;
    float current_flat = __builtin_sqrtf(rx*rx + rz*rz);
    float start_flat = __builtin_sqrtf(start->x*start->x + start->z*start->z);
    float target_flat = __builtin_sqrtf(delta->x*delta->x + delta->z*delta->z);
    if (!(current_flat > 1.f && start_flat > .001f && target_flat > .001f)) return 0;
    float nx = rx/current_flat, nz = rz/current_flat;
    float sx = start->x/start_flat, sz = start->z/start_flat;
    float tx = delta->x/target_flat, tz = delta->z/target_flat;
    if (first)
        grip_raise.cross_body = unit_weight(4.f*(1.f - sx*tx - sz*tz));
    float cross = grip_raise.cross_body, lift = grip_raise.machine_lift;
    float anchor = (1.f-lift)*(1.f-cross) + lift*cross;
    nx += anchor*(sx-nx);
    nz += anchor*(sz-nz);
    float norm = __builtin_sqrtf(nx*nx + nz*nz);
    if (!(norm > .001f)) return 0;

    // Delay the heading correction while a sideways grip comes forward.
    // Both curves finish at the first native beam, independent of frame rate.
    float eased = t*t*(3.f - 2.f*t);
    float delayed = t*t/(1.f-t+t*t);
    float azimuth = eased + lift*(delayed-eased);
    float elevation = eased + lift*(delayed-eased + cross*(t-delayed));
    float x = (1.f-azimuth)*nx/norm + azimuth*tx;
    float z = (1.f-azimuth)*nz/norm + azimuth*tz;
    float horizontal = __builtin_sqrtf(x*x + z*z);
    float raw_y = ry/__builtin_sqrtf(current_flat*current_flat + ry*ry);
    float target_y = delta->y/reach;
    // A native wrist can pass through level even when raising away from it.
    // Borrow only the part of that motion that approaches this sightline.
    raw_y = __builtin_fminf(__builtin_fmaxf(start->y, target_y),
                            __builtin_fmaxf(__builtin_fminf(start->y, target_y), raw_y));
    float y = start->y + lift*lift*(1.f-.5f*cross)*(raw_y-start->y);
    float flat = (1.f-elevation)*__builtin_sqrtf(__builtin_fmaxf(0.f, 1.f-y*y)) +
                 elevation*target_flat/reach;
    y += elevation*(target_y-y);
    float length = __builtin_sqrtf(flat*flat + y*y);
    if (!(horizontal > .001f && length > .001f)) return 0;
    float scale = reach/length;
    *goal = (Point){muzzle->x + scale*flat*x/horizontal, muzzle->y + scale*y,
                    muzzle->z + scale*flat*z/horizontal};
    return 1;
}

int crm_raise_grip_target(uintptr_t main, uintptr_t player, uintptr_t gun,
                             const uint8_t *pose, const Point *muzzle,
                             const Point *far, Point *goal)
{
    if (pose != (const uint8_t *)(main + AIM_POSE) || !same_raise(player, gun, pose) ||
        ready_gun(main, player) != gun || !grip_raise.serial ||
        *(const uint32_t *)(pose + 0x18) != 2 || *(const uint8_t *)(player + 0x116) > 1)
        return 0;
    float frame = *(const float *)(player + 0x2fc);
    if (!(frame >= 0.f && frame < 255.f))
        return 0;
    int first = grip_raise.start_frame < 0.f;
    if (first) {
        // A ready clip seen without the preceding draw already has its own aim.
        if (*(const uint8_t *)(player + 0x116) != 0 || frame >= grip_raise.ready_frame)
            return 0;
        Point ray = {far->x - muzzle->x, far->y - muzzle->y, far->z - muzzle->z};
        float length = __builtin_sqrtf(ray.x*ray.x + ray.y*ray.y + ray.z*ray.z);
        if (!(length > 10.f && length < 1.e6f))
            return 0;
        grip_raise.initial_axis = (Point){ray.x/length, ray.y/length, ray.z/length};
        grip_raise.start_frame = frame;
    }

    if (*(const uint8_t *)(player + 0x116) == 1 || frame >= grip_raise.ready_frame)
        return 1;
    float t = (frame - grip_raise.start_frame) / (grip_raise.ready_frame - grip_raise.start_frame);
    if (!(t >= 0.f && t < 1.f))
        return 0;
    Point delta = {goal->x - muzzle->x, goal->y - muzzle->y, goal->z - muzzle->z};
    float reach = __builtin_sqrtf(delta.x*delta.x + delta.y*delta.y + delta.z*delta.z);
    if (!(reach > 30.f && reach < 1.e6f))
        return 0;
    if (grip_raise.machine_lift >= 0.f)
        return machine_raise_target(muzzle, far, &delta, reach, t, first, goal);
    t *= t * (3.f - 2.f*t);
    // Mixing endpoints at equal distance makes the direction approach the
    // live target monotonically. At t=1 the original collision point is exact.
    const Point *start = &grip_raise.initial_axis;
    float dx = far->x - muzzle->x, dz = far->z - muzzle->z;
    float current_flat = __builtin_sqrtf(dx*dx + dz*dz);
    float goal_flat = __builtin_sqrtf(delta.x*delta.x + delta.z*delta.z);
    if (!(current_flat > 1.f && goal_flat > .001f))
        return 0;
    // The native arms may swing across Leon as he raises the gun. Allow
    // that horizontal arc instead of twisting the torso to hold its initial
    // azimuth. Elevation alone starts at the actual previously shown grip.
    float x = (1.f-t)*dx/current_flat + t*delta.x/goal_flat;
    float z = (1.f-t)*dz/current_flat + t*delta.z/goal_flat;
    float h = __builtin_sqrtf(x*x + z*z);
    if (!(h > .001f))
        return 0;
    float a = (1.f-t)*reach;
    float flat = (a*__builtin_sqrtf(start->x*start->x + start->z*start->z) + t*goal_flat)/h;
    goal->x = muzzle->x + flat*x;
    goal->y = muzzle->y + a*start->y + t*delta.y;
    goal->z = muzzle->z + flat*z;
    return 1;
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
    recover_hit_laser(main, gun, muzzle, endpoint);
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
