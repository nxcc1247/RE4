#include "campaign.h"
#include "quick_equip.h"
#include "quick_slots.h"

enum {
    GAME_PTR = 0xb1ae08, PLAYER_PTR = 0x113b398,
    ITEM_MANAGER = 0x124d918, SUBSCREEN = 0x1270f70,
    FIND_PIECE = 0x3562a0, ITEM_INFO = 0x2970d0, ARM = 0x294600,
    WEAPON_CHANGE = 0x4af630, SYSTEM_SOUND = 0x261c20,
    PAD = 15, L3 = 0x8000, R3 = 0x4000
};

static unsigned previous_pad, was_filtered;
static uintptr_t pending_player, cycle_player;
static enum CrmCampaign pending_campaign, cycle_campaign;
static uint32_t pending_frame;
/* Physical directions are always nonzero single bits. Zero means no request. */
static unsigned pending_direction, last_direction;

static uintptr_t ptr_at(uintptr_t address)
{
    return *(const uintptr_t *)address;
}

static unsigned slot_for(unsigned direction)
{
    switch (direction) {
    case 8: return 0; /* Up */
    case 2: return 2; /* Right */
    case 4: return 4; /* Down */
    default: return 6; /* Left */
    }
}

static int one_bit(unsigned value)
{
    return value && !(value & (value - 1));
}

static enum CrmCampaign field_campaign(uintptr_t main, uintptr_t player)
{
    const uint8_t *game = (const uint8_t *)ptr_at(main + GAME_PTR);
    enum CrmCampaign campaign = crm_campaign(game);
    if (!campaign || !player || ptr_at(main + PLAYER_PTR) != player ||
        game[0x28] != 3 || *(const int16_t *)(game + 0x5028) <= 0 ||
        (*(const uint32_t *)(game + 0x1a8) & 0xd2000000u) ||
        (*(const uint32_t *)(player + 0x544) & 2) ||
        *(const uint32_t *)(main + SUBSCREEN + 0x2c) ||
        (*(const uint8_t *)(main + SUBSCREEN + 0x30) & 2))
        return CRM_CAMPAIGN_OTHER;
    /* Movies/events, case, suspension/grab/vehicle, merchant and title. */
    const uint32_t *status = (const uint32_t *)(game + 0x5090);
    if ((status[0] & 0x14141000u) || (status[1] & 0x1064a002u) ||
        (status[2] & 0x44048000u))
        return CRM_CAMPAIGN_OTHER;
    const uint8_t *action = (const uint8_t *)(player + 0x114);
    /* Ordinary movement, firearm stance or knife stance. Scripted player
       actions keep native direction input, e.g. a crank or a directional QTE. */
    if (action[0] || (action[1] > 6 && action[1] != 11))
        return CRM_CAMPAIGN_OTHER;
    return campaign;
}

void crm_quick_pad(uintptr_t main, uint32_t *joy, uintptr_t pad_caller)
{
    unsigned held = joy[0x14 / 4] & PAD;
    unsigned previous = previous_pad;
    unsigned pressed = held & ~previous;
    previous_pad = held;
    pending_direction = 0;
    uintptr_t player = ptr_at(main + PLAYER_PTR);
    /* PadRead also runs in the disc/I/O wait loop at 8b088. Its navigation
       belongs to that display even if G still describes a playable room. */
    enum CrmCampaign campaign = pad_caller == main + 0x2a1e6c
        ? field_campaign(main, player) : CRM_CAMPAIGN_OTHER;
    if (!campaign) {
        /* The discarded previous field sample must not become a fresh menu press. */
        if (was_filtered) {
            joy[0x10 / 4] = (joy[0x10 / 4] & ~PAD) | previous;
            joy[0x18 / 4] = (joy[0x18 / 4] & ~PAD) | pressed;
            joy[0x1c / 4] = (joy[0x1c / 4] & ~PAD) | (previous & ~held);
            joy[0x20 / 4] &= ~(held & previous);
            joy[0x24 / 4] &= ~(held & previous);
        }
        was_filtered = 0;
        /* Returning to another campaign/player or leaving the case restarts on slot one. */
        if (!player || *(const uint32_t *)(main + SUBSCREEN + 0x2c))
            last_direction = 0;
        return;
    }
    was_filtered = 1;
    if (one_bit(held) && pressed == held && *(const uint8_t *)(player + 0x115) <= 5) {
        pending_direction = held;
        pending_player = player;
        pending_campaign = campaign;
        uintptr_t game = ptr_at(main + GAME_PTR);
        /* 2a1e9c increments this counter between PadRead and TaskScheduler. */
        pending_frame = *(const uint32_t *)(game + 0x5380) + 1u;
    }
    /* Current/old/edges/repeats. Analog direction bits 16..23 stay available,
       as do the stick axes in JOY+0..9. The native mapper next reads JOY+14. */
    for (unsigned i = 0x10 / 4; i <= 0x24 / 4; ++i)
        joy[i] &= ~PAD;
}

static int weapon_or_grenade(uintptr_t main, unsigned id)
{
    if (id > 0x10f)
        return 0;
    uint8_t info[6] = {0};
    ((void (*)(unsigned, void *))(main + ITEM_INFO))(id, info);
    return info[2] == 1 || info[2] == 3;
}

/* A binding holds the base item ID. The native equip call applies accessories
   and upgrades to the actual inventory record. */
static uintptr_t find_item(uintptr_t manager, unsigned id, uintptr_t selected)
{
    uintptr_t record = ptr_at(manager + 0x20);
    int count = *(const int *)(manager + 0x30);
    uint8_t owner = *(const uint8_t *)(manager + 0x1b);
    if (!record || owner == 1)
        return 0;
    for (int i = 0; i < count; ++i, record += 14) {
        const uint8_t *item = (const uint8_t *)record;
        if ((selected && selected != record) || !(item[4] & 1) ||
            item[5] != owner || !item[13] || !*(const uint16_t *)(record + 2))
            continue;
        if (selected || *(const uint16_t *)record == id)
            return record;
    }
    return 0;
}

int crm_quick_bind(uintptr_t main, uintptr_t puzzle, uintptr_t board,
                   unsigned held, unsigned press)
{
    unsigned modifier = held & (L3 | R3);
    unsigned direction = held & PAD;
    if (!modifier || !direction)
        return 0;
    if (!one_bit(modifier) || !one_bit(direction) || (press & PAD) != direction ||
        !puzzle || !board || board != ptr_at(puzzle) ||
        board != ptr_at(puzzle + 0x58) || ptr_at(puzzle + 0x20) || ptr_at(puzzle + 0x28))
        return 1;
    enum CrmCampaign campaign = crm_campaign((const void *)ptr_at(main + GAME_PTR));
    if (!campaign)
        return 1;
    uintptr_t piece = ((uintptr_t (*)(uintptr_t, uintptr_t))(main + FIND_PIECE))(puzzle, board);
    uintptr_t selected = piece ? ptr_at(piece + 0x30) : 0;
    if (!selected || !find_item(main + ITEM_MANAGER, 0, selected))
        return 1;
    unsigned id = *(const uint16_t *)selected;
    unsigned slot = slot_for(direction) + (modifier == R3);
    if (weapon_or_grenade(main, id) && crm_shortcut_set(main, campaign - 1, slot, id)) {
        last_direction = 0;
        ((void (*)(int, int, void *, int, int, void *))(main + SYSTEM_SOUND))(0, 10, 0, 0, 0, 0);
    }
    return 1;
}

void crm_quick_field(uintptr_t main, uintptr_t player)
{
    unsigned direction = pending_direction;
    pending_direction = 0;
    if (!direction || player != pending_player)
        return;
    enum CrmCampaign campaign = field_campaign(main, player);
    if (!campaign || campaign != pending_campaign || *(const uint8_t *)(player + 0x115) > 5)
        return;
    uintptr_t game = ptr_at(main + GAME_PTR);
    if (*(const uint32_t *)(game + 0x5380) != pending_frame)
        return;
    uintptr_t manager = main + ITEM_MANAGER;
    uintptr_t equipped = ptr_at(manager + 0x10);
    unsigned slot = slot_for(direction);
    unsigned ids[2];
    ids[0] = crm_shortcut_get(main, campaign - 1, slot);
    ids[1] = crm_shortcut_get(main, campaign - 1, slot + 1);
    unsigned first = cycle_player == player && cycle_campaign == campaign &&
        last_direction == direction && equipped && *(const uint16_t *)equipped == ids[0];
    for (unsigned i = 0; i < 2; ++i) {
        unsigned id = ids[first ^ i];
        if (!weapon_or_grenade(main, id))
            continue;
        uintptr_t item = find_item(manager, id, 0);
        if (!item)
            continue;
        if (!equipped || *(const uint16_t *)equipped != id) {
            if (!((int (*)(uintptr_t, uintptr_t))(main + ARM))(manager, item))
                continue;
            ((void (*)(void))(main + WEAPON_CHANGE))();
        }
        cycle_campaign = campaign;
        cycle_player = player;
        last_direction = direction;
        break;
    }
}
