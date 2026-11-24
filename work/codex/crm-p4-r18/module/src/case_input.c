#include <stdint.h>
#include "quick_equip.h"

int crm_case_sort(uintptr_t player, uintptr_t board, uintptr_t main);
void crm_case_animation_end(void);
void crm_case_assignment_reset(void);

/* A click sorts on release. Holding the same stick to register a shortcut
 * must leave the highlighted item under the cursor throughout the chord. */
static uintptr_t sort_on_release;

int crm_case_select(uintptr_t player, uintptr_t board, int wrap, uintptr_t menu, uintptr_t main)
{
    crm_case_assignment_reset();
    const unsigned l3 = 0x8000u;
    const uint8_t *joy = *(const uint8_t **)(main + 0xb25dc0);
    if (joy && board && player && menu && !(*(const uint8_t *)(menu + 0x2c) & 4) &&
        !*(const uintptr_t *)(player + 0x20) && !*(const uintptr_t *)(player + 0x28)) {
        unsigned previous = *(const uint32_t *)(joy + 0x10);
        unsigned held = *(const uint32_t *)(joy + 0x14);
        unsigned pressed = *(const uint32_t *)(joy + 0x18);
        /* A new interaction should pick the item the user sees in the grid. */
        if (pressed & ~l3)
            crm_case_animation_end();
        if (held == l3 && (pressed & l3))
            sort_on_release = board;
        if ((held | pressed) & ~l3)
            sort_on_release = 0;
        if (crm_quick_bind(main, player, board, held, pressed))
            return 0;
        if (!(held & l3)) {
            int sort = sort_on_release == board && (previous & l3);
            sort_on_release = 0;
            if (sort && crm_case_sort(player, board, main))
                return 0;
        }
    } else {
        sort_on_release = 0;
        crm_case_animation_end();
    }
    typedef int (*select_fn)(uintptr_t, uintptr_t, int);
    return ((select_fn)(main + 0x356030))(player, board, wrap);
}
