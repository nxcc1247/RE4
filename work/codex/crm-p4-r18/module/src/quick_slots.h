#ifndef CRM_QUICK_SLOTS_H
#define CRM_QUICK_SLOTS_H

#include <stdint.h>

enum { CRM_SHORTCUT_PROFILES = 3, CRM_SHORTCUT_SLOTS = 8, CRM_SHORTCUT_EMPTY = UINT16_MAX };

unsigned crm_shortcut_get(uintptr_t main_base, unsigned profile, unsigned slot);
int crm_shortcut_set(uintptr_t main_base, unsigned profile, unsigned slot, unsigned item_id);

#endif
