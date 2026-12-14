#ifndef CRM_GYRO_SETTINGS_H
#define CRM_GYRO_SETTINGS_H

#include <stdint.h>

enum { CRM_SENSITIVITY_DEFAULT = 5, CRM_SENSITIVITY_MAX = 10 };
const char *crm_settings_notice(int lang);

/* Zero in old settings words denotes the original sensitivity. */
static inline unsigned crm_sensitivity(uint32_t settings)
{
    unsigned level = (settings >> 8) & 15u;
    return level >= 1 && level <= CRM_SENSITIVITY_MAX ? level : CRM_SENSITIVITY_DEFAULT;
}

#endif
