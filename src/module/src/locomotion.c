#include "campaign.h"
#include "locomotion.h"

/* All fourteen models selected by the native player loader use these two
 * leg chains. Validate the live hierarchy before adapting any IK targets. */
int crm_locomotion_rig(const uint8_t *player, uint8_t **ankles)
{
    if (!player || player[0x11a] < 26)
        return 0;
    uint8_t *root = *(uint8_t *const *)(player + 0x108);
    if (!root)
        return 0;
    int contiguous = player[9] & 32;
    uint8_t *pelvis = root;
    if (contiguous) {
        pelvis = root + 17 * 0x1f0;
    } else {
        for (unsigned i = 0; i < 17 && pelvis; ++i)
            pelvis = *(uint8_t *const *)(pelvis + 0x108);
    }
    if (!pelvis || *(const uint8_t *const *)(pelvis + 0x78) != root)
        return 0;
    uint8_t *previous = pelvis;
    for (unsigned i = 18; i <= 25; ++i) {
        uint8_t *joint = contiguous ? previous + 0x1f0 : *(uint8_t *const *)(previous + 0x108);
        const uint8_t *parent = i == 22 ? pelvis : previous;
        if (!joint || *(const uint8_t *const *)(joint + 0x78) != parent)
            return 0;
        if (ankles && (i == 20 || i == 24))
            ankles[i == 24] = joint;
        previous = joint;
    }
    return 1;
}

int crm_weapon_gait(const uint8_t *player, const uint8_t *game)
{
    if (!crm_gun_playable_rig(game))
        return 0;
    return crm_locomotion_rig(player, 0);
}
