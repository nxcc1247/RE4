#ifndef CRM_CUSTOM_BUTTONS_H
#define CRM_CUSTOM_BUTTONS_H
#include <stdint.h>

enum { CRM_BUTTON_COUNT = 14, CRM_BUTTON_R3 = 9 };
/* For each default gameplay button, store the physical button that performs it. */
extern __attribute__((visibility("hidden"))) uint8_t crm_button_bindings[CRM_BUTTON_COUNT];
extern __attribute__((visibility("hidden"))) unsigned crm_buttons_changed;
extern __attribute__((visibility("hidden"))) const uint16_t crm_button_masks[CRM_BUTTON_COUNT];
const char *crm_button_name(unsigned button);
int crm_change_button(uintptr_t base, unsigned action, unsigned physical);
#endif
