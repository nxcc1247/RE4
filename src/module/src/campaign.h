#ifndef CRM_CAMPAIGN_H
#define CRM_CAMPAIGN_H

#include <stdint.h>

enum CrmCampaign {
    CRM_CAMPAIGN_OTHER,
    CRM_CAMPAIGN_LEON,
    CRM_CAMPAIGN_SEPARATE_WAYS,
    CRM_CAMPAIGN_ASSIGNMENT_ADA,
    CRM_CAMPAIGN_ASHLEY,
    CRM_MERC_LEON,
    CRM_MERC_ADA,
    CRM_MERC_HUNK,
    CRM_MERC_KRAUSER,
    CRM_MERC_WESKER,
    CRM_CAMPAIGN_COUNT
};

int crm_gun_playable_rig(const uint8_t *game);
int crm_player_kick_callback(uintptr_t main);

static inline int crm_has_weapon_controls(enum CrmCampaign campaign)
{
    return campaign != CRM_CAMPAIGN_OTHER && campaign != CRM_CAMPAIGN_ASHLEY;
}

static inline enum CrmCampaign crm_campaign_from_flags(unsigned actor, uint32_t flags)
{
    /* G+0x78 is the native system flag bank. Reject contradictory story flags. */
    uint32_t story = flags & 0xc0001000u;
    if (story == 0)
        return actor == 0 ? CRM_CAMPAIGN_LEON : actor == 1 ? CRM_CAMPAIGN_ASHLEY : CRM_CAMPAIGN_OTHER;
    if (actor == 2 && story == 0x00001000u)
        return CRM_CAMPAIGN_SEPARATE_WAYS;
    if (actor == 2 && story == 0x80000000u)
        return CRM_CAMPAIGN_ASSIGNMENT_ADA;
    /* Switch MercSysInitRoom reads this actor at main+2a6bd4. Ashley
     * has a playable story section but no Mercenaries select entry. */
    if (story == 0x40000000u) {
        switch (actor) {
        case 0: return CRM_MERC_LEON;
        case 2: return CRM_MERC_ADA;
        case 3: return CRM_MERC_HUNK;
        case 4: return CRM_MERC_KRAUSER;
        case 5: return CRM_MERC_WESKER;
        }
    }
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
static inline int crm_player_controls_available(const void *game)
{
    const uint8_t *base = (const uint8_t *)game;
    if (!base)
        return 0;
    uint32_t stop;
    __builtin_memcpy(&stop, base + 0x1a8, sizeof stop);
    return base[0x28] == 3 && !(stop & 0xd0000000u);
}

// The game also uses the passenger bit on the statue's hand. Only the playable
// vehicle rooms may keep field controls while the native platform moves.
int crm_combat_platform_room(unsigned room);

static inline uint32_t crm_field_status0(const uint8_t *game)
{
    uint32_t flags = *(const uint32_t *)(game + 0x5090);
#if CRM_V11_GYRO
    if ((flags & 0x20u) && crm_combat_platform_room(*(const uint16_t *)(game + 0x5020)))
        flags &= ~0x20u;
#endif
    return flags;
}

enum { CRM_PRL_MOVE = 0x3212e0, CRM_PRL_SLOT = 46 };
enum { CRM_MATILDA_MOVE = 0x3452d0, CRM_MATILDA_SLOT = 17 };

enum { CRM_KRAUSER_BOW_MOVE = 0x313790, CRM_ADA_BOW_MOVE = 0x3144a0 };

static inline int crm_bow_owner(uintptr_t main, const uint8_t *game, const uint8_t *player)
{
    if (!crm_gun_playable_rig(game) || !player || player != *(const uint8_t *const *)(main + 0x113b398))
        return 0;
    /* The native item table maps the longbow (item 0x52) to slot 28 and
     * the crossbow (item 0x10) to slot 48. Their controller tables differ. */
    uintptr_t handler = *(const uintptr_t *)(main + 0x1265a28);
    unsigned slot = game[0x5034];
    if (!((slot == 28 && handler == main + CRM_KRAUSER_BOW_MOVE) ||
          (slot == 48 && handler == main + CRM_ADA_BOW_MOVE)))
        return 0;
    const uint8_t *ws = *(const uint8_t *const *)(player + 0x938);
    const uint8_t *bow = ws ? *(const uint8_t *const *)(ws + 0x38) : 0;
    return bow && *(const uint8_t *const *)(bow + 0x3f8) == player;
}

#endif
