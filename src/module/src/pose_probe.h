/* Standalone read-only camera pose probe — fire-review only (v2, audit fixes). */
#ifndef CRM_POSE_PROBE_H
#define CRM_POSE_PROBE_H

#include <stdint.h>
#include <stddef.h>

#define CRM_PROBE_STATE   0xB2CD20UL   /* R8 private state (aim_entry_state) */
#define CRM_PROBE_INPUT   0xB2C7E0UL   /* current input epoch counter        */
#define CRM_PROBE_WORST   420          /* worst-case bytes appended below    */
#define CRM_PROBE_MINPTR  0x10000UL    /* reject null/garbage part pointers  */

static int crm_probe_put(char *o, int at, int cap, const char *s)
{
    int n = 0;
    while (s[n]) {
        if (at + n >= cap - 1)
            return at;
        o[at + n] = s[n];
        n++;
    }
    return at + n;
}

static int crm_probe_ch(char *o, int at, int cap, char c)
{
    if (at >= cap - 1)
        return at;
    o[at] = c;
    return at + 1;
}

static int crm_probe_dec(char *o, int at, int cap, unsigned v)
{
    char t[12];
    int n = 0;
    if (at + 11 >= cap - 1)
        return at;
    if (!v)
        t[n++] = '0';
    while (v) {
        t[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n)
        o[at++] = t[--n];
    return at;
}

static int crm_probe_hex8(char *o, int at, int cap, uint32_t u)
{
    static const char h[] = "0123456789abcdef";
    int k;
    if (at + 8 >= cap - 1)
        return at;
    for (k = 7; k >= 0; k--)
        o[at++] = h[(u >> (4 * k)) & 15u];
    return at;
}

static int crm_probe_words(char *o, int at, int cap, uintptr_t base, int words)
{
    int k;
    for (k = 0; k < words; k++) {
        uint32_t u = base ? *(const volatile uint32_t *)(base + (uintptr_t)(4 * k)) : 0u;
        at = crm_probe_hex8(o, at, cap, u);
    }
    return at;
}

/* Appends one record; returns the new index. Never writes past cap - 1.
 * flags: 1=owner mismatch, 2=phase invalid, 4=chest unusable, 8=weapon unusable.
 * chest is dereferenced only when the state owner equals crm.c's verified g_owner
 * and the phase is a valid captured value. */
static int crm_pose_probe(char *o, int at, int cap,
                          const volatile void *mainp,
                          uintptr_t owner, uintptr_t weapon)
{
    const volatile uint8_t *m = (const volatile uint8_t *)mainp;
    const volatile uint8_t *st;
    uintptr_t chest = 0;
    uint32_t phase, flags = 0;

    if (!m || at < 0 || cap < 2 || at >= cap - 1)
        return at < 0 ? 0 : at;
    st = m + CRM_PROBE_STATE;

    at = crm_probe_put(o, at, cap, " pz=");
    at = crm_probe_dec(o, at, cap, *(const volatile uint32_t *)(m + CRM_PROBE_INPUT));
    at = crm_probe_ch(o, at, cap, ',');
    at = crm_probe_dec(o, at, cap, *(const volatile uint32_t *)(st + 0x6C));
    at = crm_probe_ch(o, at, cap, ',');
    at = crm_probe_dec(o, at, cap, *(const volatile uint32_t *)(st + 0xAC));
    at = crm_probe_ch(o, at, cap, ',');
    phase = *(const volatile uint32_t *)(st + 0x18);
    at = crm_probe_dec(o, at, cap, phase);

    if (!owner || *(const volatile uintptr_t *)(st + 0x00) != owner)
        flags |= 1u;
    if (phase < 1u || phase > 4u)
        flags |= 2u;
    if (flags & 3u) {
        flags |= 4u;
    } else {
        chest = *(const volatile uintptr_t *)(st + 0x50);
        if (chest < CRM_PROBE_MINPTR)
            flags |= 4u;
    }
    if (weapon < CRM_PROBE_MINPTR)
        flags |= 8u;

    at = crm_probe_put(o, at, cap, " f=");
    at = crm_probe_hex8(o, at, cap, flags);
    at = crm_probe_put(o, at, cap, " q=");
    at = crm_probe_words(o, at, cap, (uintptr_t)(st + 0x58), 4);
    at = crm_probe_put(o, at, cap, " R=");
    at = crm_probe_words(o, at, cap, (uintptr_t)(st + 0x70), 12);
    at = crm_probe_put(o, at, cap, " C=");
    at = crm_probe_words(o, at, cap, (flags & 4u) ? 0u : (uintptr_t)(chest + 0x18), 12);
    at = crm_probe_put(o, at, cap, " G=");
    at = crm_probe_words(o, at, cap, (flags & 8u) ? 0u : (uintptr_t)(weapon + 0x18), 12);
    return at > cap - 1 ? cap - 1 : at;
}

#endif /* CRM_POSE_PROBE_H */