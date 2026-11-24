#include "campaign.h"
#include "locomotion.h"

/* The original Switch models pl00, pl0b, pl0c and pl16 use a lower-body
 * root at 17 and two four-joint leg chains at 18..21 and 22..25. Check the
 * live hierarchy too, since an alternate costume may supply another rig. */
int crm_locomotion_rig(const uint8_t *player)
{
    if (!player || player[0x11a] < 26)
        return 0;
    const uint8_t *root = *(const uint8_t *const *)(player + 0x108);
    if (!root)
        return 0;
    const uint8_t *pelvis = root;
    if (player[9] & 32) {
        pelvis = root + 17 * 0x1f0;
    } else {
        for (unsigned i = 0; i < 17 && pelvis; ++i)
            pelvis = *(const uint8_t *const *)(pelvis + 0x108);
    }
    if (!pelvis || *(const uint8_t *const *)(pelvis + 0x78) != root)
        return 0;
    const uint8_t *previous = pelvis;
    for (unsigned i = 18; i <= 25; ++i) {
        const uint8_t *joint = *(const uint8_t *const *)(previous + 0x108);
        const uint8_t *parent = i == 22 ? pelvis : previous;
        if (!joint || *(const uint8_t *const *)(joint + 0x78) != parent)
            return 0;
        previous = joint;
    }
    return 1;
}

int crm_weapon_gait(const uint8_t *player, const uint8_t *game)
{
    if (game[0x503c] != 0 &&
        !(crm_is_ada_campaign(game) && crm_ada_controls_available(game)))
        return 0;
    return crm_locomotion_rig(player);
}
