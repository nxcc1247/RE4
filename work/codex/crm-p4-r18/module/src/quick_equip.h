#ifndef CRM_QUICK_EQUIP_H
#define CRM_QUICK_EQUIP_H

#include <stdint.h>

int crm_quick_bind(uintptr_t main, uintptr_t puzzle, uintptr_t board,
                   unsigned held, unsigned press);
void crm_quick_pad(uintptr_t main, uint32_t *joy, uintptr_t pad_caller);
void crm_quick_field(uintptr_t main, uintptr_t player);

#endif
