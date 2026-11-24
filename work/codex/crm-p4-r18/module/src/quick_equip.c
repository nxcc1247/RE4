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

static struct {
    uintptr_t player;
    unsigned id, slot, occupied;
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
        notice.player = player;
        notice.campaign = campaign;
        notice.room = *(const uint16_t *)(game + 0x5020);
        notice.frame = pending_frame;
        notice.age = 0.f;
        notice.id = id;
        notice.slot = slot + (first ^ i);
        notice.occupied = 0;
        for (unsigned n = 0; n < 8; ++n) {
            unsigned bound = crm_shortcut_get(main, campaign - 1, n);
            if (bound <= 0x10f && find_item(manager, bound, 0))
                notice.occupied |= 1u << n;
        }
        break;
    }
}

/* Private MessageWork and native buffered glyph records. Only the original
 * draw call shares the scene's MessageControl; no gameplay message slot or
 * input state is borrowed for a shortcut. */
typedef struct {
    uint8_t pad00[0x18];
    float scale_x, scale_y;
    uint8_t pad20[2];
    uint16_t item;
    uint8_t pad24[4];
    const void *font;
    int16_t x, y;
    uint8_t pad34[0x54];
    uint32_t color;
    uint8_t pad8c[0x1c];
    const uint16_t *script;
    uint8_t padb0[0x38];
    void *begin, *end;
    uint8_t padf8[0x48];
} NoticeText;

typedef struct {
    int16_t x, y;
    uint16_t glyph;
    uint8_t width, height;
    uint32_t color;
    uint8_t pad[0x14];
} NoticeGlyph;

_Static_assert(sizeof(NoticeText) == 0x140 && sizeof(NoticeGlyph) == 0x20, "Switch font records");

void crm_quick_notice_draw(uintptr_t main)
{
    if (!notice.player)
        return;
    uintptr_t game = ptr_at(main + GAME_PTR);
    uintptr_t armed = ptr_at(main + ITEM_MANAGER + 0x10);
    if (field_campaign(main, notice.player) != notice.campaign || !armed ||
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
    if (((const uint8_t *)game)[0x86ff] || !(ptr_at(main+0x124ffb0+0x20)))
        return;
    const uint8_t *font = (const uint8_t *)(main + 0x124fab0);
    if (!(font[0] & 1u) || !font[0xfc] || !font[0xfd] || !ptr_at((uintptr_t)font + 0xf0))
        return;

    static const uint16_t item_name_code = 0x10;
    NoticeText text = {0};
    text.item = (uint16_t)notice.id;
    text.script = &item_name_code;
    text.font = font;
    /* The same command the retail pickup message uses. It selects the
     * active language's item bank, including the game's special aliases. */
    ((int (*)(NoticeText *))(main + 0x2b1bf0))(&text);
    const uint16_t *name = text.script;
    if (!name || *name != 0)
        return;
    ++name;
    unsigned count = 0;
    while (count < 64 && name[count] >= 0x80)
        ++count;
    if (!count)
        return;

    NoticeGlyph glyphs[2 * (8 + 64)];
    text.begin = text.end = glyphs;
    typedef void (*Emit)(NoticeText *, unsigned, const void *);
    Emit emit = (Emit)(main + 0x2b2180);
    /* The Switch field view crops the top of the 512 x 448 message plane.
     * Keep the entire compass below that edge even at the largest slot size. */
    enum { NAME_X = 123, RIGHT_MARGIN = 490 };
    static const int8_t key_x[4] = {0, 29, 0, -29}, key_y[4] = {-19, 0, 19, 0};
    const unsigned alpha = notice.age <= 36.f ? 255u : (unsigned)((48.f - notice.age) * 21.25f);
    for (unsigned n = 0; n < 8; ++n) {
        int active = n == notice.slot;
        text.x = (int16_t)(54 + key_x[n/2] + 16 * (int)(n%2));
        text.y = (int16_t)(91 + key_y[n/2] - active);
        text.scale_x = (active ? 20.f : 16.f) / font[0xfc];
        text.scale_y = (active ? 22.f : 18.f) / font[0xfd];
        text.color = active ? 0xffdd88ffu :
                     (notice.occupied & (1u << n)) ? 0xffffffffu : 0xb7b7b7a0u;
        emit(&text, 4u + n%2, font); /* Native numerals 1 and 2. */
    }
    text.x = NAME_X;
    text.y = 91;
    text.scale_x = 16.f / font[0xfc];
    text.scale_y = 18.f / font[0xfd];
    text.color = 0xfffff4ffu;
    for (unsigned i = 0; i < count; ++i) {
        if (name[i] == 0x80)
            text.x += 6;
        else
            emit(&text, name[i] - 0x80u, font);
    }
    unsigned total = (unsigned)((NoticeGlyph *)text.end - glyphs);
    float fit = text.x > RIGHT_MARGIN ? (float)(RIGHT_MARGIN - NAME_X) / (text.x - NAME_X) : 1.f;
    /* Paint a shadow under the same glyphs for contrast against daylight. */
    for (unsigned i = 0; i < total; ++i) {
        NoticeGlyph *g = &glyphs[i], *front = &glyphs[total+i];
        if (i >= 8) {
            g->x = (int16_t)(NAME_X + (g->x - NAME_X) * fit);
            g->width = (uint8_t)(g->width * fit);
        }
        *front = *g;
        unsigned a = (g->color & 255u) * alpha / 255u;
        front->color = (g->color & 0xffffff00u) | a;
        ++g->x;
        ++g->y;
        g->color = a * 3 / 4;
    }
    text.end = glyphs + 2*total;
    ((void (*)(NoticeText *))(main + 0x2b14b0))(&text);
}
