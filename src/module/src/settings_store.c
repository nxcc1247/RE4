#include <stdint.h>
#include <stddef.h>
#include "gyro_settings.h"
#include "quick_slots.h"
#include "custom_buttons.h"

typedef struct { uint64_t lo, hi; } crm_uid;

#define CRM_OFF_MGR     0x21fd60
#define CRM_OFF_ENSURE  0x6547b0
#define CRM_OFF_MOUNT   0x6547c0
#define CRM_OFF_UNMOUNT 0x654800
#define CRM_OFF_OPEN    0x654810
#define CRM_OFF_READ    0x654820
#define CRM_OFF_CLOSE   0x654830
#define CRM_OFF_CREATE  0x654840
#define CRM_OFF_GETSZ   0x654850
#define CRM_OFF_SETSZ   0x654860
#define CRM_OFF_WRITE   0x654870
#define CRM_OFF_COMMIT  0x6547f0
#define CRM_OFF_RENAME  0x654dd0

#define CRM_MOUNT "crmopt"
#define CRM_PATH  "crmopt:/settings.bin"
#define CRM_OPTIONS "crmopt:/crm_options.bin"
#define CRM_SIZE  8u
#define CRM_VER   3u
#define CRM_DEF   0x11u    /* gyro on, modern gameplay underneath custom bindings */

#define SDK(base,offset,type) ((type)((base)+(offset)))

extern uint32_t crm_settings_word;

/* Native nn::fs entry points in RE4 1.0.2. */
typedef uint32_t (*mount_fn)(const char *, const crm_uid *);
typedef uint32_t (*ensure_fn)(const crm_uid *);
typedef uint32_t (*rename_fn)(const char *, const char *);
typedef void (*unmount_fn)(const char *);
typedef uint32_t (*open_fn)(uint64_t *, const char *, int);
typedef uint32_t (*read_fn)(size_t *, uint64_t, int64_t, void *, size_t);
typedef void (*close_fn)(uint64_t);
typedef uint32_t (*create_fn)(const char *, int64_t);
typedef uint32_t (*getsz_fn)(int64_t *, uint64_t);
typedef uint32_t (*setsz_fn)(uint64_t, int64_t);
typedef uint32_t (*write_fn)(uint64_t, int64_t, const void *, size_t, const uint32_t *);
typedef uint32_t (*commit_fn)(const char *);

static crm_uid crm_cached_uid;
static int      crm_have_uid;
static uint32_t pending_settings;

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

struct save_error { unsigned stage; uint32_t code; };
static struct save_error button_error, settings_error;
static struct save_error *active_error;

static uint32_t fs_result(unsigned stage, uint32_t result)
{
    if (active_error && result)
        *active_error = (struct save_error){stage, result};
    return result;
}

static const char *format_error(const char *prefix, struct save_error error)
{
    static char message[64];
    unsigned n = 0;
    while (*prefix) message[n++] = *prefix++;
    message[n++] = (char)error.stage;
    message[n++] = '-';
    for (int shift = 28; shift >= 0; shift -= 4)
        message[n++] = "0123456789ABCDEF"[(error.code >> shift) & 15];
    message[n] = 0;
    return message;
}

const char *crm_button_error(int lang)
{
    return format_error(lang == 7 ? "保存失败 " : lang == 6 ? "儲存失敗 " : "Save failed ", button_error);
}

const char *crm_settings_notice(int lang)
{
    if (!pending_settings) return NULL;
    return format_error(lang == 7 ? "本次有效，保存失败 " :
                        lang == 6 ? "本次有效，儲存失敗 " : "Active this session. Save failed ", settings_error);
}

static int mount_options(uintptr_t base, const crm_uid *uid, int changing)
{
    if (!fs_result('M', SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, uid))) return 1;
    return changing && !fs_result('E', SDK(base, CRM_OFF_ENSURE, ensure_fn)(uid)) &&
        !fs_result('M', SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, uid));
}

enum file_result { FILE_ERROR, FILE_MISSING, FILE_INVALID, FILE_OK };

static enum file_result read_mounted(uintptr_t base, const char *path, void *buf, size_t length)
{
    uint64_t handle;
    uint32_t rc = fs_result('O', SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 1));
    enum file_result result = FILE_ERROR;
    if (rc == 0) {
        int64_t size;
        size_t got = 0;
        if (fs_result('L', SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle)) == 0) {
            /* Validate the known record separately. Some restored files retain
             * trailing bytes; never discard their checked prefix or overwrite the tail. */
            if (size < (int64_t)length)
                result = FILE_INVALID;
            else if (!fs_result('R', SDK(base, CRM_OFF_READ, read_fn)(&got, handle, 0, buf, length))) {
                if (got == length) result = FILE_OK;
                else fs_result('R', UINT32_MAX);
            }
        }
        SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
    } else if ((rc & 0x3fffffu) == 0x202u) {
        result = FILE_MISSING;
    }
    return result;
}

/* A successful commit publishes the backup and replacement together. */
static int preserve_record(uintptr_t base, const char *path, char *backup, size_t size)
{
    for (unsigned i = 0; i < 100; ++i) {
        backup[size - 3] = (char)('0' + i / 10);
        backup[size - 2] = (char)('0' + i % 10);
        uint32_t rc = fs_result('N', SDK(base, CRM_OFF_RENAME, rename_fn)(path, backup));
        if (rc == 0) return 1;
        if ((rc & 0x3fffffu) != 0x402u) break; /* already exists */
    }
    return 0;
}

static int write_and_close(uintptr_t base, uint64_t handle, int64_t offset, const void *buf, size_t length)
{
    const uint32_t flush = 1;
    int ok = !fs_result('W', SDK(base, CRM_OFF_WRITE, write_fn)(handle, offset, buf, length, &flush));
    SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
    return ok;
}

static int stage_record(uintptr_t base, const char *path, const void *buf, size_t length,
                        enum file_result existing, char *backup, size_t backup_size)
{
    if (existing == FILE_ERROR)
        return 0;
    uint64_t handle;
    if (existing != FILE_OK || SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 2) != 0) {
        /* A restored record may be readable but not writable. Retain its exact
         * bytes and put the replacement in the same save-data transaction. */
        if (existing != FILE_MISSING && !preserve_record(base, path, backup, backup_size))
            return 0;
        if (fs_result('C', SDK(base, CRM_OFF_CREATE, create_fn)(path, length)) != 0 ||
            fs_result('O', SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 2)) != 0)
            return 0;
    }
    return write_and_close(base, handle, 0, buf, length);
}

static int commit_mounted(uintptr_t base)
{
    return !fs_result('T', SDK(base, CRM_OFF_COMMIT, commit_fn)(CRM_MOUNT));
}

/* A full save may still have directory entries available. Two empty files
 * encode the gyro level and four switches without allocating file data.
 * Renaming them in the same save transaction keeps subsequent edits atomic. */
#define MARKER_PATH "crmopt:/crm_v1_g0"
enum settings_source { SETTINGS_PRIMARY, SETTINGS_RECOVERY, SETTINGS_MARKERS };

static void marker_path(char *path, char group, unsigned value)
{
    path[sizeof(MARKER_PATH) - 3] = group;
    path[sizeof(MARKER_PATH) - 2] = "0123456789abcdef"[value];
}

static enum file_result find_marker(uintptr_t base, char group, unsigned limit, unsigned *found)
{
    char path[] = MARKER_PATH;
    enum file_result result = FILE_MISSING;
    for (unsigned i = 0; i < limit; ++i) {
        marker_path(path, group, i);
        uint64_t handle;
        uint32_t rc = SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 1);
        if ((rc & 0x3fffffu) == 0x202u) continue;
        if (fs_result('O', rc)) return FILE_ERROR;
        int64_t size;
        rc = SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle);
        SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
        if (fs_result('L', rc)) return FILE_ERROR;
        if (size != 0 || result == FILE_OK) {
            fs_result('V', UINT32_MAX);
            return FILE_ERROR;
        }
        *found = i;
        result = FILE_OK;
    }
    return result;
}

static enum file_result read_markers(uintptr_t base, uint32_t *word)
{
    unsigned level, flags;
    enum file_result result = find_marker(base, 'g', CRM_SENSITIVITY_MAX, &level);
    if (result != FILE_OK) return result;
    result = find_marker(base, 'q', 16, &flags);
    if (result == FILE_MISSING) {
        fs_result('V', UINT32_MAX);
        return FILE_ERROR;
    }
    if (result == FILE_OK) *word = ((level + 1u) << 8) | 16u | flags;
    return result;
}

static int stage_marker(uintptr_t base, char group, unsigned old_value, unsigned new_value, int existing)
{
    char next[] = MARKER_PATH, old[] = MARKER_PATH;
    marker_path(next, group, new_value);
    if (!existing)
        return !fs_result('C', SDK(base, CRM_OFF_CREATE, create_fn)(next, 0));
    if (old_value == new_value) return 1;
    marker_path(old, group, old_value);
    return !fs_result('N', SDK(base, CRM_OFF_RENAME, rename_fn)(old, next));
}

static int stage_markers(uintptr_t base, uint32_t previous, uint32_t merged, int existing)
{
    if (!existing) {
        unsigned flags;
        enum file_result lone = find_marker(base, 'q', 16, &flags);
        if (lone == FILE_OK) fs_result('V', UINT32_MAX);
        if (lone != FILE_MISSING) return 0;
    }
    return stage_marker(base, 'g', crm_sensitivity(previous) - 1, crm_sensitivity(merged) - 1, existing) &&
           stage_marker(base, 'q', previous & 15u, merged & 15u, existing);
}

static enum file_result read_settings(uintptr_t base, uint32_t *word, enum settings_source *source)
{
    uint8_t buf[CRM_SIZE];
    enum file_result result = read_mounted(base, CRM_OPTIONS, buf, sizeof(buf));
    *source = SETTINGS_RECOVERY;
    if (result == FILE_MISSING) {
        *source = SETTINGS_MARKERS;
        result = read_markers(base, word);
        if (result != FILE_MISSING) return result;
        *source = SETTINGS_PRIMARY;
        result = read_mounted(base, CRM_PATH, buf, sizeof(buf));
    }
    if (result == FILE_OK && !crm_parse(buf, word))
        return FILE_INVALID;
    return result;
}

#define BUTTON_PATH "crmopt:/buttons.bin"
#define DEFAULT_BUTTONS {3,1,2,0,4,5,6,7,8,9,10}
static const uint8_t default_buttons[CRM_BUTTON_COUNT] = DEFAULT_BUTTONS;
uint8_t crm_button_bindings[CRM_BUTTON_COUNT] = DEFAULT_BUTTONS;
unsigned crm_buttons_changed = 0x200 | 0x400; /* Y drives the interaction channel, A is spare. */
const uint16_t crm_button_masks[CRM_BUTTON_COUNT] = {
    0x200,0x100,0x800,0x400, 0x40,0x20,0x80,0x10, 0x8000,0x4000,0x1000
};

struct button_record {
    uint8_t magic[4], keys[14]; /* v1 used the last four entries for the D-pad */
};

static void cache_buttons(const uint8_t *keys)
{
    crm_buttons_changed = 0;
    for (unsigned i = 0; i < CRM_BUTTON_COUNT; ++i) {
        crm_button_bindings[i] = keys[i];
        if (keys[i] != i)
            crm_buttons_changed |= crm_button_masks[i];
    }
}

static enum file_result validate_buttons(struct button_record *r)
{
    if (r->magic[0] != 'C' || r->magic[1] != 'R' || r->magic[2] != 'B' ||
        (r->magic[3] != 1 && r->magic[3] != 2))
        return FILE_INVALID;
    unsigned seen = 0;
    unsigned count = r->magic[3] == 1 ? 14 : CRM_BUTTON_COUNT;
    for (unsigned i = 0; i < count; ++i) {
        unsigned key = r->keys[i];
        if (key >= count || (seen & (1u << key))) return FILE_INVALID;
        seen |= 1u << key;
    }
    if (r->magic[3] == 1) {
        /* Remove the four locked directions from the old permutation cycles.
         * All direct bindings between the ten original editable keys survive. */
        for (unsigned i = 0; i < 10; ++i)
            while (r->keys[i] >= 10) r->keys[i] = r->keys[r->keys[i]];
        r->keys[CRM_INVENTORY] = CRM_INVENTORY;
        r->keys[11] = r->keys[12] = r->keys[13] = 0;
        r->magic[3] = 2;
    }
    return FILE_OK;
}

/* If this save cannot allocate a new file, extend its existing settings record.
 * The game's own files and all bytes preceding our trailer remain untouched.
 * The first eight settings bytes retain their legacy format and checksum. */
struct button_trailer {
    uint8_t tag[4];
    struct button_record record;
};

static enum file_result settings_buttons(uintptr_t base, struct button_record *r, int write)
{
    uint64_t handle;
    uint32_t rc = fs_result('O', SDK(base, CRM_OFF_OPEN, open_fn)(&handle, CRM_PATH, write ? 3 : 1));
    if (rc) return (rc & 0x3fffffu) == 0x202u ? FILE_MISSING : FILE_ERROR;
    int64_t size;
    size_t got;
    uint32_t previous;
    uint8_t header[CRM_SIZE];
    struct button_trailer trailer;
    enum file_result result = FILE_ERROR;
    if (fs_result('L', SDK(base, CRM_OFF_GETSZ, getsz_fn)(&size, handle))) goto done;
    if (size < CRM_SIZE) { result = FILE_MISSING; goto done; }
    if (fs_result('R', SDK(base, CRM_OFF_READ, read_fn)(&got, handle, 0, header, sizeof(header)))) goto done;
    if (got != sizeof(header)) { fs_result('R', UINT32_MAX); goto done; }
    if (!crm_parse(header, &previous)) { result = FILE_MISSING; goto done; }
    int64_t position = size;
    if (size >= (int64_t)(sizeof(header) + sizeof(trailer))) {
        int64_t end = size - (int64_t)sizeof(trailer);
        if (fs_result('R', SDK(base, CRM_OFF_READ, read_fn)(&got, handle, end, &trailer, sizeof(trailer)))) goto done;
        if (got != sizeof(trailer)) { fs_result('R', UINT32_MAX); goto done; }
        if (trailer.tag[0]=='C' && trailer.tag[1]=='B' && trailer.tag[2]=='T' && trailer.tag[3]==1) {
            position = end;
            if (!write) {
                *r = trailer.record;
                result = validate_buttons(r);
                goto done;
            }
        }
    }
    if (!write) { result = FILE_MISSING; goto done; }
    if (position == size) {
        if (size > INT64_MAX - (int64_t)sizeof(trailer) ||
            fs_result('S', SDK(base, CRM_OFF_SETSZ, setsz_fn)(handle, size + (int64_t)sizeof(trailer)))) goto done;
    }
    trailer = (struct button_trailer){.tag={'C','B','T',1}, .record=*r};
    return write_and_close(base, handle, position, &trailer, sizeof(trailer)) ? FILE_OK : FILE_ERROR;
done:
    SDK(base, CRM_OFF_CLOSE, close_fn)(handle);
    return result;
}

static enum file_result read_buttons(uintptr_t base, struct button_record *r, int *embedded)
{
    enum file_result result = read_mounted(base, BUTTON_PATH, r, sizeof(*r));
    *embedded = 0;
    if (result == FILE_MISSING) {
        result = settings_buttons(base, r, 0);
        *embedded = result == FILE_OK || result == FILE_INVALID;
        return result;
    }
    return result == FILE_OK ? validate_buttons(r) : result;
}

static int crm_do_load(uintptr_t base, const crm_uid *uid, uint32_t *word, int changing, int *keys_ready)
{
    if (!mount_options(base, uid, changing))
        return 0;
    enum settings_source source;
    enum file_result result = read_settings(base, word, &source);
    struct button_record buttons;
    int embedded;
    enum file_result keys = read_buttons(base, &buttons, &embedded);
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    *keys_ready = keys != FILE_ERROR;
    if (*keys_ready)
        cache_buttons(keys == FILE_OK ? buttons.keys : default_buttons);
    return result != FILE_ERROR;
}

/* Replace just the fields edited by this user. If the original cannot be
 * updated, discard the transaction before writing a separate settings record.
 * An existing valid settings.bin may also contain the button binding trailer. */
static void save_options(uintptr_t base, const crm_uid *uid)
{
    for (enum settings_source attempt = SETTINGS_PRIMARY; attempt <= SETTINGS_MARKERS; ++attempt) {
        if (!mount_options(base, uid, 1)) return;
        enum settings_source source;
        uint32_t previous = CRM_DEF;
        enum file_result result = read_settings(base, &previous, &source);
        if (source > attempt) attempt = source;
        uint32_t merged = (previous & ~pending_settings) | (crm_settings_word & pending_settings) | 16u;
        int staged = 0;
        if (result != FILE_ERROR && attempt == SETTINGS_MARKERS && source != SETTINGS_RECOVERY) {
            staged = stage_markers(base, previous, merged, source == SETTINGS_MARKERS);
        } else if (result != FILE_ERROR && attempt != SETTINGS_MARKERS) {
            uint8_t buf[CRM_SIZE];
            crm_build(buf, merged);
            const char *path = attempt == SETTINGS_PRIMARY ? CRM_PATH : CRM_OPTIONS;
            if (attempt != source) result = FILE_MISSING;
            if (result == FILE_OK) {
                uint64_t handle;
                if (!fs_result('O', SDK(base, CRM_OFF_OPEN, open_fn)(&handle, path, 2)))
                    staged = write_and_close(base, handle, 0, buf, sizeof(buf));
            } else {
                char backup[] = "crmopt:/settings.bad00";
                staged = stage_record(base, path, buf, sizeof(buf), result, backup, sizeof(backup));
            }
        }
        int saved = staged && commit_mounted(base);
        SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
        if (saved) {
            crm_settings_word = merged;
            pending_settings = 0;
            return;
        }
        if (staged || result == FILE_ERROR || source == SETTINGS_RECOVERY) break;
        /* Only the reported allocation failure warrants zero-data storage. */
        if (attempt == SETTINGS_RECOVERY &&
            (settings_error.stage != 'C' || (settings_error.code & 0x3fffffu) != 0x3c02u)) break;
    }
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

static const char recovery_paths[][sizeof("crmopt:/quickslots0.bin")] = {
    "crmopt:/quickslots0.bin", "crmopt:/quickslots1.bin", "crmopt:/quickslots2.bin"
};

static enum file_result read_shortcuts(uintptr_t base, unsigned bank, struct shortcut_record *r,
                                       int *using_recovery)
{
    enum file_result result = read_mounted(base, recovery_paths[bank], r, sizeof(*r));
    *using_recovery = result != FILE_MISSING;
    if (!*using_recovery)
        result = read_mounted(base, shortcut_path(bank), r, sizeof(*r));
    if (result == FILE_OK && (r->magic[0] != 'C' || r->magic[1] != 'R' ||
        r->magic[2] != 'S' || r->magic[3] != 1 || r->checksum != shortcut_checksum(r)))
        result = FILE_INVALID;
    if (result == FILE_MISSING || result == FILE_INVALID)
        *r = (struct shortcut_record){.magic = {'C', 'R', 'S', 1}};
    return result;
}

static void cache_shortcuts(const crm_uid *uid, unsigned bank, const struct shortcut_record *r)
{
    shortcut_uid = *uid;
    shortcut_bank = bank;
    shortcuts = *r;
    shortcuts_loaded = 1;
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
    if (SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid) != 0)
        return 0;
    int using_recovery;
    enum file_result result = read_shortcuts(base, bank, &fresh, &using_recovery);
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    if (result == FILE_ERROR)
        return 0;
    cache_shortcuts(&uid, bank, &fresh);
    return 1;
}

/* Bindings belong to one save user and one campaign. Resolve that user once
 * for a complete HUD or case snapshot, including the failure/empty case. */
void crm_shortcut_profile(uintptr_t base, unsigned profile, uint16_t ids[CRM_SHORTCUT_SLOTS])
{
    int loaded = profile < CRM_SHORTCUT_PROFILES && load_shortcuts(base, profile / 3);
    for (unsigned i = 0; i < CRM_SHORTCUT_SLOTS; ++i) {
        unsigned value = loaded ? shortcuts.slots[profile % 3][i] : 0;
        ids[i] = value ? (uint16_t)(value - 1) : CRM_SHORTCUT_EMPTY;
    }
}

unsigned crm_shortcut_get(uintptr_t base, unsigned profile, unsigned slot)
{
    if (profile >= CRM_SHORTCUT_PROFILES || slot >= CRM_SHORTCUT_SLOTS || !load_shortcuts(base, profile / 3))
        return CRM_SHORTCUT_EMPTY;
    uint16_t encoded = shortcuts.slots[profile % 3][slot];
    return encoded ? (unsigned)encoded - 1u : CRM_SHORTCUT_EMPTY;
}

/* Return whether the record changed. An item can occupy only one slot per profile. */
static int assign_shortcut(struct shortcut_record *r, unsigned row, unsigned slot, uint16_t encoded)
{
    if (r->slots[row][slot] == encoded)
        return 0;
    if (encoded) {
        for (unsigned i = 0; i < CRM_SHORTCUT_SLOTS; ++i)
            if (r->slots[row][i] == encoded)
                r->slots[row][i] = 0;
    }
    r->slots[row][slot] = encoded;
    return 1;
}

enum shortcut_update { UPDATE_FAILED, UPDATE_SAVED, RETRY_RECOVERY_PATH };

static enum shortcut_update update_shortcut_bank(uintptr_t base, unsigned profile, unsigned slot,
                                                  uint16_t encoded, int retry, struct shortcut_record *next)
{
    unsigned bank = profile / 3;
    int using_recovery;
    enum file_result result = read_shortcuts(base, bank, next, &using_recovery);
    if (result == FILE_ERROR)
        return UPDATE_FAILED;
    if (!assign_shortcut(next, profile % 3, slot, encoded) && result == FILE_OK)
        return UPDATE_SAVED;
    next->checksum = shortcut_checksum(next);
    const char *path = using_recovery || retry ? recovery_paths[bank] : shortcut_path(bank);
    if (retry && !using_recovery)
        result = FILE_MISSING; /* Loaded the original. The new path does not exist yet. */
    char backup[] = "crmopt:/shortcuts0.bad00";
    backup[sizeof("crmopt:/shortcuts") - 1] = (char)('0' + bank);
    if (!stage_record(base, path, next, sizeof(*next), result, backup, sizeof(backup)))
        return using_recovery || retry ? UPDATE_FAILED : RETRY_RECOVERY_PATH;
    return commit_mounted(base) ? UPDATE_SAVED : UPDATE_FAILED;
}

int crm_shortcut_set(uintptr_t base, unsigned profile, unsigned slot, unsigned item_id)
{
    crm_uid uid;
    if (profile >= CRM_SHORTCUT_PROFILES || slot >= CRM_SHORTCUT_SLOTS ||
        item_id > CRM_SHORTCUT_EMPTY || !base || !crm_get_uid(base, &uid))
        return 0;
    if (SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid) != 0) {
        if (SDK(base, CRM_OFF_ENSURE, ensure_fn)(&uid) != 0 ||
            SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid) != 0)
            return 0;
    }
    struct shortcut_record next;
    uint16_t encoded = (uint16_t)(item_id + 1u);
    enum shortcut_update update = update_shortcut_bank(base, profile, slot, encoded, 0, &next);
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    /* Discard any partial write/rename before reading the original again.
     * A recovery file supersedes only this bank, and only after its commit. */
    if (update == RETRY_RECOVERY_PATH && SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid) == 0) {
        update = update_shortcut_bank(base, profile, slot, encoded, 1, &next);
        SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    }
    if (update == UPDATE_SAVED)
        cache_shortcuts(&uid, profile / 3, &next);
    else
        shortcuts_loaded = 0;
    return update == UPDATE_SAVED;
}

static void settings_for_uid(uintptr_t base, const crm_uid *uid, int changing)
{
    static unsigned retry_after;
    if (!crm_uid_eq(&crm_cached_uid, uid)) {
        crm_cached_uid = *uid;
        crm_settings_word = CRM_DEF;
        pending_settings = 0;
        cache_buttons(default_buttons);
        crm_have_uid = 0;
        retry_after = 0;
    }
    if (crm_have_uid)
        return;
    if (!changing && retry_after) {
        --retry_after;
        return;
    }
    uint32_t word = CRM_DEF;
    int keys_ready;
    if (!crm_do_load(base, uid, &word, changing, &keys_ready)) {
        retry_after = 60;
        return;
    }
    crm_settings_word = (word & ~pending_settings) | (crm_settings_word & pending_settings) | 16u;
    crm_have_uid = keys_ready;
    if (!keys_ready) retry_after = 60;
}

void crm_settings_load(uintptr_t base)
{
    crm_uid uid;

    if (!base)
        return;
    if (!crm_get_uid(base, &uid))
        return;
    settings_for_uid(base, &uid, 0);
}

/* Settings 0..4 are switches. Setting 5 uses -1/+1 for the arrows and
 * zero for Confirm, which cycles back to 1 after the last level. */
int crm_settings_change(uintptr_t base, unsigned setting, int step)
{
    crm_uid uid;
    int have = 0;

    if (setting > 5 || setting == 4)
        return 0;
    if (base != 0 && crm_get_uid(base, &uid))
        have = 1;
    if (have) settings_for_uid(base, &uid, 1);
    else if (!crm_uid_zero(&crm_cached_uid)) {
        /* A pre-login edit belongs to this session. Do not carry it into the
         * next signed-in account, even if the same account signs in again. */
        crm_cached_uid = (crm_uid){0};
        crm_have_uid = 0;
        pending_settings = 0;
        crm_settings_word = CRM_DEF;
        cache_buttons(default_buttons);
    }
    uint32_t next = crm_settings_word;
    if (setting == 5) {
        int current = (int)crm_sensitivity(crm_settings_word);
        int level = step ? current + step : current % CRM_SENSITIVITY_MAX + 1;
        if (level < 1 || level > CRM_SENSITIVITY_MAX)
            return 0;
        next = (next & ~0xf00u) | ((uint32_t)level << 8);
    } else {
        next ^= 1u << setting;
    }
    crm_settings_word = next;
    pending_settings |= setting == 5 ? 0xf00u : 1u << setting;
    settings_error = (struct save_error){'U', 0};
    if (have) {
        active_error = &settings_error;
        save_options(base, &uid);
        active_error = NULL;
    }
    return 1;
}

/* Read the on-disk permutation before swapping so a failed write or a user
 * change never publishes a partial mapping. COUNT selects Restore Defaults. */
int crm_change_button(uintptr_t base, unsigned action, unsigned physical)
{
    crm_uid uid;
    button_error = (struct save_error){'U', 0};
    if (action == CRM_SPARE || action > CRM_BUTTON_COUNT || physical >= CRM_BUTTON_COUNT ||
        !base || !crm_get_uid(base, &uid)) return 0;
    active_error = &button_error;
    int ok = 0;
    if (fs_result('M', SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid)) != 0) {
        if (fs_result('E', SDK(base, CRM_OFF_ENSURE, ensure_fn)(&uid)) != 0 ||
            fs_result('M', SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid)) != 0) goto done;
    }
    struct button_record r;
    int embedded;
    enum file_result result = read_buttons(base, &r, &embedded);
    if (result != FILE_ERROR) {
        if (action == CRM_BUTTON_COUNT || result != FILE_OK)
            r = (struct button_record){.magic={'C','R','B',2}, .keys=DEFAULT_BUTTONS};
        if (action < CRM_BUTTON_COUNT) {
            unsigned old = r.keys[action];
            for (unsigned i = 0; i < CRM_BUTTON_COUNT; ++i)
                if (r.keys[i] == physical) { r.keys[i] = old; break; }
            r.keys[action] = physical;
        }
        if (embedded) {
            ok = settings_buttons(base, &r, 1) == FILE_OK && commit_mounted(base);
        } else {
            char backup[] = "crmopt:/buttons.bad00";
            int staged = stage_record(base, BUTTON_PATH, &r, sizeof(r), result, backup, sizeof(backup));
            /* Retry only allocation/write on an absent file. A failed commit or
             * an unreadable original must never publish a substitute mapping. */
            if (!staged && result == FILE_MISSING) {
                struct save_error original_error = button_error;
                SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
                if (fs_result('M', SDK(base, CRM_OFF_MOUNT, mount_fn)(CRM_MOUNT, &uid))) goto done;
                enum file_result extended = settings_buttons(base, &r, 1);
                if (extended == FILE_MISSING) button_error = original_error;
                staged = extended == FILE_OK;
            }
            ok = staged && commit_mounted(base);
        }
    }
    SDK(base, CRM_OFF_UNMOUNT, unmount_fn)(CRM_MOUNT);
    if (ok) cache_buttons(r.keys);
done:
    active_error = NULL;
    return ok;
}
