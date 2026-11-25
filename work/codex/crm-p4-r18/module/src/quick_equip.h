#ifndef CRM_QUICK_EQUIP_H
#define CRM_QUICK_EQUIP_H

#include <stdint.h>

int crm_quick_bind(uintptr_t main, uintptr_t puzzle, uintptr_t board,
                   unsigned held, unsigned press);
int crm_shortcut_can_bind(uintptr_t main, uintptr_t selected);
int crm_shortcut_bind_record(uintptr_t main, uintptr_t selected, unsigned slot);
void crm_quick_pad(uintptr_t main, uint32_t *joy, uintptr_t pad_caller);
void crm_quick_field(uintptr_t main, uintptr_t player);

/* Native 512 x 384 screen coordinates. IDs include attached-stock/scope
   variants; 0xffff is an empty slot. Slots are up/right/down/left in pairs. */
typedef struct {
    float x, y, w, h;
    uint32_t rgba;
} CrmHudRect;
void crm_shortcut_owned_icons(uintptr_t main, unsigned profile, uint16_t ids[8]);
void crm_shortcut_icons(uintptr_t main, const uint16_t ids[8], unsigned selected,
                        int center_x, int center_y, unsigned alpha, float scale);
void crm_shortcut_rects(uintptr_t main, const CrmHudRect *rects, unsigned count);
void crm_stock_frame(void);
void crm_shortcut_asset_tick(uintptr_t main);
void crm_stock_model_warm(uintptr_t main, unsigned id, unsigned slot);
int crm_stock_model_draw(uintptr_t main, unsigned id, unsigned slot, float x, float y,
                         float scale, unsigned opacity);

#endif
