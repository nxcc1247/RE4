#include <stdint.h>

extern uint32_t crm_settings_word;

uint8_t crm_ashley_label_ready;
static uint16_t ashley_text[64];

void crm_ashley_label(uintptr_t control, uintptr_t main, unsigned action)
{
    crm_ashley_label_ready = 0;
    if (action != 6 || !(crm_settings_word & 0x10u))
        return;

    uintptr_t settings = *(const uintptr_t *)(main + 0xb1ae10);
    if (!settings)
        return;
    unsigned layout = *(const uint8_t *)(settings + 0xb);
    if (layout != 1 && layout != 2)
        return;

    // Native ActionButton uses MessageControl slot 1 and its current text pointer.
    const uint16_t **text = (const uint16_t **)(control + 0x1f8);
    const uint16_t *source = *text;
    if (!source || source[0] != 0)
        return;
    unsigned end = 1;
    while (end < 59 && source[end] >= 0x80)
        ++end;
    if (source[end] != 8 || source[end + 1] != 1)
        return;

    // R, 3 and space use the same glyph IDs in the system fonts.
    ashley_text[0] = 0;
    ashley_text[1] = 0xb8;
    ashley_text[2] = 0x86;
    ashley_text[3] = 0x80;
    for (unsigned i = 1; i <= end + 1; ++i)
        ashley_text[i + 3] = source[i];
    *text = ashley_text;
    crm_ashley_label_ready = 1;
}
