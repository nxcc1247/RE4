#ifndef CRM_CUSTOM_BUTTONS_H
#define CRM_CUSTOM_BUTTONS_H
#include <stdint.h>

/* Canonical gameplay channels. The spare slot keeps a free physical key available. */
enum { CRM_INTERACT, CRM_RELOAD, CRM_MAP, CRM_SPARE, CRM_KNIFE, CRM_RECENTER,
       CRM_AIM, CRM_ATTACK, CRM_SPRINT, CRM_PARTNER, CRM_INVENTORY, CRM_BUTTON_COUNT };
extern __attribute__((visibility("hidden"))) uint8_t crm_button_bindings[CRM_BUTTON_COUNT];
extern __attribute__((visibility("hidden"))) unsigned crm_buttons_changed;
extern __attribute__((visibility("hidden"))) const uint16_t crm_button_masks[CRM_BUTTON_COUNT];
const char *crm_button_error(int lang);
const char *crm_button_name(unsigned button);
int crm_change_button(uintptr_t base, unsigned action, unsigned physical);
int crm_capture_button(uintptr_t base, unsigned raw);
#endif
