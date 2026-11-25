#include <stddef.h>
#include <stdint.h>
#include "campaign.h"

/* Wep_LoadData first fills the weapon arena with its DAS. Its second request
 * reads the REL immediately after that data; the game's linker then writes
 * its three callbacks into the REL header. Keep only unbound source bytes. */
enum { FILES = 0xb26168, ARENA = 0x124f088, ARENA_END = 0x124f090,
       ARENA_BYTES = 0x175800, MAX_REL = 48 * 1024, CACHE_BYTES = 1024 * 1024 };
static struct Rel {
    unsigned short id;
    unsigned verified;
    uint32_t offset, size;
} entries[64];
static uint8_t bytes[CACHE_BYTES] __attribute__((aligned(16)));
static unsigned count, used, cursor, actor_key;
static uint32_t last_frame;
static uintptr_t last_game;
int crm_quick_loading_here(void);

/* RE4 1.0.2 file IDs from all five stock weapon tables, and fingerprints of
 * the corresponding unbound RomFS files. Known files may serve the very
 * first equip. A replacement must first match the native loader's output. */
static const struct {
    uint16_t id, size;
    uint64_t hash;
} stock[] = {
    { 8, 24864, 0xab5f6e31cbdf16d1ULL },
    { 10, 35152, 0xdca47feec3d10862ULL },
    { 36, 26272, 0xbe7bb220c9a964b6ULL },
    { 70, 26688, 0x259a2cf9f74bbc49ULL },
    { 103, 23272, 0x38226b684790f062ULL },
    { 110, 27224, 0x60b49c70037170e3ULL },
    { 112, 19536, 0xd813711026b72a16ULL },
    { 114, 26792, 0xfb04014cf3be9067ULL },
    { 116, 14976, 0x02ea5f85536e9118ULL },
    { 120, 20736, 0x4509338b6ed164f7ULL },
    { 126, 20824, 0xb44dc150f7de1803ULL },
    { 133, 22920, 0x1d69bb48b9471698ULL },
    { 135, 23432, 0x131051f0a01cf45fULL },
    { 137, 24760, 0xf53fa020358567caULL },
    { 139, 25344, 0x07bf6bd441c1e53aULL },
    { 143, 25896, 0xfb5c4dff640fecd6ULL },
    { 145, 31528, 0xb45b6804e1c125ddULL },
    { 162, 7072, 0x74c0c27d0b58ba5eULL },
    { 175, 26792, 0xdd9b93898577370bULL },
    { 179, 22936, 0x0dd3d15a5b1cbee3ULL },
    { 196, 20184, 0x62fa7dcd0967461fULL },
    { 205, 7056, 0x49bf4dc54ae92a84ULL },
    { 207, 6872, 0xcf4ee5148b4136a5ULL },
    { 209, 7112, 0xb4b049da2c400015ULL },
    { 211, 6960, 0xb4248ed803f8b03bULL },
    { 213, 25256, 0xec568e050e964292ULL },
    { 215, 27248, 0x282ecdcfa5618e58ULL },
    { 217, 19936, 0xaac860f16f41e202ULL },
    { 219, 27232, 0xec828dd6b2ea4fe4ULL },
    { 221, 22616, 0x5731680cc981299dULL },
    { 223, 22880, 0x4b3e9f319012fc9eULL },
    { 225, 25064, 0xbd9213f9c3949ae0ULL },
    { 227, 24088, 0x7f0b6444397e5363ULL },
    { 250, 22616, 0xd5741c164fb6d38dULL },
    { 253, 19416, 0x81d0a08a169bb12eULL },
    { 256, 26232, 0x6cd3b2cd2bfcdc34ULL },
    { 258, 32104, 0x3e729204ccf20873ULL },
    { 260, 27000, 0x0b93cfad2e942397ULL },
    { 269, 28824, 0x396f84c8c755aa91ULL },
    { 321, 24648, 0xfe3aed875f9dbe22ULL },
};

static int is_stock(unsigned id, const uint8_t *data, unsigned size)
{
    for (unsigned j = 0; j < sizeof stock / sizeof stock[0]; ++j) {
        if (stock[j].id != id || stock[j].size != size)
            continue;
        uint64_t hash = 14695981039346656037ULL;
        for (unsigned i = 0; i < size; ++i)
            hash = (hash ^ data[i]) * 1099511628211ULL;
        return hash == stock[j].hash;
    }
    return 0;
}

static struct Rel *find_rel(unsigned id)
{
    for (unsigned i = 0; i < count; ++i)
        if (entries[i].id == id)
            return &entries[i];
    return 0;
}

static int arena_fits(uintptr_t main, uintptr_t arena, uintptr_t dest, unsigned size)
{
    uintptr_t end = *(const uintptr_t *)(main + ARENA_END);
    return arena && arena == *(const uintptr_t *)(main + ARENA) &&
           end > arena && end - arena == ARENA_BYTES && dest >= arena &&
           dest <= end && size <= end - dest;
}

static struct Rel *add_rel(unsigned id)
{
    if (!id || id > 0xffff || count == sizeof entries / sizeof entries[0])
        return 0;
    struct Rel *entry = &entries[count++];
    entry->id = (uint16_t)id;
    return entry;
}

static int valid_size(unsigned size)
{
    return size >= 0x60 && size <= MAX_REL;
}

static int lookup_path(uintptr_t main, unsigned id, char *path)
{
    const uintptr_t files = *(const uintptr_t *)(main + FILES);
    if (files < main || files > main + 0xb26000 || id > 0x1000)
        return 0;
    uintptr_t name = *(const uintptr_t *)(files + 16u * id);
    if (name < main || name > main + 0xb26000)
        return 0;
    const char *text = (const char *)name;
    const char prefix[] = "rel/wep";
    for (unsigned i = 0; i < 7; ++i)
        if (text[i] != prefix[i])
            return 0;
    if (text[7] < '0' || text[7] > '9' || text[8] < '0' || text[8] > '9' ||
        text[9] != '.' || text[10] != 'r' || text[11] != 'e' || text[12] != 'l' || text[13])
        return 0;
    __builtin_memcpy(path, "Contents:/bio4/", 15);
    __builtin_memcpy(path + 15, text, 14);
    return 1;
}

/* Game-thread field tick. Up to one small file is read per distinct frame.
 * Consult the actor's own table, including alternate scope/stock variants.
 * Aliases across actors and variants share a cache entry by file ID. */
void crm_shortcut_asset_tick(uintptr_t main)
{
    const uint8_t *game = *(const uint8_t *const *)(main + 0xb1ae08);
    if (!crm_has_weapon_controls(crm_campaign(game)) || !crm_player_controls_available(game))
        return;
    unsigned frame = *(const uint32_t *)(game + 0x5380), actor = game[0x503c];
    if (last_game == (uintptr_t)game && last_frame == frame)
        return;
    last_frame = frame;
    last_game = (uintptr_t)game;
    if (actor_key != actor + 1) {
        actor_key = actor + 1;
        cursor = 0;
    }
    const unsigned tables[] = {0xb288c0, 0, 0xb288b8, 0xb288c8, 0xb288d0, 0xb288d8};
    if (actor >= sizeof tables / sizeof tables[0] || !tables[actor] || cursor == 49)
        return;
    uintptr_t table = *(const uintptr_t *)(main + tables[actor]);
    if (table < main || table > main + 0xb26000)
        return;
    while (cursor < 49) {
        const uint16_t *row = (const uint16_t *)(table + cursor++ * 8);
        unsigned id = row[1];
        if (!row[0] || !id || find_rel(id))
            continue;
        struct Rel *entry = add_rel(id);
        char path[32];
        if (!entry || !lookup_path(main, id, path))
            return;
        uint64_t handle = 0;
        if (((unsigned (*)(uint64_t *, const char *, int))(main + 0x654810))(&handle, path, 1))
            return;
        int64_t size = 0;
        size_t n = 0;
        if (!((unsigned (*)(int64_t *, uint64_t))(main + 0x654850))(&size, handle) &&
            size >= 0x60 && size <= MAX_REL && (unsigned)size <= CACHE_BYTES - used &&
            !((unsigned (*)(size_t *, uint64_t, int64_t, void *, size_t))(main + 0x654820))
                 (&n, handle, 0, bytes + used, (size_t)size) && n == (size_t)size) {
            entry->offset = used;
            entry->size = (unsigned)size;
            entry->verified = is_stock(id, bytes + used, (unsigned)size);
            used += (unsigned)size;
        }
        ((void (*)(uint64_t))(main + 0x654830))(handle);
        return;
    }
}

/* Only native completions arrive here. An unexpected size or different
 * source disables replay of that file, including in a replaced archive. */
void crm_shortcut_rel_seen(uintptr_t main, unsigned id, uintptr_t dest,
                           unsigned size, uintptr_t arena)
{
    struct Rel *entry = find_rel(id);
    if (!entry || !entry->size)
        return;
    entry->verified = 0;
    if (!valid_size(size) || entry->size != size || !arena_fits(main, arena, dest, size))
        return;
    for (unsigned i = 0; i < size; ++i)
        if (bytes[entry->offset + i] != ((const uint8_t *)dest)[i])
            return;
    entry->verified = 1;
}

unsigned crm_shortcut_rel_copy(uintptr_t main, unsigned id, uintptr_t dest, uintptr_t arena)
{
    if (!crm_quick_loading_here())
        return 0;
    struct Rel *entry = find_rel(id);
    if (!entry || !entry->verified || !arena_fits(main, arena, dest, entry->size))
        return 0;
    ((void *(*)(void *, const void *, size_t))(main + 0x653c90))
        ((void *)dest, bytes + entry->offset, entry->size);
    return entry->size;
}
