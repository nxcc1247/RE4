#include <stdint.h>
#include "quick_equip.h"

int crm_case_sort(uintptr_t player, uintptr_t board, uintptr_t main);
void crm_case_animation_end(void);
void crm_case_assignment_reset(void);

/* Sort on release, so L3 + direction can still register the highlighted item. */
static uintptr_t sort_on_release;

static int is_sort_button(unsigned buttons)
{
    return buttons == 0x8000u /* L3 */ || buttons == 0x80u /* ZL */ || buttons == 0x10u /* ZR */;
}

int crm_case_select(uintptr_t player, uintptr_t board, int wrap, uintptr_t menu, uintptr_t main)
{
    crm_case_assignment_reset();
    const uint8_t *joy = *(const uint8_t **)(main + 0xb25dc0);
    if (joy && board && player && menu && !(*(const uint8_t *)(menu + 0x2c) & 4) &&
        !*(const uintptr_t *)(player + 0x20) && !*(const uintptr_t *)(player + 0x28)) {
        unsigned previous = *(const uint32_t *)(joy + 0x10);
        unsigned held = *(const uint32_t *)(joy + 0x14);
        unsigned pressed = *(const uint32_t *)(joy + 0x18);
        if (pressed) {
            sort_on_release = is_sort_button(held) && pressed == held ? board : 0;
            if (!sort_on_release)
                crm_case_animation_end();
        } else if (held && !is_sort_button(held)) {
            sort_on_release = 0;
        }
        if (crm_quick_bind(main, player, board, held, pressed))
            return 0;
        if (!held) {
            int sort = sort_on_release == board && is_sort_button(previous);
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
