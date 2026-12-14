#include "campaign.h"
#include "custom_buttons.h"
#include "locomotion.h"
#include "quick_equip.h"
#include "quick_slots.h"

enum {
    GAME_PTR = 0xb1ae08, PLAYER_PTR = 0x113b398,
    ITEM_MANAGER = 0x124d918, SUBSCREEN = 0x1270f70,
    FIND_PIECE = 0x3562a0, ITEM_INFO = 0x2970d0, ARM = 0x294600,
    WEAPON_CHANGE = 0x4af630, SYSTEM_SOUND = 0x261c20,
    PAD = 15, R_SHOULDER = 0x20, L3 = 0x8000, R3 = 0x4000
};

static unsigned previous_pad, previous_field_buttons, was_filtered;
static uintptr_t pending_player, cycle_player;
static enum CrmCampaign pending_campaign, cycle_campaign;
static uint32_t pending_frame;
/* Physical directions are always nonzero single bits. Zero means no request. */
static unsigned pending_direction, last_direction;
static unsigned r_down, r_consumed, pending_turn;
/* Consumed by the field action selector, after native event and menu priorities. */
__attribute__((visibility("hidden"))) uintptr_t crm_field_turn_owner;
static uintptr_t equip_stack;
static unsigned short_polls;
/* The stock loader can yield to other game tasks. Only use prefetched data
 * while the field shortcut is on this task's stack. */
int crm_quick_loading_here(void)
{
    uintptr_t stack = (uintptr_t)__builtin_frame_address(0);
    return equip_stack >= stack && equip_stack - stack < 0x4000;
}

/* The synchronous loader sleeps for 1 ms after every step, including steps
 * already marked runnable. Its own nested-job loop at 8b464 immediately
 * advances those jobs (bit 5). Keep the native I/O pump and completion checks.
 * A pending read still yields to the worker, with the full wait on retries. */
void crm_quick_io_sleep(uint64_t ns, const uint32_t *job, uintptr_t main)
{
    if (ns == 1000000 && crm_quick_loading_here()) {
        if (*job & 0x20) {
            short_polls = 0;
            return;
        }
        if (short_polls++ % 4 != 3)
            ns = 100000;
    }
    ((void (*)(uint64_t))(main + 0x653ec0))(ns);
}

static struct {
    uintptr_t player;
    unsigned id, slot;
    uint16_t icons[8];
    enum CrmCampaign campaign;
    uint32_t frame;
    uint16_t room;
    float age;
} notice;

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

/* *scripted reports a valid play frame that only fails on the player's action
 * state, e.g. pushing furniture. Menus, events, the shop and QTEs never set it. */
static enum CrmCampaign field_campaign_ex(uintptr_t main, uintptr_t player, int allow_kick,
                                          int *scripted)
{
    if (scripted) *scripted = 0;
    const uint8_t *game = (const uint8_t *)ptr_at(main + GAME_PTR);
    enum CrmCampaign campaign = crm_campaign(game);
    if (!campaign || !player || ptr_at(main + PLAYER_PTR) != player ||
        game[0x28] != 3 || *(const int16_t *)(game + 0x5028) <= 0 ||
        (*(const uint32_t *)(game + 0x1a8) & 0xd2000000u) ||
        (*(const uint32_t *)(player + 0x544) & 2) ||
        *(const uint32_t *)(main + SUBSCREEN + 0x2c) ||
        (*(const uint8_t *)(main + SUBSCREEN + 0x30) & 2))
        return CRM_CAMPAIGN_OTHER;
    /* The merchant sets STA_INTO_SHOP (status[2] bit 18) on contact. It
       can outlive the shop. The native stop, subscreen and event states
       above/below own menu input, including on a repeat visit. */
    const uint32_t *status = (const uint32_t *)(game + 0x5090);
    const uint8_t *action = (const uint8_t *)(player + 0x114);
    int kick = allow_kick && action[0] == 4 && crm_player_kick_callback(main);
    if ((status[0] & 0x14141000u) || (status[1] & 0x1064a002u) ||
        (status[2] & (kick ? 0x04008000u : 0x44008000u)))
        return CRM_CAMPAIGN_OTHER;
    /* Ordinary movement, firearm stance or knife stance. Scripted player
       actions keep native direction input, e.g. a crank or a directional QTE. */
    if (!kick && (action[0] || (action[1] > 6 && action[1] != 11))) {
        if (scripted) *scripted = 1;
        return CRM_CAMPAIGN_OTHER;
    }
    return campaign;
}

static enum CrmCampaign field_campaign(uintptr_t main, uintptr_t player, int allow_kick)
{
    return field_campaign_ex(main, player, allow_kick, 0);
}

__attribute__((visibility("hidden"))) unsigned crm_action_field;

/* PadRead has assembled both digital and trigger inputs here. Remap once,
 * before the native code derives aim, button edges, repeats and shortcuts. */
/* Retail Y (0x400) alone yields check, context action and confirm in all
 * three native control types. Scripted player actions use it for the
 * interaction key, so a press started in the field can continue there. */
enum { NATIVE_INTERACT = 0x400 };

void crm_custom_pad(uintptr_t main, uint32_t *joy)
{
    static unsigned last_physical, last_mask, last_interact, blocked;
    unsigned physical = joy[0x14 / 4];
    int scripted;
    crm_action_field = field_campaign_ex(main, ptr_at(main + PLAYER_PTR), 1, &scripted) != 0;
    if (!crm_action_field && crm_capture_button(main, physical)) {
        joy[0x14 / 4] = 0;
        joy[0] = joy[1] = joy[2] = 0;
        last_physical = last_mask = last_interact = blocked = 0;
        return;
    }
    unsigned key = crm_button_masks[crm_button_bindings[CRM_INTERACT]];
    unsigned interact = crm_action_field || scripted ? key : 0;
    unsigned mask = crm_action_field ? crm_buttons_changed :
                    scripted && key != NATIVE_INTERACT ? key | NATIVE_INTERACT : 0;
    /* A held key is blocked when its meaning changes. The interaction key
     * keeps its meaning between the field and a scripted action (push, climb). */
    unsigned carried = interact == last_interact ? interact : 0;
    blocked |= last_physical & (last_mask ^ mask) & ~carried;
    blocked &= physical;
    last_physical = physical;
    last_mask = mask;
    last_interact = interact;
    physical &= ~blocked;
    unsigned mapped = physical & ~mask;
    if (crm_action_field) {
        for (unsigned i = 0; mask && i < CRM_BUTTON_COUNT; ++i)
            if (physical & crm_button_masks[crm_button_bindings[i]])
                mapped |= crm_button_masks[i];
    } else if (physical & interact & mask) {
        mapped |= NATIVE_INTERACT;
    }
    joy[0x14 / 4] = mapped;
    /* The native weapon/axis mapper can also read the analog trigger bytes. */
    if ((mask | blocked) & 0x80) ((uint8_t *)joy)[0xa] = (mapped & 0x80) ? 255 : 0;
    if ((mask | blocked) & 0x10) ((uint8_t *)joy)[0xb] = (mapped & 0x10) ? 255 : 0;
}

static int walking_back(uintptr_t main, const uint32_t *joy)
{
    /* The movement hook uses this physical sample before the game reduces
     * it to a small integer. A light backward walk can read -15 in joy[1]. */
    int x = (int32_t)joy[0], y = (int32_t)joy[1];
    int deadzone = 30;
    if (*(const uint32_t *)(main + 0xb2cc28)) {
        const int32_t *axes = (const int32_t *)(main + 0xb2cc20);
        x = axes[0];
        y = axes[1];
        deadzone = 5898;  /* same 18% radial deadzone as omni_normalize */
    }
    return y >= -32768 && y < 0 && x >= y && x <= -y &&
           (int64_t)x*x + (int64_t)y*y > deadzone*deadzone;
}

/* Read the shoulder before the native layout maps it to aim or partner call.
 * Swallow only the press used for this turn, through its matching release. */
static int back_and_r(uintptr_t main, uintptr_t player, enum CrmCampaign campaign, uint32_t *joy)
{
    unsigned down = joy[0x14 / 4] & R_SHOULDER;
    int turn = down && !r_down && campaign && *(const uint8_t *)(player + 0x115) <= 2 &&
               *(const uint8_t *)(main + 0x113176c) == 10 &&
               !(*(const uint64_t *)(main + 0x124ec50) & 0x850u) &&
               !crm_field_sprinting(main, (const uint8_t *)player) && walking_back(main, joy);
    if (turn)
        r_consumed = 1;
    if (r_consumed)
        for (unsigned i = 0x10 / 4; i <= 0x24 / 4; ++i)
            joy[i] &= ~R_SHOULDER;
    r_down = down;
    if (!down)
        r_consumed = 0;
    return turn;
}

void crm_quick_pad(uintptr_t main, uint32_t *joy, uintptr_t pad_caller)
{
    unsigned buttons = joy[0x14 / 4];
    unsigned held = buttons & PAD;
    unsigned previous = previous_pad;
    previous_pad = held;
    uintptr_t player = ptr_at(main + PLAYER_PTR);
    int field_poll = pad_caller == main + 0x2a1e6c;
    enum CrmCampaign campaign = field_campaign(main, player, 0);
    if ((!field_poll || !crm_has_weapon_controls(campaign)) && was_filtered) {
        /* Restore the native edges on the first poll after filtering the JOY buffer. */
        joy[0x10 / 4] = (joy[0x10 / 4] & ~PAD) | previous;
        joy[0x18 / 4] = (joy[0x18 / 4] & ~PAD) | (held & ~previous);
        joy[0x1c / 4] = (joy[0x1c / 4] & ~PAD) | (previous & ~held);
        joy[0x20 / 4] &= ~(held & previous);
        joy[0x24 / 4] &= ~(held & previous);
        was_filtered = 0;
    }
    if (!field_poll) {
        /* The I/O wait loop (8b08c) polls the same pad before or after the
         * normal poll, including while the field remains playable. It owns
         * its raw buttons, but it cannot consume a field edge or request. */
        if (!campaign) {
            previous_field_buttons = buttons;
            crm_sample_field_run(0, 0);
            r_down = joy[0x14 / 4] & R_SHOULDER;
            r_consumed = 0;
            crm_field_turn_owner = pending_direction = pending_turn = 0;
        }
        return;
    }
    unsigned pressed = held & ~previous_field_buttons;
    crm_sample_field_run(campaign ? joy : 0, buttons & ~previous_field_buttons & L3);
    previous_field_buttons = buttons;
    crm_field_turn_owner = 0;
    pending_direction = 0;
    pending_turn = back_and_r(main, player, campaign, joy);
    if (pending_turn || (crm_has_weapon_controls(campaign) && one_bit(held) && pressed == held &&
                         *(const uint8_t *)(player + 0x115) <= 5)) {
        pending_direction = pending_turn ? 0 : held;
        pending_player = player;
        pending_campaign = campaign;
        uintptr_t game = ptr_at(main + GAME_PTR);
        /* 2a1e9c increments this counter between PadRead and TaskScheduler. */
        pending_frame = *(const uint32_t *)(game + 0x5380) + 1u;
    }
    if (!crm_has_weapon_controls(campaign)) {
        /* Returning to another campaign/player or leaving the case restarts on slot one. */
        if (!player || *(const uint32_t *)(main + SUBSCREEN + 0x2c))
            last_direction = 0;
        return;
    }
    was_filtered = 1;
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

int crm_shortcut_can_bind(uintptr_t main, uintptr_t selected)
{
    const void *game = (const void *)ptr_at(main + GAME_PTR);
    return crm_has_weapon_controls(crm_campaign(game)) && selected && find_item(main + ITEM_MANAGER, 0, selected) &&
        weapon_or_grenade(main, *(const uint16_t *)selected);
}

int crm_shortcut_bind_record(uintptr_t main, uintptr_t selected, unsigned slot)
{
    enum CrmCampaign campaign = crm_campaign((const void *)ptr_at(main + GAME_PTR));
    if (!campaign || slot >= 8 || !crm_shortcut_can_bind(main, selected) ||
        !crm_shortcut_set(main, campaign - 1, slot, *(const uint16_t *)selected))
        return 0;
    last_direction = 0;
    ((void (*)(int, int, void *, int, int, void *))(main + SYSTEM_SOUND))(0, 10, 0, 0, 0, 0);
    return 1;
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
    uintptr_t piece = ((uintptr_t (*)(uintptr_t, uintptr_t))(main + FIND_PIECE))(puzzle, board);
    uintptr_t selected = piece ? ptr_at(piece + 0x30) : 0;
    crm_shortcut_bind_record(main, selected, slot_for(direction) + (modifier == R3));
    return 1;
}

void crm_quick_field(uintptr_t main, uintptr_t player)
{
    unsigned direction = pending_direction;
    unsigned turn = pending_turn;
    pending_direction = pending_turn = 0;
    if ((!direction && !turn) || player != pending_player)
        return;
    enum CrmCampaign campaign = field_campaign(main, player, 0);
    if (!campaign || campaign != pending_campaign || *(const uint8_t *)(player + 0x115) > 5)
        return;
    uintptr_t game = ptr_at(main + GAME_PTR);
    if (*(const uint32_t *)(game + 0x5380) != pending_frame)
        return;
    if (turn) {
        /* Request the native turn state for this actor and this poll only. */
        uintptr_t keys = ptr_at(main + 0xb25da8);
        if (keys && *(const uint8_t *)(player + 0x115) <= 2 &&
            !(*(const uint64_t *)(keys + 0x18) & 0x850u)) {
            crm_field_turn_owner = player;
            crm_begin_walk_turn(main, (const uint8_t *)player, (const uint8_t *)game);
        }
        return;
    }
    uintptr_t manager = main + ITEM_MANAGER;
    uintptr_t equipped = ptr_at(manager + 0x10);
    unsigned slot = slot_for(direction);
    uint16_t bindings[CRM_SHORTCUT_SLOTS];
    crm_shortcut_profile(main, campaign - 1, bindings);
    const uint16_t *ids = bindings + slot;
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
            short_polls = 0;
            equip_stack = (uintptr_t)__builtin_frame_address(0);
            ((void (*)(void))(main + WEAPON_CHANGE))();
            equip_stack = 0;
        }
        cycle_campaign = campaign;
        cycle_player = player;
        last_direction = direction;
        notice.player = player;
        notice.campaign = campaign;
        notice.room = *(const uint16_t *)(game + 0x5020);
        notice.frame = pending_frame;
        notice.age = 0.f;
        notice.id = id;
        notice.slot = slot + (first ^ i);
        crm_shortcut_owned_icons(main, campaign - 1, notice.icons);
        break;
    }
}

/* Use the equipment manager's own attachment resolution without changing
 * the equipped record. Unavailable bindings have the same empty appearance
 * as unassigned slots and are skipped by the native equip path above. */
void crm_shortcut_owned_icons(uintptr_t main, unsigned profile, uint16_t ids[8])
{
    uintptr_t manager = main + ITEM_MANAGER;
    uint16_t bindings[CRM_SHORTCUT_SLOTS];
    crm_shortcut_profile(main, profile, bindings);
    for (unsigned n = 0; n < CRM_SHORTCUT_SLOTS; ++n)
        ids[n] = CRM_SHORTCUT_EMPTY;

    const uint8_t *item = (const uint8_t *)ptr_at(manager + 0x20);
    int count = *(const int *)(manager + 0x30);
    unsigned owner = *(const uint8_t *)(manager + 0x1b);
    if (!item || owner == 1)
        return;
    for (int i = 0; i < count; ++i, item += 14) {
        if (!(item[4] & 1) || item[5] != owner || !item[13] || !*(const uint16_t *)(item + 2))
            continue;
        unsigned id = *(const uint16_t *)item;
        if (id > 0x10f)
            continue;
        unsigned resolved = CRM_SHORTCUT_EMPTY;
        for (unsigned n = 0; n < CRM_SHORTCUT_SLOTS; ++n) {
            if (bindings[n] != id || ids[n] != CRM_SHORTCUT_EMPTY)
                continue;
            if (resolved == CRM_SHORTCUT_EMPTY)
                resolved = ((unsigned (*)(uintptr_t, const uint8_t *))(main + 0x298b40))(manager, item);
            ids[n] = (uint16_t)resolved;
        }
    }
}

extern void crm_case_assignment_draw(uintptr_t main);

/* Keep the first D-pad press off the archive read and texture request paths.
 * This is only a preload list. Equip and display still resolve the live bag. */
static void warm_field_icons(uintptr_t main)
{
    static uintptr_t owner;
    static uint32_t room,frame,refresh;
    static enum CrmCampaign profile;
    static uint16_t ids[8];
    static unsigned next, pending;
    uintptr_t player=ptr_at(main+PLAYER_PTR);
    enum CrmCampaign campaign=field_campaign(main,player,0);
    if(!crm_has_weapon_controls(campaign)) {
        owner=0;
        return;
    }
    uintptr_t game=ptr_at(main+GAME_PTR);
    uint32_t current=*(const uint32_t *)(game+0x5380);
    uint32_t area=*(const uint32_t *)(game+0x5020);
    if(owner!=player || profile!=campaign || room!=area || current-refresh>=120) {
        crm_shortcut_owned_icons(main,campaign-1,ids);
        pending = 0;
        for (unsigned i = 0; i < CRM_SHORTCUT_SLOTS; ++i)
            if (ids[i] != CRM_SHORTCUT_EMPTY)
                pending |= 1u << i;
        owner=player;
        profile=campaign;
        room=area;
        refresh=current;
    } else if(frame==current) {
        return;
    }
    frame=current;
    crm_shortcut_asset_tick(main);
    if (!pending)
        return;
    crm_stock_frame();
    for(unsigned i=0;i<8;i++) {
        unsigned slot=next++ & 7;
        if (pending & (1u << slot)) {
            if (crm_stock_model_warm(main, ids[slot], slot))
                pending &= ~(1u << slot);
            break;
        }
    }
}

void crm_quick_notice_draw(uintptr_t main)
{
    crm_case_assignment_draw(main);
    if (!notice.player) {
        warm_field_icons(main);
        return;
    }
    uintptr_t game = ptr_at(main + GAME_PTR);
    uintptr_t armed = ptr_at(main + ITEM_MANAGER + 0x10);
    if (field_campaign(main, notice.player, 0) != notice.campaign || !armed ||
        *(const uint16_t *)armed != notice.id ||
        *(const uint16_t *)(game + 0x5020) != notice.room) {
        notice.player = 0;
        return;
    }
    uint32_t frame = *(const uint32_t *)(game + 0x5380);
    if (frame != notice.frame) {
        float dt = *(const float *)(game + 0xa4);
        notice.age += dt > 0.f && dt <= 3.f ? dt : 1.f;
        notice.frame = frame;
    }
    if (notice.age >= 48.f) {
        notice.player = 0;
        return;
    }
    /* Critical/merchant prompts and cutscenes have render priority. */
    if (((const uint8_t *)game)[0x86ff])
        return;
    const unsigned alpha = notice.age <= 36.f ? 255u : (unsigned)((48.f - notice.age) * 21.25f);
    /* Widescreen gameplay crops the top 48 units of the 512x384 HUD. */
    crm_shortcut_icons(main, notice.icons, notice.slot, 89, 115, alpha, 1.f);
}
