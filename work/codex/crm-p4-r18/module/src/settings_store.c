#include <stdint.h>
#include <stddef.h>
#include "gyro_settings.h"
#include "quick_slots.h"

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

/* The SDK closes files before committing the mount. A missing file is the
 * only read error that permits starting a new shortcut table. */
enum file_result { FILE_ERROR, FILE_MISSING, FILE_OK };

static enum file_result read_record(uintptr_t base, const crm_uid *uid,
                                    const char *path, void *buf, size_t length)
{
    if (SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, uid) != 0)
        return FILE_ERROR;
    uint64_t handle;
    uint32_t rc = SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 1);
    enum file_result result = FILE_ERROR;
    if (rc == 0) {
        int64_t size;
        size_t got = 0;
        if (SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle) == 0 &&
            size == (int64_t)length &&
            SDK(base, CRM_OFF_READ, read_fn)(&got, handle, 0, buf, length) == 0 && got == length)
            result = FILE_OK;
        SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
    } else if ((rc & 0x3fffffu) == 0x202u) {
        result = FILE_MISSING;
    }
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    return result;
}

static int write_record(uintptr_t base, const crm_uid *uid, const char *path,
                        const void *buf, size_t length)
{
    if (SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, uid) != 0)
        return 0;
    uint64_t handle;
    uint32_t rc = SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 2);
    if ((rc & 0x3fffffu) == 0x202u &&
        SDK(base, CRM_OFF_CREATE, create_fn)(path, length) == 0)
        rc = SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 2);
    int ok = 0;
    if (rc == 0) {
        int64_t size;
        const uint32_t flush = 1;
        if (SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle) == 0 && size == (int64_t)length)
            ok = SDK(base, CRM_OFF_WRITE, write_fn)(handle, 0, buf, length, &flush) == 0;
        SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
        if (ok)
            ok = SDK(base, CRM_OFF_COMMIT, commit_fn)(CRM_MOUNT) == 0;
    }
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    return ok;
}

static void crm_do_load(uintptr_t base, const crm_uid *uid, uint32_t *word)
{
    uint8_t buf[CRM_SIZE];
    if (read_record(base, uid, CRM_PATH, buf, sizeof(buf)) == FILE_OK)
        (void)crm_parse(buf, word);
}

static void crm_do_save(uintptr_t base, const crm_uid *uid, uint32_t word)
{
    uint8_t buf[CRM_SIZE];
    crm_build(buf, word);
    (void)write_record(base, uid, CRM_PATH, buf, sizeof(buf));
}

#define SHORTCUT_PATH "crmopt:/shortcuts.bin"
_Static_assert(CRM_SHORTCUT_PROFILES <= 9, "allocate a new bank before adding shortcut profiles");
struct shortcut_record {
    uint8_t magic[4];
    uint16_t slots[3][CRM_SHORTCUT_SLOTS]; /* item ID + 1, or zero */
    uint32_t checksum;
};
_Static_assert(offsetof(struct shortcut_record, checksum) == 52, "shortcut checksum offset");
_Static_assert(sizeof(struct shortcut_record) == 56, "shortcut record size");

static struct shortcut_record shortcuts;
static crm_uid shortcut_uid;
static int shortcuts_loaded;
static unsigned shortcut_bank;

/* Preserve the original three story profiles and their exact save format.
 * Each additional file stores three profiles using the same checksum. */
static const char *shortcut_path(unsigned bank)
{
    if (bank == 0) return SHORTCUT_PATH;
    if (bank == 1) return "crmopt:/shortcuts1.bin";
    return "crmopt:/shortcuts2.bin";
}

static uint32_t shortcut_checksum(const struct shortcut_record *r)
{
    const uint8_t *bytes = (const uint8_t *)r;
    uint32_t h = 2166136261u;
    for (unsigned i = 0; i < offsetof(struct shortcut_record, checksum); ++i)
        h = (h ^ bytes[i]) * 16777619u;
    return h;
}

static int load_shortcuts(uintptr_t base, unsigned bank)
{
    crm_uid uid;
    if (!base || !crm_get_uid(base, &uid))
        return 0;
    if (shortcuts_loaded && bank == shortcut_bank && crm_uid_eq(&shortcut_uid, &uid))
        return 1;
    shortcuts_loaded = 0;
    struct shortcut_record fresh;
    enum file_result result = read_record(base, &uid, shortcut_path(bank), &fresh, sizeof(fresh));
    if (result == FILE_MISSING) {
        fresh = (struct shortcut_record){.magic = {'C', 'R', 'S', 1}};
    } else if (result != FILE_OK || fresh.magic[0] != 'C' || fresh.magic[1] != 'R' ||
               fresh.magic[2] != 'S' || fresh.magic[3] != 1 || fresh.checksum != shortcut_checksum(&fresh)) {
        return 0;
    }
    shortcut_bank = bank;
    shortcut_uid = uid;
    shortcuts = fresh;
    shortcuts_loaded = 1;
    return 1;
}

unsigned crm_shortcut_get(uintptr_t base, unsigned profile, unsigned slot)
{
    if (profile >= CRM_SHORTCUT_PROFILES || slot >= CRM_SHORTCUT_SLOTS || !load_shortcuts(base, profile / 3))
        return CRM_SHORTCUT_EMPTY;
    uint16_t encoded = shortcuts.slots[profile % 3][slot];
    return encoded ? (unsigned)encoded - 1u : CRM_SHORTCUT_EMPTY;
}

int crm_shortcut_set(uintptr_t base, unsigned profile, unsigned slot, unsigned item_id)
{
    if (profile >= CRM_SHORTCUT_PROFILES || slot >= CRM_SHORTCUT_SLOTS ||
        item_id > CRM_SHORTCUT_EMPTY || !load_shortcuts(base, profile / 3))
        return 0;
    profile %= 3;
    uint16_t encoded = (uint16_t)(item_id + 1u);
    if (shortcuts.slots[profile][slot] == encoded)
        return 1;
    struct shortcut_record next = shortcuts;
    if (encoded) {
        for (unsigned i = 0; i < CRM_SHORTCUT_SLOTS; ++i)
            if (next.slots[profile][i] == encoded)
                next.slots[profile][i] = 0;
    }
    next.slots[profile][slot] = encoded;
    next.checksum = shortcut_checksum(&next);
    if (!write_record(base, &shortcut_uid, shortcut_path(shortcut_bank), &next, sizeof(next))) {
        shortcuts_loaded = 0;
        return 0;
    }
    shortcuts = next;
    return 1;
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
