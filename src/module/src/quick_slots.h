#ifndef CRM_QUICK_SLOTS_H
#define CRM_QUICK_SLOTS_H

#include <stdint.h>
#include "campaign.h"

enum { CRM_SHORTCUT_PROFILES = CRM_CAMPAIGN_COUNT - 1, CRM_SHORTCUT_SLOTS = 8,
       CRM_SHORTCUT_EMPTY = UINT16_MAX };

void crm_shortcut_profile(uintptr_t main_base, unsigned profile, uint16_t ids[CRM_SHORTCUT_SLOTS]);
unsigned crm_shortcut_get(uintptr_t main_base, unsigned profile, unsigned slot);
int crm_shortcut_set(uintptr_t main_base, unsigned profile, unsigned slot, unsigned item_id);

#endif
