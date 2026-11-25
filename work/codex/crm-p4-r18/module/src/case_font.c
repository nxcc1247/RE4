#include "case_font.h"
#include <stddef.h>

enum { ENGLISH_ATLAS = 0x0f000001, CELL = 64, CAPITAL_HEIGHT = 35, TOP_BEARING = 14 };
enum { SPACE, BUTTON_B = 176, BUTTON_A = 178 };

/* Field order of MessageFont and MSG_QUE at retail draw(), main+2b2a30.
 * The latter's flag is used when the game fades its regular messages. */
typedef struct {
    uint32_t flags, reserved;
    void *tpl;
    uint8_t sheets[0xe0];
    const int8_t *bearings;
    uint16_t texture_width, texture_height;
    uint8_t cell_width, cell_height, padding[2];
} Font;

typedef struct {
    int16_t x, y;
    uint16_t character;
    uint8_t width, height;
    uint32_t color;
    uint32_t padding;
    const Font *font;
    uint8_t visible;
} Glyph;

_Static_assert(sizeof(Font) == 0x100 && offsetof(Font,bearings) == 0xf0, "MessageFont layout");
_Static_assert(sizeof(Glyph) == 0x20 && offsetof(Glyph,visible) == 0x18, "MSG_QUE layout");

static uint32_t word(const uint8_t *p)
{
    uint32_t value;
    __builtin_memcpy(&value,p,sizeof(value));
    return value;
}

static uint64_t offset64(const uint8_t *p)
{
    uint64_t value;
    __builtin_memcpy(&value,p,sizeof(value));
    return value;
}

static struct {
    Font font;
    _Alignas(8) uint8_t file[4096];
    _Alignas(8) uint8_t palette[512];
    unsigned tpl_offset, tpl_length, metrics_offset;
    int read_attempted;
    uintptr_t dds;
    uint32_t handle;
    uint32_t retry_delay;
} western;

/* Switch common_p.fnt contains one TPL descriptor, not its texture pixels.
 * MessageFont::create relocates offsets and GX tags image references in place.
 * Only hand that constructor a fresh mutable copy of the validated descriptor. */
static int read_font(uintptr_t main)
{
    typedef unsigned (*Open)(uint64_t *,const char *,int);
    typedef unsigned (*Read)(size_t *,uint64_t,int64_t,void *,size_t);
    typedef unsigned (*Size)(int64_t *,uint64_t);
    typedef void (*Close)(uint64_t);
    if (western.read_attempted) return western.tpl_length != 0;
    western.read_attempted = 1;
    uint64_t file;
    if (((Open)(main+0x654810))(&file,"Contents:/bio4/font/common_p.fnt",1)) return 0;
    int64_t length = 0;
    size_t got = 0;
    if (!((Size)(main+0x654850))(&length,file) && length >= 128 && length <= sizeof(western.file))
        ((Read)(main+0x654820))(&got,file,0,western.file,(size_t)length);
    ((Close)(main+0x654830))(file);
    if (got != (size_t)length || got < 128) return 0;

    unsigned start = word(western.file), metrics = word(western.file+4);
    if (start < 8 || start > metrics || metrics > got || got-metrics < 2*(BUTTON_A+1)) return 0;
    unsigned size = metrics-start;
    if (size < 0x50 || size > sizeof(western.palette)) return 0;
    const uint8_t *tpl = western.file+start;
    uint64_t rows = offset64(tpl+8);
    if (word(tpl) != 0x12345678 || word(tpl+4) != 1 || rows > size-16) return 0;
    uint64_t header = offset64(tpl+rows), lut = offset64(tpl+rows+8);
    if (header > size-0x28 || lut > size-16) return 0;
    uint64_t image = offset64(tpl+header+8), colors = offset64(tpl+lut+8);
    if (image > size-8 || colors > size-8 || tpl[header+0x27] || tpl[lut+2] ||
        word(tpl+image) != ENGLISH_ATLAS || word(tpl+image+4) != 0) return 0;
    western.tpl_offset = start;
    western.metrics_offset = metrics;
    western.tpl_length = size;
    return 1;
}

static uintptr_t atlas_record(uintptr_t main, int *free_slot)
{
    const uint8_t *table = (const uint8_t *)(main+0x11829b0);
    *free_slot = 0;
    for (unsigned i = 0; i < 64; ++i) {
        const uint8_t *row = table+16*i;
        unsigned id = word(row+8);
        if (id == UINT32_MAX) *free_slot = 1;
        if (id != ENGLISH_ATLAS) continue;
        *free_slot = 0;  /* The engine can already have an async load in flight. */
        const uint8_t *pack = (const uint8_t *)(uintptr_t)offset64(row);
        if (!pack || row[14] || !word(pack+4) || word(pack+4) > 16) return 0;
        uintptr_t entry = (uintptr_t)offset64(pack+8);
        if (entry <= (uintptr_t)pack || entry-(uintptr_t)pack > 0x10000) return 0;
        return entry;
    }
    return 0;
}

static const Font *english_font(uintptr_t main)
{
    /* Western languages normally already have this exact font loaded. */
    const Font *game = (const Font *)(main+0x124fab0);
    if ((game->flags & 1) && game->bearings && game->cell_width == CELL &&
        game->cell_height == CELL && game->texture_width == 2048 && game->texture_height == 768)
        return game;

    if (!read_font(main)) return NULL;
    int free_slot;
    uintptr_t record = atlas_record(main,&free_slot);
    if (!record) {
        if (!free_slot) return NULL;
        if (western.retry_delay) { --western.retry_delay; return NULL; }
        western.retry_delay = 90;
        /* The western UI atlas is 98 KiB on disk. Match the common font's
         * native load group (zero), check readiness before constructing it. */
        ((void (*)(void *,unsigned,unsigned))(main+0x24c310))(NULL,ENGLISH_ATLAS,0);
        record = atlas_record(main,&free_slot);
        if (!record) return NULL;
    }
    western.retry_delay = 0;
    unsigned handle = word((const uint8_t *)record+4);
    if (western.dds == record && handle != UINT32_MAX && western.handle == handle)
        return &western.font;
    for (unsigned i = 0; i < western.tpl_length; ++i)
        western.palette[i] = western.file[western.tpl_offset+i];
    typedef void (*Create)(Font *,int,int,void *,const void *);
    ((Create)(main+0x2affa0))(&western.font,CELL,CELL,western.palette,
                             western.file+western.metrics_offset);
    western.dds = record;
    western.handle = word((const uint8_t *)record+4);
    return western.handle == UINT32_MAX ? NULL : &western.font;
}

/* Native common_p indices, verified against the mounted Western UI atlas. */
static unsigned next_glyph(const char **p)
{
    const char *text = *p;
    unsigned c = (unsigned char)*text;
    *p = text+1;
    if (c == '[' && (text[1] == 'A' || text[1] == 'B') && text[2] == ']') {
        *p = text+3;
        return text[1] == 'A' ? BUTTON_A : BUTTON_B;
    }
    if (c >= 'A' && c <= 'Z') return 39+c-'A';
    if (c >= 'a' && c <= 'z') return 65+c-'a';
    if (c >= '0' && c <= '9') return 3+c-'0';
    return SPACE;
}

static int advance(const Font *font, unsigned c)
{
    if (c == SPACE) return 24;
    return font->bearings[c*2+1]-font->bearings[c*2];
}

static void case_text(uintptr_t main, const char *ascii, float x, float y,
                      float height, float max_width, uint32_t rgba, int native_row)
{
    if (!ascii || !*ascii || !(height > 0 && height <= 96 && max_width > 0) || !(rgba & 255))
        return;
    const Font *font = english_font(main);
    if (!font) return;
    float width = 0;
    const int tracking = native_row ? 0 : 2;
    for (const char *p = ascii; *p;) width += advance(font,next_glyph(&p))+tracking;
    width -= tracking;
    if (width <= 0) return;
    float sy = height/CAPITAL_HEIGHT, sx = sy;
    if (sx*width > max_width) sx = max_width/width;
    if (!native_row) sy = sx;

    typedef void (*NativeDraw)(const Glyph *);
    /* messageTrans establishes the 512x384 ortho on the first glyph, then
     * draw(MSG_QUE*) can reuse it. Neither function reserves a message slot. */
    NativeDraw draw = (NativeDraw)(main+0x2b28e0);
    int top = (int)(y-TOP_BEARING*sy+.5f);
    for (const char *p = ascii; *p;) {
        unsigned c = next_glyph(&p);
        int pixels = advance(font,c);
        if (c != SPACE && pixels > 0) {
            int left = (int)(x+.5f), right = (int)(x+sx*pixels+.5f);
            Glyph glyph = {left,top,c,(uint8_t)(right-left),(uint8_t)(CELL*sy+.5f),rgba,0,font,1};
            draw(&glyph);
            draw = (NativeDraw)(main+0x2b2a30);
        }
        x += (pixels+tracking)*sx;
    }
}

void crm_case_text(uintptr_t main, const char *ascii, float x, float y,
                   float height, float max_width, uint32_t rgba)
{
    case_text(main,ascii,x,y,height,max_width,rgba,0);
}

void crm_case_row_text(uintptr_t main, const char *ascii, float x, float y,
                       float height, float max_width, uint32_t rgba)
{
    case_text(main,ascii,x,y,height,max_width,rgba,1);
}
