#include <stdint.h>
#include "campaign.h"
#include "quick_equip.h"
#include "quick_slots.h"
#include "case_font.h"

enum { SHORTCUT_ROW = 1, WEAPON_LIST = 0, FOUR_ROW_LIST = 1 };
#define CONFIRM (UINT64_C(1) << 31)
#define CANCEL ((UINT64_C(1) << 30) | (UINT64_C(1) << 45))

static struct {
    uintptr_t action, menu, record, game;
    uint32_t frame, saved_frame;
    uint8_t selecting, slot, last_direction, profile, saved, visible, save_failed;
} choice;

static uintptr_t ptr(uintptr_t address)
{
    return *(const uintptr_t *)address;
}

void crm_case_assignment_reset(void)
{
    choice.action = 0;
}

static uintptr_t selected_record(uintptr_t menu, uintptr_t main)
{
    uintptr_t puzzle = ptr(menu + 0x338);
    uintptr_t piece = ptr(main + 0x1272168);
    if (!puzzle || !piece || (*(uint8_t *)(menu + 0x2c) & 4) ||
        ptr(puzzle) != ptr(puzzle + 0x58) || ptr(puzzle + 0x20) || ptr(puzzle + 0x28))
        return 0;
    return ptr(piece + 0x30);
}

/* Retail's four-row ITA already contains Equip, a second command, Examine
 * and Discard. Its background, borders and both left/right layouts also
 * include that extra row. Only the texture lettering of row 1 is replaced. */
int crm_case_assignment_build(unsigned kind, uint8_t **units, int8_t *count,
                              int mirrored, uintptr_t menu, uintptr_t main)
{
    typedef void (*build_fn)(unsigned, uint8_t **, int8_t *, int);
    build_fn build = (build_fn)(main + 0x4cefe0);
    crm_case_assignment_reset();
    uintptr_t game = ptr(main + 0xb1ae08);
    enum CrmCampaign campaign = crm_campaign((const void *)game);
    uintptr_t record = kind == WEAPON_LIST ? selected_record(menu, main) : 0;
    if (!campaign || !crm_shortcut_can_bind(main, record)) {
        build(kind, units, count, mirrored);
        return 0;
    }

    build(FOUR_ROW_LIST, units, count, mirrored);
    if (*count != 4) {
        build(kind, units, count, mirrored);
        return 0;
    }
    // Six frame units, followed by the focused/dim pair for each command.
    // Validate the full template before replacing the retail reveal loop.
    const unsigned group = mirrored ? 0x1d : 0x1c;
    for (unsigned i = 0; i < 14; ++i) {
        if (!units[i] || units[i][2] != group ||
            (i == 0 && units[i][3] != 0x10)) {
            build(kind, units, count, mirrored);
            return 0;
        }
    }
    for (unsigned i = 0; i < 14; ++i) {
        uint8_t *unit = units[i];
        if (i == 6 + 2 * SHORTCUT_ROW || i == 7 + 2 * SHORTCUT_ROW)
            unit[0x9a] |= 0x0f;
        else
            unit[0x9a] &= 0xf0;
        unit[0] |= 8;
    }
    choice.action = (uintptr_t)units - 0x20;
    choice.menu = menu;
    choice.record = record;
    choice.game = game;
    choice.profile = (uint8_t)(campaign - 1);
    choice.frame = *(const uint32_t *)(game + 0x5380);
    choice.selecting = choice.saved = 0;
    choice.visible = 1;
    return 1;
}

static void cursor_sound(uintptr_t main)
{
    ((void (*)(int, int, void *, int, int, void *))(main + 0x261c20))(0, 10, 0, 0, 0, 0);
}

int crm_case_assignment_step(uintptr_t action, uintptr_t menu, uintptr_t main)
{
    if (!choice.action || choice.action != action || choice.menu != menu)
        return 0;
    choice.visible = 0;
    if (choice.game != ptr(main + 0xb1ae08) || choice.record != selected_record(menu, main)) {
        crm_case_assignment_reset();
        return 0;
    }
    if (*(uint32_t *)(action + 0x120)) {
        choice.selecting = 0;
        return 0;
    }
    choice.frame = *(const uint32_t *)(choice.game + 0x5380);
    choice.visible = 1;
    uint64_t pressed = *(const uint64_t *)(main + 0x124ec58);
    if (!choice.selecting) {
        if (pressed & CANCEL) {
            choice.visible = 0;
            return 0;
        }
        if (!(pressed & CONFIRM))
            return 0;
        if (*(const uint8_t *)(menu + 0x2f4) != SHORTCUT_ROW) {
            choice.visible = 0;
            return 0;
        }
        if (!crm_shortcut_can_bind(main, choice.record))
            return 1;
        choice.selecting = 1;
        choice.last_direction = 0;
        choice.slot = 0;
        choice.saved = 0;
        choice.save_failed = 0;
        uint16_t bindings[CRM_SHORTCUT_SLOTS];
        crm_shortcut_profile(main, choice.profile, bindings);
        for (unsigned i = 0; i < CRM_SHORTCUT_SLOTS; ++i) {
            if (bindings[i] == *(uint16_t *)choice.record) {
                choice.slot = (uint8_t)i;
                break;
            }
        }
        cursor_sound(main);
        return 1;
    }
    if (pressed & CANCEL) {
        choice.selecting = 0;
        cursor_sound(main);
    } else if (pressed & CONFIRM) {
        if (crm_shortcut_bind_record(main, choice.record, choice.slot)) {
            choice.saved_frame = choice.frame;
            choice.saved = 1;
            choice.selecting = 0;
        } else
            choice.save_failed = 1;
    } else {
        unsigned dirs = ((unsigned)pressed >> 24) & 15u;
        if (dirs && !(dirs & (dirs - 1))) {
            unsigned first = dirs == 1 ? 0 : dirs == 4 ? 2 : dirs == 2 ? 4 : 6;
            choice.slot = choice.last_direction == dirs ? choice.slot ^ 1u : first;
            choice.last_direction = (uint8_t)dirs;
            choice.save_failed = 0;
            cursor_sound(main);
        }
    }
    return 1;
}

static void row_label(uintptr_t main)
{
    const uint8_t *root = (const uint8_t *)ptr(choice.action + 0x20);
    const uint8_t *border = (const uint8_t *)ptr(choice.action + 0x30);
    unsigned focused = *(const uint8_t *)(choice.menu + 0x2f4) == SHORTCUT_ROW;
    const uint8_t *row = (const uint8_t *)ptr(choice.action + (focused ? 0x60 : 0x68));
    if (!root || !border || !row || (root[0x9a] & 0xf))
        return;
    float side = *(const float *)(border + 0xa4);
    float x = *(const float *)(root + 0xa4) + (side < 0.f ? side : 0.f);
    float y = *(const float *)(root + 0xa8) + *(const float *)(row + 0xa8);
    // The message atlas uses thinner outlines than the pre-rendered labels.
    // Keep its selected and idle glyphs readable on the stock case panel.
    uint32_t rgba = focused ? 0xffffffffu : 0xa0a0a0ffu;
    const char *text = choice.saved && choice.frame - choice.saved_frame < 50 ? "Saved" : "Set Shortcut";
    crm_case_row_text(main, text, 256.f + .8f * (x + 3.f), 192.f - .8f * y + 1.4f,
                      11.5f, .8f * (__builtin_fabsf(side) - 6.f), rgba);
}

void crm_case_assignment_draw(uintptr_t main)
{
    if (!choice.action || !choice.visible || ptr(main + 0xb1ae08) != choice.game ||
        *(uint32_t *)(choice.game + 0x5380) - choice.frame > 1)
        return;
    if (!choice.selecting) {
        row_label(main);
        return;
    }
    CrmHudRect panel[] = {
        {137,103,238,173,0x847554ff},{138,104,236,171,0x161614fb},
        {150,127,212,1,0x665d48ff},{150,243,212,1,0x665d48ff}
    };
    crm_shortcut_rects(main, panel, 4);
    crm_case_text(main, "Set Shortcut", 150,110,11,208,0xffdfa0ff);
    uint16_t ids[CRM_SHORTCUT_SLOTS];
    crm_shortcut_owned_icons(main, choice.profile, ids);
    crm_shortcut_icons(main, ids, choice.slot, 256,185,255,1.f);
    const char *hint = choice.save_failed ? "Could not save shortcut." : "Press the same direction for the second slot";
    const char *buttons = choice.save_failed ? "[A] Retry    [B] Back" : "[A] Confirm    [B] Back";
    crm_case_text(main, hint, 150,246,8,211,0xf2eee5ff);
    crm_case_text(main, buttons, 150,260,9,211,0xffdfa0ff);
}
