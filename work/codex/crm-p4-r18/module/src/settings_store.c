#include <stdint.h>
#include <stddef.h>
#include "gyro_settings.h"

typedef struct { uint64_t lo, hi; } crm_uid;

#define CRM_OFF_MGR     0x21fd60
#define CRM_OFF_MOUNT   0x6547c0
#define CRM_OFF_UNMOUNT 0x654800
#define CRM_OFF_OPEN    0x654810
#define CRM_OFF_READ    0x654820
#define CRM_OFF_CLOSE   0x654830
#define CRM_OFF_CREATE  0x654840
#define CRM_OFF_GETSZ   0x654850
#define CRM_OFF_WRITE   0x654870
#define CRM_OFF_COMMIT  0x6547f0

#define CRM_MOUNT "crmopt"
#define CRM_PATH  "crmopt:/settings.bin"
#define CRM_SIZE  8u
#define CRM_VER   3u
#define CRM_DEF   0x1u     /* gyro default on (bit0) */

#define SDK(base,offset,type) ((type)((base)+(offset)))

extern uint32_t crm_settings_word;

/* Native nn::fs entry points in RE4 1.0.2. */
typedef uint32_t (*mount_fn)(const char *, const crm_uid *);
typedef void (*unmount_fn)(const char *);
typedef uint32_t (*open_fn)(uint64_t *, const char *, int);
typedef uint32_t (*read_fn)(size_t *, uint64_t, int64_t, void *, size_t);
typedef void (*close_fn)(uint64_t);
typedef uint32_t (*create_fn)(const char *, int64_t);
typedef uint32_t (*getsz_fn)(int64_t *, uint64_t);
typedef uint32_t (*write_fn)(uint64_t, int64_t, const void *, size_t, const uint32_t *);
typedef uint32_t (*commit_fn)(const char *);

static crm_uid crm_cached_uid;
static int      crm_have_uid;

static int crm_uid_eq(const crm_uid *a, const crm_uid *b) {
    return a->lo == b->lo && a->hi == b->hi;
}

static int crm_uid_zero(const crm_uid *u) {
    return u->lo == 0 && u->hi == 0;
}

static int crm_get_uid(uintptr_t base, crm_uid *out) {
    typedef void *(*get_mgr_fn)(void);
    void *mgr = SDK(base, CRM_OFF_MGR, get_mgr_fn)();
    if (!mgr) return 0;
    crm_uid *u = (crm_uid *)((uintptr_t)mgr + 0x10);
    if (crm_uid_zero(u)) return 0;
    *out = *u;
    return 1;
}

static int crm_parse(const uint8_t *b, uint32_t *word) {
    if (b[0] != 'C' || b[1] != 'R' || b[2] != 'M') return 0;
    if (b[3] < 1u || b[3] > CRM_VER) return 0;
    uint8_t w = b[4];
    if (w & (b[3] == 1u ? 0xF0u : 0xE0u)) return 0;
    if (b[5] != (uint8_t)(0xFFu ^ w)) return 0;
    if (b[3] < 3u) {
        if (b[6] != 0 || b[7] != 0) return 0;
        *word = w;
    } else {
        if (b[6] < 1 || b[6] > CRM_SENSITIVITY_MAX || b[7] != (uint8_t)~b[6]) return 0;
        *word = w | ((uint32_t)b[6] << 8);
    }
    return 1;
}

static void crm_build(uint8_t *b, uint32_t word) {
    uint8_t w = (uint8_t)(word & 0x1Fu);
    b[0] = 'C'; b[1] = 'R'; b[2] = 'M';
    b[3] = CRM_VER;
    b[4] = w;
    b[5] = (uint8_t)(0xFFu ^ w);
    b[6] = (uint8_t)crm_sensitivity(word);
    b[7] = (uint8_t)~b[6];
}

static int crm_do_load(uintptr_t base, const crm_uid *uid, uint32_t *out)
{
    if (SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, uid) != 0)
        return 1;

    uint64_t handle;
    int result = 1;

    if (SDK(base, CRM_OFF_OPEN, open_fn)(&handle, CRM_PATH, 1) == 0) {
        int64_t size;
        uint8_t buf[CRM_SIZE];
        size_t got;

        if (SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle) == 0 &&
            size == CRM_SIZE &&
            SDK(base, CRM_OFF_READ, read_fn)(&got, handle, 0, buf, CRM_SIZE) == 0 &&
            got == CRM_SIZE &&
            crm_parse(buf, out))
            result = 0;

        SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
    }

    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    return result;
}

static void crm_do_save(uintptr_t base, const crm_uid *uid, uint32_t word)
{
    if (SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, uid) != 0)
        return;

    uint64_t handle;
    uint32_t result = SDK(base, CRM_OFF_OPEN, open_fn)(&handle, CRM_PATH, 2);
    if ((result & 0x3fffffu) == 0x202u &&
        SDK(base, CRM_OFF_CREATE, create_fn)(CRM_PATH, CRM_SIZE) == 0)
        result = SDK(base, CRM_OFF_OPEN, open_fn)(&handle, CRM_PATH, 2);
    if (result == 0) {
        int64_t size;
        int wrote = 0;
        if (SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle) == 0 && size == CRM_SIZE) {
            uint8_t buf[CRM_SIZE];
            const uint32_t flush = 1;
            crm_build(buf, word);
            wrote = SDK(base, CRM_OFF_WRITE, write_fn)(handle, 0, buf, CRM_SIZE, &flush) == 0;
        }
        SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
        if (wrote)
            SDK(base, CRM_OFF_COMMIT, commit_fn)(CRM_MOUNT);
    }
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
}

static void settings_for_uid(uintptr_t base, const crm_uid *uid)
{
    if (crm_have_uid && crm_uid_eq(&crm_cached_uid, uid))
        return;
    crm_cached_uid = *uid;
    crm_have_uid = 1;
    uint32_t word = CRM_DEF;
    crm_do_load(base, uid, &word);
    crm_settings_word = word;
}

void crm_settings_load(uintptr_t base)
{
    crm_uid uid;

    if (!base)
        return;
    if (!crm_get_uid(base, &uid))
        return;
    settings_for_uid(base, &uid);
}

/* Settings 0..4 are switches. Setting 5 uses -1/+1 for the arrows and
 * zero for Confirm, which cycles back to 1 after the last level. */
int crm_settings_change(uintptr_t base, unsigned setting, int step)
{
    crm_uid uid;
    int have = 0;

    if (setting > 5)
        return 0;
    if (base != 0 && crm_get_uid(base, &uid))
        have = 1;
    if (have)
        settings_for_uid(base, &uid);
    if (setting == 5) {
        int current = (int)crm_sensitivity(crm_settings_word);
        int level = step ? current + step : current % CRM_SENSITIVITY_MAX + 1;
        if (level < 1 || level > CRM_SENSITIVITY_MAX)
            return 0;
        crm_settings_word = (crm_settings_word & ~0xf00u) | ((uint32_t)level << 8);
    } else {
        crm_settings_word ^= 1u << setting;
    }
    if (have)
        crm_do_save(base, &uid, crm_settings_word);
    return 1;
}
