#include <stddef.h>
#include <stdint.h>

// cActionButton::ACT_WORK on Switch 1.0.2. The caller dispatches the original
// callback after checkButton succeeds, with the original actor and event arguments.
struct ActionWork {
    uintptr_t link;
    uintptr_t callback;
    const uint8_t *actor;
    uint8_t kind;
    uint8_t group;
    uint8_t type;
    uint8_t button;
};
_Static_assert(offsetof(struct ActionWork, button) == 0x1b, "Switch action layout");

enum {
    QTE_SCENE = 1u << 1,
    QTE_BOSS = 1u << 3,
    QTE_ATTACK = 0,
    ACT_STOOP = 19,
    ACT_JUMP = 26,
    ACT_GUARD = 37,
    ACT_NO_DISP = 48,
    ACT_FIRE = 65,
    EM_ID = 0x118,
};

struct Reaction {
    uint32_t callback;
    uint8_t kind;
    uint8_t category;
};

static const struct Reaction reactions[] = {
    // El Gigante registers the same dodge for his tree and other swings.
    {0x101760, ACT_GUARD, QTE_BOSS},
    {0x101c60, ACT_STOOP, QTE_BOSS},
    // Enemy attack windows. Actor ID distinguishes boss attacks from scene hazards.
    {0x111f80, ACT_GUARD, QTE_ATTACK},
    {0x111fc0, ACT_STOOP, QTE_ATTACK},
    {0x113550, ACT_GUARD, QTE_ATTACK},
    {0x1374b0, ACT_GUARD, QTE_ATTACK},
    {0x145c60, ACT_GUARD, QTE_ATTACK},
    {0x1460a0, ACT_GUARD, QTE_ATTACK},
    {0x146780, ACT_GUARD, QTE_ATTACK},
    {0x146d70, ACT_STOOP, QTE_ATTACK},
    {0x168b50, ACT_GUARD, QTE_ATTACK},
    {0x1690b0, ACT_GUARD, QTE_ATTACK},
    {0x169600, ACT_GUARD, QTE_ATTACK},
    {0x17c690, ACT_GUARD, QTE_ATTACK},
    {0x17d350, ACT_GUARD, QTE_ATTACK},
    {0x17dc30, ACT_GUARD, QTE_ATTACK},
    {0x18b5b0, ACT_GUARD, QTE_ATTACK},
    {0x19a480, ACT_GUARD, QTE_ATTACK},
    {0x19a650, ACT_GUARD, QTE_ATTACK},
    {0x19a6a0, ACT_GUARD, QTE_ATTACK},
    {0x1a5c40, ACT_GUARD, QTE_ATTACK},
    {0x1c8d40, ACT_GUARD, QTE_ATTACK},
    // Mendez's combat and barn intro use different native dispatch modes.
    {0x150a30, ACT_STOOP, QTE_BOSS},
    {0x1514e0, ACT_GUARD, QTE_BOSS},
    {0x3934d0, ACT_GUARD, QTE_BOSS},
    // Rock fall, chase, falling objects and the minecart leap.
    {0x1bcfa0, ACT_GUARD, QTE_SCENE},
    {0x1bd450, ACT_GUARD, QTE_SCENE},
    {0x2de670, ACT_GUARD, QTE_SCENE},
    {0x2deb10, ACT_GUARD, QTE_SCENE},
    {0x2e74c0, ACT_JUMP, QTE_SCENE},
    // Scripted reaction callbacks in room events.
    {0x3d1670, ACT_NO_DISP, QTE_SCENE},
    {0x3f2f70, ACT_GUARD, QTE_SCENE},
    {0x420260, ACT_NO_DISP, QTE_SCENE},
    {0x420280, ACT_NO_DISP, QTE_SCENE},
    {0x4202a0, ACT_NO_DISP, QTE_SCENE},
    {0x4202c0, ACT_NO_DISP, QTE_SCENE},
    {0x4202e0, ACT_NO_DISP, QTE_SCENE},
    {0x420300, ACT_NO_DISP, QTE_SCENE},
    {0x4320b0, ACT_GUARD, QTE_SCENE},
    {0x470070, ACT_GUARD, QTE_SCENE},
    {0x485360, ACT_FIRE, QTE_SCENE},
};

static unsigned attack_category(const uint8_t *actor)
{
    if (!actor)
        return 0;
    switch (actor[EM_ID]) {
    case 0x2b: case 0x2c: case 0x2f: case 0x30:
    case 0x32: case 0x33: case 0x34: case 0x35:
    case 0x37: case 0x38: case 0x39: case 0x3a:
        return QTE_BOSS;
    default:
        return QTE_SCENE;
    }
}

extern __attribute__((visibility("hidden"))) uint32_t crm_settings_word;

int crm_qte_check_button(void *actions, const struct ActionWork *work, uintptr_t main)
{
    typedef int (*CheckButton)(void *, const struct ActionWork *);
    int native = ((CheckButton)(main + 0x6c10))(actions, work);
    const unsigned flags = crm_settings_word;
    if (native || !(flags & (QTE_SCENE | QTE_BOSS)))
        return native;

    switch (work->button) {
    case 3: case 4: case 17: case 18:
        break;
    default:
        return native;
    }
    const uintptr_t callback = work->callback - main;
    for (size_t i = 0; i < sizeof reactions / sizeof reactions[0]; ++i) {
        const struct Reaction *r = &reactions[i];
        if (callback == r->callback && work->kind == r->kind) {
            unsigned category = r->category ? r->category : attack_category(work->actor);
            return (flags & category) != 0;
        }
    }
    return native;
}
