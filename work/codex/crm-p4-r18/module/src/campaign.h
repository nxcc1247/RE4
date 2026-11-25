#ifndef CRM_CAMPAIGN_H
#define CRM_CAMPAIGN_H

#include <stdint.h>

enum CrmCampaign {
    CRM_CAMPAIGN_OTHER,
    CRM_CAMPAIGN_LEON,
    CRM_CAMPAIGN_SEPARATE_WAYS,
    CRM_CAMPAIGN_ASSIGNMENT_ADA
};

int crm_gun_playable_rig(const uint8_t *game);

static inline enum CrmCampaign crm_campaign_from_flags(unsigned actor, uint32_t flags)
{
    /* G+0x78 is the native system flag bank. Reject contradictory story flags. */
    uint32_t story = flags & 0xc0001000u;
    if (actor == 0 && story == 0)
        return CRM_CAMPAIGN_LEON;
    if (actor == 2 && story == 0x00001000u)
        return CRM_CAMPAIGN_SEPARATE_WAYS;
    if (actor == 2 && story == 0x80000000u)
        return CRM_CAMPAIGN_ASSIGNMENT_ADA;
    return CRM_CAMPAIGN_OTHER;
}

static inline enum CrmCampaign crm_campaign(const void *game)
{
    if (!game)
        return CRM_CAMPAIGN_OTHER;
    const uint8_t *base = (const uint8_t *)game;
    uint32_t flags;
    __builtin_memcpy(&flags, base + 0x78, sizeof flags);
    return crm_campaign_from_flags(base[0x503c], flags);
}

static inline int crm_is_ada_campaign(const void *game)
{
    enum CrmCampaign campaign = crm_campaign(game);
    return campaign == CRM_CAMPAIGN_SEPARATE_WAYS || campaign == CRM_CAMPAIGN_ASSIGNMENT_ADA;
}

/* AdaHookShot acquires the native key stop; events can also stop the player or camera. */
static inline int crm_ada_controls_available(const void *game)
{
    const uint8_t *base = (const uint8_t *)game;
    uint32_t stop;
    __builtin_memcpy(&stop, base + 0x1a8, sizeof stop);
    return base[0x28] == 3 && !(stop & 0xd0000000u);
}

enum { CRM_ADA_BOW_MOVE = 0x3144a0 };

static inline int crm_ada_bow_owner(uintptr_t main, const uint8_t *game, const uint8_t *player)
{
    /* Wep50's registered PlAdaBowMove owns a bow and a separate bolt object. */
    if (!crm_is_ada_campaign(game) || game[0x5034] != 48 || !player ||
        player != *(const uint8_t *const *)(main + 0x113b398) ||
        *(const uintptr_t *)(main + 0x1265a28) != main + CRM_ADA_BOW_MOVE)
        return 0;
    const uint8_t *ws = *(const uint8_t *const *)(player + 0x938);
    const uint8_t *bow = ws ? *(const uint8_t *const *)(ws + 0x38) : 0;
    return bow && *(const uint8_t *const *)(bow + 0x3f8) == player;
}

#endif
