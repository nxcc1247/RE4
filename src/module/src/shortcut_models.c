/* Switch 1.0.2 inventory BIN/TPL models. The patch contains only resource
 * indices and a reader. Geometry, UVs and diffuse maps come from the mounted
 * game's archives (including LayeredFS replacements). */
#include <stdint.h>
#include <stddef.h>
#include "campaign.h"

#define NATIVE(type,off) ((type)(main+(off)))
typedef void (*G1)(unsigned);
typedef void (*G2)(unsigned,unsigned);
typedef void (*G3)(unsigned,unsigned,unsigned);
typedef void (*G4)(unsigned,unsigned,unsigned,unsigned);
typedef void (*G5)(unsigned,unsigned,unsigned,unsigned,unsigned);

typedef struct { const uint8_t *data; size_t size; } Slice;
typedef struct { uint16_t bin,tpl; } Pair;

/* The case uses the base record for combined weapons. 4ccb90 supplies
 * resource aliases (three differently textured grenades share one BIN). */
static const Pair items[] = {
    [1]={2,3}, [2]={2,5}, [3]={6,7}, [14]={2,29}, [16]={32,33}, [23]={106,47},
    [33]={66,67}, [35]={70,71}, [36]={70,71}, [37]={74,75}, [38]={74,75},
    [39]={78,79}, [40]={130,131}, [41]={82,83}, [42]={84,85}, [44]={88,89},
    [45]={90,91}, [46]={92,93}, [47]={94,95}, [48]={96,97}, [50]={96,97},
    [52]={104,105}, [53]={106,107}, [54]={108,109}, [55]={110,111}, [56]={112,113},
    [62]={124,125}, [64]={66,67}, [65]={130,131}, [71]={142,143}, [81]={94,95},
    [82]={164,165}, [83]={166,167}, [107]={92,93}, [108]={94,95}, [109]={106,107},
    [148]={296,297}, [153]={92,93}, [171]={108,109}
};

static uint16_t u16(const uint8_t *p) { uint16_t x; __builtin_memcpy(&x,p,2); return x; }
static uint32_t u32(const uint8_t *p) { uint32_t x; __builtin_memcpy(&x,p,4); return x; }
static uint64_t u64(const uint8_t *p) { uint64_t x; __builtin_memcpy(&x,p,8); return x; }
static const uint8_t *bytes(Slice s, uint64_t off, unsigned len)
{
    return off <= s.size && len <= s.size-off ? s.data+off : 0;
}

typedef struct {
    Slice file;
    uint8_t *loading;
    size_t filled, size;
    uint64_t handle;
    char lang[4];
    int tried;
} Archive;
static Archive archives[2];
static unsigned archive_generation;
static uint32_t paint_frame;
static uint32_t read_frame;

void crm_stock_frame(void)
{
    paint_frame++;
}

static void load_archive(uintptr_t main, Archive *a, unsigned ada, const char lang[4])
{
    typedef unsigned (*Open)(uint64_t *,const char *,int);
    typedef unsigned (*Size)(int64_t *,uint64_t);
    typedef unsigned (*Read)(size_t *,uint64_t,int64_t,void *,size_t);
    typedef void (*Close)(uint64_t);
    typedef void *(*Alloc)(size_t,const char *,int);
    typedef void (*Free)(const void *);
    if (!a->tried || u32((const uint8_t *)a->lang)!=u32((const uint8_t *)lang)) {
        archive_generation++;
        if (a->loading) {
            NATIVE(Close,0x654830)(a->handle);
            NATIVE(Free,0x282180)(a->loading);
        }
        if (a->file.data) NATIVE(Free,0x282180)(a->file.data);
        *a=(Archive){.tried=1};
        __builtin_memcpy(a->lang,lang,4);
        char path[48]="Contents:/bio4/ss/";
        unsigned n=18;
        for(unsigned i=0;i<3 && lang[i];i++) path[n++]=lang[i];
        path[n++]='/';
        const char *name=ada ? "omk_pzzl.dat" : "ss_pzzl.dat";
        do { path[n++]=*name; } while (*name++);
        if(NATIVE(Open,0x654810)(&a->handle,path,1)) return;
        int64_t length=0;
        if(!NATIVE(Size,0x654850)(&length,a->handle) && length>=4096 && length<=4*1024*1024) {
            a->size=(size_t)length;
            a->loading=NATIVE(Alloc,0x282040)(a->size,"quick inventory models",0);
        }
        if(!a->loading) NATIVE(Close,0x654830)(a->handle);
    }
    if(!a->loading || read_frame==paint_frame) return;
    read_frame=paint_frame;
    size_t chunk=a->size-a->filled, got=0;
    if(chunk>96*1024) chunk=96*1024;
    if(NATIVE(Read,0x654820)(&got,a->handle,a->filled,a->loading+a->filled,chunk) || got!=chunk) {
        NATIVE(Free,0x282180)(a->loading);
    } else {
        a->filled+=chunk;
        if(a->filled<a->size) return;
        a->file=(Slice){a->loading,a->size};
    }
    NATIVE(Close,0x654830)(a->handle);
    a->loading=0;
}

static Slice entry(Slice file,unsigned id,uint32_t kind)
{
    if(file.size<16) return (Slice){0};
    unsigned count=u32(file.data);
    if(count>1024 || id>=count || file.size < 16+8*count) return (Slice){0};
    const uint8_t *offsets=file.data+16;
    if(u32(offsets+4*(count+id))!=kind) return (Slice){0};
    size_t start=u32(offsets+4*id),end=file.size;
    if(start<16+8*count || start>=end) return (Slice){0};
    for(unsigned j=id+1;j<count;j++) {
        unsigned next=u32(offsets+4*j);
        if(next>start) { if(next>end) return (Slice){0}; end=next; break; }
    }
    return (Slice){file.data+start,end-start};
}

/* Same language selector as the native subscreen path builder at 4ae3b4. */
static const char *game_language(uintptr_t main)
{
    static const char languages[][4]={"jpn","eng","eng","ger","fra","esp","cht","chs","ita"};
    const uint8_t *system=*(const uint8_t **)(main+0xb1ae10);
    unsigned index=system ? system[8] : 0;
    return languages[index<sizeof(languages)/sizeof(languages[0]) ? index : 0];
}

static const uint8_t *texture(Slice tpl,unsigned material)
{
    if(tpl.size<16 || u32(tpl.data)!=0x12345678 || material>=u32(tpl.data+4)) return 0;
    uint64_t table=u64(tpl.data+8);
    const uint8_t *row=bytes(tpl,table,16*(material+1));
    if(!row) return 0;
    const uint8_t *header=bytes(tpl,u64(row+16*material),16);
    if(!header || !bytes(tpl,u64(header+8),8)) return 0;
    return header;
}

typedef struct { float x,y,z; } Point;
typedef struct { float u,v; } UV;
typedef struct { uint16_t a,b,c; } Face;
enum { MAX_FACES=3072, MAX_VERTICES=8192, MAX_GROUPS=12 };
typedef struct {
    const uint8_t *key;
    const Point *pos;
    const UV *uv;
    float fit,midx,midy;
    unsigned count,groups,generation;
    struct { unsigned material,start,end; } group[MAX_GROUPS];
    Face faces[MAX_FACES];
} Model;
static Model models[8];

static int triangle(Model *r,unsigned first,unsigned second,unsigned third)
{
    const Point a=r->pos[first], b=r->pos[second], c=r->pos[third];
    /* Native case side view looks toward +Z, with Y up. */
    float area=(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
    if(area>=-.001f) return 1;
    if(r->count==MAX_FACES) return 0;
    r->faces[r->count++]=(Face){first,second,third};
    return 1;
}

static int prepare(Model *r,Slice mesh)
{
    if(mesh.size<0x60) return 0;
    unsigned verts=u16(mesh.data+0x58),ng=u16(mesh.data+0x2a);
    if(!verts || verts>MAX_VERTICES || !ng || ng>MAX_GROUPS) return 0;
    r->pos=(const Point *)bytes(mesh,u64(mesh.data+0x48),verts*sizeof(Point));
    r->uv=(const UV *)bytes(mesh,u64(mesh.data+0x18),verts*sizeof(UV));
    if(!r->pos || !r->uv) return 0;
    unsigned first=0;
    uint64_t mat=u64(mesh.data+0x30);
    float xmin=1e6f,xmax=-1e6f,ymin=1e6f,ymax=-1e6f;
    r->groups=0; r->count=0;
    for(unsigned g=0;g<ng;g++) {
        const uint8_t *m=bytes(mesh,mat,36);
        if(!m) return 0;
        unsigned length=u32(m+24),commands=u32(m+32);
        if(length<4 || commands>(length-4)/4 || !bytes(mesh,mat+32,length)) return 0;
        int shadow=(m[11]&4) && commands==1 && u16(m+36)==8 && u16(m+38)==4;
        unsigned start=r->count;
        for(unsigned j=0;j<commands;j++) {
            unsigned kind=u16(m+36+4*j),n=u16(m+38+4*j);
            if(n<3 || n>verts-first) return 0;
            if(!shadow) {
                for(unsigned i=first;i<first+n;i++) {
                    Point p=r->pos[i];
                    if(!(p.x>=-16384 && p.x<=16384 && p.y>=-16384 && p.y<=16384 &&
                         p.z>=-16384 && p.z<=16384)) return 0;
                    if(p.x<xmin) xmin=p.x;
                    if(p.x>xmax) xmax=p.x;
                    if(p.y<ymin) ymin=p.y;
                    if(p.y>ymax) ymax=p.y;
                }
                if(kind==6) {
                    for(unsigned k=0;k+2<n;k++)
                        if(!triangle(r,first+k+(k&1),first+k+1-(k&1),first+k+2)) return 0;
                } else if(kind==5 && n%3==0) {
                    for(unsigned k=first;k<first+n;k+=3) if(!triangle(r,k,k+1,k+2)) return 0;
                } else if(kind==8 && n%4==0) {
                    for(unsigned k=first;k<first+n;k+=4)
                        if(!triangle(r,k,k+1,k+2) || !triangle(r,k,k+2,k+3)) return 0;
                } else return 0;
            }
            first+=n;
        }
        if(r->count>start) {
            r->group[r->groups].start=start;
            r->group[r->groups].end=r->count;
            r->group[r->groups++].material=m[12];
        }
        mat+=32+length;
    }
    if(first!=verts || !(xmax>xmin && ymax>ymin) || !r->count) return 0;
    float sx=31/(xmax-xmin),sy=17/(ymax-ymin);
    r->fit=sx<sy?sx:sy;
    r->midx=(xmin+xmax)*.5f; r->midy=(ymin+ymax)*.5f;
    r->key=mesh.data;
    r->generation=archive_generation;
    return 1;
}

static int bind_texture(uintptr_t main,Slice tpl,unsigned index,int draw)
{
    /* At most one asynchronous request per pack in this window, including
     * failed file opens. Subscreen animations may pause the gameplay clock. */
    static struct { uint32_t pack,last; } requests[4];
    static unsigned next_request;
    const uint8_t *hdr=texture(tpl,index);
    if(!hdr) return 0;
    const uint8_t *ref=tpl.data+u64(hdr+8);
    unsigned pack=u32(ref),image=u32(ref+4);
    const uint8_t *registry=(const uint8_t *)(main+0x11829b0);
    int free_slot=0;
    for(unsigned i=0;i<64;i++) {
        const uint8_t *rec=registry+16*i;
        if(u32(rec+8)==UINT32_MAX) free_slot=1;
        if(u32(rec+8)!=pack) continue;
        const uint8_t *data=(const uint8_t *)(uintptr_t)u64(rec);
        if(!data || rec[14] || (u32(data)&0xffffff00)!=(pack&0xffffff00) ||
           u32(data+4)>4096 || image>=u32(data+4)) return 0;
        /* Async data becomes usable only when the game's callback relocates
         * the DDS directory. A raw offset at this point is not a pointer. */
        uint64_t record=u64(data+8+8*image);
        if(record<=(uintptr_t)data || record-(uintptr_t)data>128u*1024u*1024u) return 0;
        /* The stock case may release its pack on close. Once it has loaded
         * successfully, the next field shortcut may reacquire it at once. */
        for(unsigned j=0;j<4;j++)
            if(requests[j].pack==pack) requests[j].pack=0;
        if(!draw) return 1;
        uint64_t obj[4]={0};
        /* GXInitTexObj overwrites its source image number with a 0xff-tagged
         * GPU handle. Keep the TPL reusable after the GPU resource expires. */
        uint32_t gx_image[2]={pack,image};
        typedef void (*Init)(void *,void *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned);
        NATIVE(Init,0x23cc10)(obj,gx_image,u16(hdr+2),u16(hdr),u32(hdr+4),1,1,0);
        ((void (*)(void *,unsigned))(main+0x2508d0))(obj,0);
        return 1;
    }
    /* Stock __GXLoadImagePackAsync. The game owns this resource and its
     * release groups. The inventory group also applies when the case opens. */
    if(!free_slot) return 0;
    unsigned req=next_request;
    for(unsigned i=0;i<4;i++) {
        if(requests[i].pack!=pack) continue;
        if(paint_frame-requests[i].last<90) return 0;
        req=i;
        break;
    }
    requests[req].pack=pack;
    requests[req].last=paint_frame;
    next_request=(req+1)%4;
    NATIVE(G3,0x24dac0)(0,pack,0);
    return 0;
}

static Model *resolve_model(uintptr_t main,unsigned id,unsigned slot,Slice *material)
{
    if(slot>=8 || !id || id>=sizeof(items)/sizeof(items[0]) || !items[id].tpl) return 0;
    const uint8_t *game=*(const uint8_t **)(main+0xb1ae08);
    enum CrmCampaign campaign = crm_campaign(game);
    int extra_archive = crm_is_ada_campaign(game) || campaign >= CRM_MERC_LEON;
    if ((campaign == CRM_CAMPAIGN_LEON || campaign == CRM_MERC_LEON) &&
        id==52 && game[0x503d]==4) id=83;
    const char *lang=game_language(main);
    Pair pair=items[id];
    Slice mesh={0},tpl={0};
    for(int c=extra_archive;c>=0;c--) {
        Archive *a=archives+c;
        load_archive(main,a,(unsigned)c,lang);
        if(a->loading) return 0;
        mesh=entry(a->file,pair.bin,0x4e4942);
        tpl=entry(a->file,pair.tpl,0x4c5054);
        if(mesh.data && tpl.data) break;
    }
    if(!mesh.data || !tpl.data) return 0;
    Model *r=&models[slot];
    if((r->generation!=archive_generation || r->key!=mesh.data) && !prepare(r,mesh)) {
        r->key=0;
        return 0;
    }
    *material=tpl;
    return r;
}

int crm_stock_model_warm(uintptr_t main, unsigned id, unsigned slot)
{
    Slice tpl;
    Model *model = resolve_model(main, id, slot, &tpl);
    if (!model)
        return 0;
    int ready = 1;
    for (unsigned g = 0; g < model->groups; ++g)
        ready &= bind_texture(main, tpl, model->group[g].material, 0);
    return ready;
}

/* The GX wrappers enqueue one command per attribute, each taking the native
 * queue lock. Keep begin/submit and texture state in their normal order,
 * but copy a run of miniature vertices into one native queue allocation.
 * The render thread owns these bytes even after the HUD or language changes. */
typedef struct {float x,y,u,v;} IconVertex;
typedef struct IconRun {
    void (*execute)(struct IconRun *);
    uint16_t size,context;
    uint32_t reserved;
    uintptr_t main;
    uint32_t count, alpha;
    IconVertex vertices[];
} IconRun;
_Static_assert(offsetof(IconRun,vertices)==32, "GX command payload");

static void draw_run(IconRun *run)
{
    uintptr_t main=run->main;
    void **contexts=*(void ***)(main+0xb27030);
    void *ctx=contexts[run->context];
    for(unsigned i=0;i<run->count;i++) {
        const IconVertex *v=run->vertices+i;
        NATIVE(void (*)(void*,float,float,float),0x23a180)(ctx,v->x,v->y,0);
        NATIVE(void (*)(void*,unsigned,unsigned,unsigned,unsigned),0x23a490)(ctx,255,255,255,run->alpha);
        NATIVE(void (*)(void*,float,float),0x23a4e0)(ctx,v->u,v->v);
    }
}

int crm_stock_model_draw(uintptr_t main,unsigned id,unsigned slot,float cx,float cy,float scale,
                         unsigned opacity)
{
    Slice tpl;
    Model *r=resolve_model(main,id,slot,&tpl);
    if(!r) return 0;
    /* Same textured-vertex-color pipeline as the stock UI at 2b2bf8.
     * Original model UVs already refer to the whole diffuse texture. */
    static const float identity[12]={1,0,0,0, 0,1,0,0, 0,0,1,0};
    ((void(*)(const float *,unsigned,unsigned))(main+0x250850))(identity,30,1);
    NATIVE(G1,0x251580)(1);
    NATIVE(G4,0x251c10)(0,1,4,30);
    NATIVE(G4,0x251a80)(0,0,0,4);
    NATIVE(G2,0x251a20)(0,0);
    NATIVE(G2,0x251f20)(13,1);
    NATIVE(G5,0x251e90)(0,13,1,4,0);
    for(unsigned g=0;g<r->groups;g++) {
        if(!bind_texture(main,tpl,r->group[g].material,1)) continue;
        unsigned start=r->group[g].start,end=r->group[g].end;
        NATIVE(G3,0x24fb30)(0x90,0,(end-start)*3);
        while(start<end) {
            unsigned faces=end-start;
            if(faces>64) faces=64;
            IconRun *run=NATIVE(IconRun *(*)(size_t),0x24fb80)(sizeof(IconRun)+faces*3*sizeof(IconVertex));
            run->main=main;
            run->count=faces*3;
            run->alpha=opacity;
            for(unsigned k=0;k<faces;k++) {
                Face f=r->faces[start+k];
                const uint16_t indices[]={f.a,f.b,f.c};
                for(unsigned l=0;l<3;l++) {
                    unsigned v=indices[l];
                    Point p=r->pos[v];
                    run->vertices[k*3+l]=(IconVertex){cx+(p.x-r->midx)*scale*r->fit,
                                    cy-(p.y-r->midy)*scale*r->fit,r->uv[v].u,r->uv[v].v};
                }
            }
            run->execute=draw_run;
            start+=faces;
        }
        NATIVE(G1,0x250060)(0x2f);
    }
    return 1;
}
