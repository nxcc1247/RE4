#include <stddef.h>
#include <stdint.h>

/* RE4 Switch 1.0.2. Main+3558a0 creates the boards and the 0x40-byte
 * piece pool. Main+3553f0 resolves occupancy, including rotated cutouts.
 * Main+355d50 serializes the piece positions when the case closes. */
enum { MAX_WIDTH = 15, MAX_HEIGHT = 8, CELLS = 120, PIECES = 121, FIXED = 255 };

typedef struct {
    uint8_t flags, pad01[7];
    const uint8_t *shape;
    uint8_t pad10[4];
    float center_x, center_y, x, y, depth;
    uint8_t rotation, place, pad2a[6];
    const uint16_t *item;
    void *model;
} CasePiece;

typedef struct {
    uint8_t *cells;
    uint8_t width, height, capacity, pad0b[5];
    CasePiece **slots;
    uint8_t rest[0x38];
} CaseBoard;

typedef struct {
    CaseBoard *normal, *temporary;
    CasePiece *pool;
    uint8_t capacity, pad19[7];
    CasePiece *held, *extra;
    uint8_t pad30[0x28];
    CaseBoard *active;
} CasePlayer;

_Static_assert(sizeof(CasePiece) == 0x40 && offsetof(CasePiece, x) == 0x1c &&
               offsetof(CasePiece, rotation) == 0x28 && offsetof(CasePiece, item) == 0x30,
               "Switch itemPiece layout");
_Static_assert(sizeof(CaseBoard) == 0x50 && offsetof(CaseBoard, slots) == 0x10,
               "Switch pzlBoard layout");
_Static_assert(offsetof(CasePlayer, active) == 0x58, "Switch pzlPlayer layout");

typedef struct {
    uint8_t x0, y0, x1, y1, area, first;
    int8_t dx, dy;
} Footprint;

/* Keep holes and rotation. Only the cells occupied by this label may move. */
static int first_fit(unsigned width, unsigned height, const uint8_t *offsets,
                     uint8_t *output, Footprint *f, uint8_t label)
{
    unsigned count = f->area;
    for (unsigned y = 0; y + f->y1 - f->y0 < height; ++y) {
        for (unsigned x = 0; x + f->x1 - f->x0 < width; ++x) {
            uint8_t *start = output + y * width + x;
            unsigned i = 0;
            while (i < count && !start[offsets[i]])
                ++i;
            if (i != count)
                continue;
            for (i = 0; i < count; ++i)
                start[offsets[i]] = label;
            f->dx = (int8_t)((int)x - f->x0);
            f->dy = (int8_t)((int)y - f->y0);
            return 1;
        }
    }
    return 0;
}

static int plan(unsigned width, unsigned height, const uint8_t *source,
                uint8_t *output, Footprint *pieces)
{
    uint8_t order[PIECES];
    unsigned total = width * height, count = 0;
    for (unsigned i = 0; i < total; ++i) {
        unsigned label = source[i];
        output[i] = label == FIXED ? FIXED : 0;
        if (!label || label == FIXED)
            continue;
        unsigned x = i % width, y = i / width;
        Footprint *f = pieces + label;
        if (!f->area) {
            f->x0 = f->x1 = (uint8_t)x;
            f->y0 = (uint8_t)y;
        }
        if (x < f->x0) f->x0 = (uint8_t)x;
        if (x > f->x1) f->x1 = (uint8_t)x;
        f->y1 = (uint8_t)y;
        ++f->area;
    }
    /* Pool order breaks ties even when the original positions change. */
    for (unsigned id = 1; id <= PIECES; ++id) {
        if (!pieces[id].area)
            continue;
        unsigned i = count++;
        while (i && pieces[order[i-1]].area < pieces[id].area) {
            order[i] = order[i-1];
            --i;
        }
        order[i] = (uint8_t)id;
    }
    /* Each occupied cell contributes one offset. Reuse this exact shape on
     * every retry, including rotated pieces with holes and fixed neighbours. */
    uint8_t offsets[CELLS], used[PIECES + 1] = {0};
    unsigned cells = 0;
    for (unsigned i = 0; i < count; ++i) {
        Footprint *f = &pieces[order[i]];
        f->first = (uint8_t)cells;
        cells += f->area;
    }
    for (unsigned i = 0; i < total; ++i) {
        unsigned id = source[i];
        if (!id || id == FIXED)
            continue;
        const Footprint *f = &pieces[id];
        offsets[f->first + used[id]++] = (uint8_t)(i - f->y0 * width - f->x0);
    }
    unsigned i = 0;
    while (i < count && first_fit(width, height, offsets + pieces[order[i]].first, output, &pieces[order[i]], order[i]))
        ++i;
    if (i == count)
        return 1;

    /* An irregular or full case can defeat greedy packing. Starting from
     * its valid arrangement guarantees each piece at least its old space. */
    __builtin_memcpy(output, source, total);
    for (i = 0; i < count; ++i)
        pieces[order[i]].dx = pieces[order[i]].dy = 0;
    int changed;
    do {
        changed = 0;
        for (i = 0; i < count; ++i) {
            uint8_t id = order[i];
            Footprint *f = &pieces[id];
            int old_x = f->dx, old_y = f->dy;
            const uint8_t *shape = offsets + f->first;
            uint8_t *anchor = output + ((int)f->y0 + old_y) * (int)width + (int)f->x0 + old_x;
            for (unsigned cell = 0; cell < f->area; ++cell)
                anchor[shape[cell]] = 0;
            if (!first_fit(width, height, shape, output, f, id))
                return 0;
            /* The current spot always fits. Every move strictly decreases
             * its row-major index, so rechecking freed gaps terminates. */
            changed |= (f->dx != old_x || f->dy != old_y);
        }
    } while (changed);
    return 1;
}

typedef CasePiece *(*GetPiece)(CaseBoard *, int, int);
typedef void (*ItemInfo)(unsigned, uint16_t *);

/* Button-edge only, called synchronously by the game's inventory task. */
static struct {
    CasePiece pieces[PIECES];
    CasePiece *slots[PIECES];
    uint8_t cells[CELLS];
} shadow;

/* Grid coordinates and occupancy are committed atomically. Only the item
 * model matrix gets this transient offset. The quantity label is projected
 * from that same matrix immediately afterwards by the native draw task. */
typedef struct {
    const uint16_t *item;
    float x, y;
    int8_t dx, dy;
    uint8_t rotation, row;
} CaseSlide;

static struct {
    const CaseBoard *board;
    const CasePiece *pool;
    unsigned count;
    uint64_t started;
    CaseSlide slides[PIECES];
} animation;

static uint64_t case_ticks(void)
{
    uint64_t value;
    __asm__ volatile("mrs %0, cntpct_el0" : "=r"(value));
    return value;
}

void crm_case_animation_end(void)
{
    animation.board = NULL;
}

void crm_case_animate_model(uint8_t *model, const CasePiece *piece, const CaseBoard *board, uintptr_t main)
{
    if (!animation.board || board != animation.board)
        return;
    /* The Switch system counter is 19.2 MHz in both display modes. Start
     * each destination row 12 ms after the preceding one; slide for 360 ms. */
    const unsigned duration = 6912000u, delay = 230400u;
    uint64_t elapsed = case_ticks() - animation.started;
    if (elapsed >= duration + (MAX_HEIGHT-1)*delay) {
        crm_case_animation_end();
        return;
    }
    uintptr_t offset = (uintptr_t)piece - (uintptr_t)animation.pool;
    if (offset >= animation.count*sizeof(CasePiece) || offset % sizeof(CasePiece))
        return;
    const CaseSlide *s = &animation.slides[offset / sizeof(CasePiece)];
    if ((!s->dx && !s->dy) || piece->item != s->item || piece->model != model ||
        piece->place != 1 || piece->rotation != s->rotation || piece->x != s->x || piece->y != s->y)
        return;
    unsigned start = s->row * delay;
    if (elapsed >= start + duration)
        return;
    float t = elapsed > start ? (float)(elapsed - start) / duration : 0.f;
    float remaining = 1.f - t*t*(3.f - 2.f*t);
    float scale = **(const float *const *)(main + 0xb28c50);
    *(float *)(model + 0xa4) -= s->dx * scale * remaining;
    *(float *)(model + 0xa8) += s->dy * scale * remaining;
}

static unsigned pool_label(const CasePlayer *player, const CasePiece *piece)
{
    uintptr_t off = (uintptr_t)piece - (uintptr_t)player->pool;
    if (off >= player->capacity * sizeof(CasePiece) || off % sizeof(CasePiece))
        return 0;
    return 1 + (unsigned)(off / sizeof(CasePiece));
}

static int can_move(const CasePiece *piece, ItemInfo info)
{
    uint16_t descriptor[4] = {0};
    info(*piece->item, descriptor);
    switch (descriptor[1] & 0xff) {
    case 1: case 2: case 3: case 6: case 9:
        return 1; /* gun, ammunition, grenade, recovery item or gun attachment */
    default:
        return 0; /* Includes Assignment Ada's parasite sample (type 14). */
    }
}

static int sort_board(CasePlayer *player, CaseBoard *board, GetPiece at, ItemInfo info)
{
    if (!player || !board || board != player->normal || board != player->active ||
        player->held || player->extra || !player->pool || !board->slots || !board->cells ||
        !board->capacity || board->capacity > PIECES || player->capacity != board->capacity)
        return 0;
    const unsigned w = board->width, h = board->height, n = w * h;
    if (!((w == 10 && h == 6) || (w == 11 && h == 7) ||
          (w == 12 && h == 8) || (w == MAX_WIDTH && h == MAX_HEIGHT)))
        return 0;

    uint8_t expected_area[PIECES + 1] = {0}, actual_area[PIECES + 1] = {0};
    uint8_t movable[PIECES + 1] = {0};
    for (unsigned s = 0; s < board->capacity; ++s) {
        CasePiece *p = board->slots[s];
        shadow.slots[s] = NULL;
        if (!p)
            continue;
        unsigned id = pool_label(player, p);
        if (!id || expected_area[id] || !(p->flags & 1) || p->place != 1 ||
            !p->shape || !p->item || p->rotation > 7)
            return 0;
        unsigned area = (unsigned)p->shape[0] * p->shape[1];
        if (!area || area > 64) /* Native mask at +0x10 ends before metadata at +0x50. */
            return 0;
        for (unsigned i = 0; i < area; ++i)
            expected_area[id] += p->shape[12+i] == '1';
        if (!expected_area[id])
            return 0;
        movable[id] = (uint8_t)can_move(p, info);
        shadow.pieces[id-1] = *p;
        shadow.slots[s] = &shadow.pieces[id-1];
    }

    uint8_t original[CELLS], source[CELLS], target[CELLS];
    for (unsigned i = 0; i < n; ++i) {
        uint8_t flags = board->cells[i];
        if (flags & ~(1u | 0x80u))
            return 0;
        CasePiece *p = at(board, (int)(i % w), (int)(i / w));
        unsigned id = p ? pool_label(player, p) : 0;
        if ((p && (!id || !expected_area[id])) || !!(flags & 1) != !!p)
            return 0;
        original[i] = (uint8_t)id;
        source[i] = id && !movable[id] ? FIXED : (uint8_t)id;
        if (id) ++actual_area[id];
    }
    for (unsigned id = 1; id <= player->capacity; ++id)
        if (actual_area[id] != expected_area[id])
            return 0;

    Footprint footprints[PIECES + 1] = {0};
    if (!plan(w, h, source, target, footprints))
        return 0;
    int changed = 0;
    for (unsigned id = 1; id <= player->capacity; ++id) {
        if (footprints[id].dx || footprints[id].dy) {
            shadow.pieces[id-1].x += footprints[id].dx;
            shadow.pieces[id-1].y += footprints[id].dy;
            changed = 1;
        }
    }
    if (!changed)
        return 0;

    CaseBoard copy = *board;
    copy.cells = shadow.cells;
    copy.slots = shadow.slots;
    /* Bypass getPiece's occupancy-bit fast exit on the copy, so validation
     * also detects accidental intrusion into any planned empty square. */
    __builtin_memset(copy.cells, 1, n);
    for (unsigned i = 0; i < n; ++i) {
        unsigned id = target[i] == FIXED ? original[i] : target[i];
        CasePiece *expected = id ? &shadow.pieces[id-1] : NULL;
        if (at(&copy, (int)(i % w), (int)(i / w)) != expected)
            return 0;
    }
    /* No callbacks or yield after this point. The native save path updates
     * the two position bytes on close; counts, ammo and equipment stay intact. */
    for (unsigned id = 1; id <= player->capacity; ++id) {
        const Footprint *f = &footprints[id];
        CaseSlide *s = &animation.slides[id-1];
        s->dx = f->dx;
        s->dy = f->dy;
        if (s->dx || s->dy) {
            CasePiece *p = &player->pool[id-1];
            s->item = p->item;
            s->rotation = p->rotation;
            s->row = (uint8_t)(f->y0 + s->dy);
            s->x = p->x = shadow.pieces[id-1].x;
            s->y = p->y = shadow.pieces[id-1].y;
        }
    }
    for (unsigned i = 0; i < n; ++i)
        board->cells[i] = (board->cells[i] & ~1u) | (target[i] != 0);
    animation.pool = player->pool;
    animation.count = player->capacity;
    animation.started = case_ticks();
    animation.board = board;
    return 1;
}

int crm_case_sort(uintptr_t player, uintptr_t board, uintptr_t main)
{
    return sort_board((CasePlayer *)player, (CaseBoard *)board,
                      (GetPiece)(main + 0x3553f0), (ItemInfo)(main + 0x2970d0));
}
