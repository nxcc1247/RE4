#include <stdint.h>
#include "custom_buttons.h"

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
    const char *key = crm_button_name(crm_button_bindings[CRM_BUTTON_R3]);
    unsigned prefix = 0;
    while (key[prefix]) ++prefix;
    unsigned end = 1;
    while (end + prefix + 2 < 64 && source[end] >= 0x80)
        ++end;
    if (end + prefix + 2 >= 64 || source[end] != 8 || source[end + 1] != 1)
        return;

    // Native system-font glyph ranges for letters, digits and spaces.
    ashley_text[0] = 0;
    for (unsigned i = 0; i < prefix; ++i) {
        char c = key[i];
        if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
        ashley_text[i + 1] = c == '-' ? 0x80 : c <= '9' ? 0x83 + c-'0' : 0xa7 + c-'A';
    }
    ashley_text[prefix+1] = 0x80;
    for (unsigned i = 1; i <= end + 1; ++i)
        ashley_text[i + prefix + 1] = source[i];
    *text = ashley_text;
    crm_ashley_label_ready = 1;
}
