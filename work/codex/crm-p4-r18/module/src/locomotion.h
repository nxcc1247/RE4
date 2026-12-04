#ifndef CRM_LOCOMOTION_H
#define CRM_LOCOMOTION_H

#include <stdint.h>

int crm_locomotion_rig(const uint8_t *player, uint8_t **ankles);
int crm_field_sprinting(uintptr_t main, const uint8_t *player);
void crm_sample_field_run(const uint32_t *joy, unsigned press);
int crm_walk_owns_stride(uintptr_t main, const uint8_t *player);
void crm_begin_walk_turn(uintptr_t main, const uint8_t *player, const uint8_t *game);
int crm_walk_turn_active(uintptr_t main, const uint8_t *player, const uint8_t *game);
int crm_sprint_root(uintptr_t main, const uint8_t *player, const float *pos, const float *delta, float *out);
int crm_knife_owner(uintptr_t main, const uint8_t *player, const uint8_t *game);
void crm_weapon_weight_shift(uint8_t *player, const uint8_t *layer, int valid_stride);
void crm_clear_reload_sway(const uint8_t *player);
int crm_walk_gait(uint8_t *player, uintptr_t main, float side, float forward, int active, int backward);

#endif
