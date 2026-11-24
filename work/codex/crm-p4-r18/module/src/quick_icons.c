#include "quick_equip.h"
#include "quick_icon_art.h"

typedef void (*GX0)(void);
typedef void (*GX1)(unsigned);
typedef void (*GX2)(unsigned, unsigned);
typedef void (*GX3)(unsigned, unsigned, unsigned);
typedef void (*GX4)(unsigned, unsigned, unsigned, unsigned);
typedef void (*GX5)(unsigned, unsigned, unsigned, unsigned, unsigned);
typedef void (*GX7)(unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned);
typedef void (*Ortho)(float *, float, float, float, float, float, float);
typedef void (*LoadMatrix)(const float *, unsigned);
typedef void (*Viewport)(unsigned, unsigned, float, float, float, float);

typedef struct {
    GX3 begin;
    GX1 submit;
    void (*pos)(float, float, float);
    GX4 color;
} Paint;

/* Same 512 x 384 orthographic projection as MessageWork at main+2b14b0;
 * the untextured, vertex-colored channel matches the game's flat polygon
 * drawer at main+4bac6c. Set both projection and model matrices here so the
 * gameplay and subscreen passes can independently own their preceding views. */
static Paint begin_paint(uintptr_t main)
{
#define GX(fn, off) ((fn)(main + (off)))
    float projection[16], identity[12];
    GX(Ortho,0x27a0d0)(projection, 0,384,0,512,0,-100);
    GX(LoadMatrix,0x2515e0)(projection,1);
    ((void (*)(float *))(main+0x279780))(identity);
    GX(LoadMatrix,0x2507d0)(identity,0);
    GX(GX1,0x2511a0)(0);
    GX(Viewport,0x251260)(0,0,0,0,*(const float *)(main+0x124ed40),
                                       *(const float *)(main+0x124ed44));
    GX(GX4,0x250ea0)(1,4,5,0);       /* SRCALPHA, INVSRCALPHA */
    GX(GX1,0x251140)(0);
    GX(GX1,0x251460)(1);
    GX(GX7,0x250f70)(4,0,0,1,0,0,2);
    GX(GX3,0x251f80)(0,3,0);
    GX(GX1,0x251580)(0);             /* zero texture generators */
    GX(GX1,0x251520)(1);
    GX(GX4,0x251a80)(0,255,255,4);
    GX(GX2,0x251a20)(0,4);           /* pass vertex color through */
    GX(GX0,0x24fd30)();
    GX(GX2,0x251f20)(9,1);
    GX(GX2,0x251f20)(11,1);
    GX(GX5,0x251e90)(0,9,1,4,0);
    GX(GX5,0x251e90)(0,11,1,5,0);
    Paint p = {GX(GX3,0x24fb30), GX(GX1,0x250060), GX(void (*)(float,float,float),0x250bc0),
               GX(GX4,0x24fd80)};
#undef GX
    return p;
}

static void vertex(const Paint *p, float x, float y, uint32_t color)
{
    p->pos(x,y,0);
    p->color(color >> 24, (color >> 16) & 255, (color >> 8) & 255, color & 255);
}

/* The caller has begun a quad list. */
static void rect(const Paint *p, float x, float y, float w, float h, uint32_t color)
{
    vertex(p,x,y,color);
    vertex(p,x+w,y,color);
    vertex(p,x+w,y+h,color);
    vertex(p,x,y+h,color);
}

void crm_shortcut_rects(uintptr_t main, const CrmHudRect *rects, unsigned count)
{
    if (!rects || !count || count > 16383)
        return;
    Paint p = begin_paint(main);
    p.begin(0x80,0,count*4);
    for (unsigned i = 0; i < count; ++i)
        rect(&p,rects[i].x,rects[i].y,rects[i].w,rects[i].h,rects[i].rgba);
    p.submit(0x34);
}

static uint32_t tint(uint32_t rgba, unsigned opacity)
{
    return (rgba & 0xffffff00u) | ((rgba & 255u) * opacity / 255u);
}

/* All pieces are triangle strips; every section has a top and bottom.
 * Use the palette to retain recognizable wood, metal and grenade markings
 * at a small size; the active tile and its silhouette are brighter. */
static void draw_profile(const Paint *p, unsigned body, float left, float top,
                         float scale, unsigned opacity)
{
    static const uint32_t palette[] = {
        0, 0xdadcdcff, 0xfff8e8ff, 0x737d7fff, 0x9b9690ff,
        0xc08c62ff, 0xacb884ff, 0xe07852ff, 0x8ac0cdff
    };
    const uint8_t *s = artwork[body];
    while (*s) {
        unsigned ink = *s++, n = *s++;
        uint32_t color = tint(palette[ink],opacity);
        p->begin(0x98,0,n*2);
        for (unsigned i = 0; i < n; ++i, s += 3) {
            float x = left + s[0]*scale;
            vertex(p,x,top+s[1]*scale,color);
            vertex(p,x,top+s[2]*scale,color);
        }
        /* The remaster's GXBegin resets the vertex cursor. Each completed
         * primitive must reach the draw dispatcher before the next begin. */
        p->submit(0x34);
    }
}

void crm_shortcut_icons(uintptr_t main, const uint16_t ids[8], unsigned selected,
                        int center_x, int center_y, unsigned alpha, float scale)
{
    if (!ids || !alpha || alpha > 255 || !(scale > 0 && scale <= 4))
        return;
    Paint p = begin_paint(main);
    static const int8_t dx[4] = {0,39,0,-39}, dy[4] = {-23,0,23,0};
    for (unsigned n = 0; n < 8; ++n) {
        unsigned id = ids[n];
        Icon icon = {0};
        if (id < sizeof(item_icon)/sizeof(item_icon[0]))
            icon = item_icon[id];
        float x = center_x + (dx[n/2] + (n%2 ? 1 : -35))*scale;
        float y = center_y + (dy[n/2] - 10)*scale;
        int current = n == selected;
        p.begin(0x80,0,current ? 16 : 8);
        if (current)
            rect(&p,x-scale,y-scale,36*scale,22*scale,tint(0xd3c4a4c0u,alpha));
        uint32_t background = current ? 0x2a302ff0u : icon.body ? 0x171d20acu : 0x171d2065u;
        rect(&p,x,y,34*scale,20*scale,tint(background,alpha));
        rect(&p,x,y+19*scale,34*scale,scale,tint(current ? 0xf1e5cddcu : 0xbfc6c256u,alpha));
        if (current)
            rect(&p,x,y,6*scale,1.5f*scale,tint(0xfff1caffu,alpha));
        p.submit(0x34);
        if (icon.body) {
            unsigned opacity = (current ? 238u : 180u) * alpha / 255u;
            float unit = .5f*scale, left=x+scale, top=y+2*scale;
            draw_profile(&p,icon.body,left,top,unit,opacity);
            if (icon.accessory)
                draw_profile(&p,icon.accessory,left,top,unit,opacity);
        }
    }
}
