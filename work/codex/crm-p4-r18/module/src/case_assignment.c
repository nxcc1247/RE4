#include <stdint.h>
#include "campaign.h"
#include "quick_equip.h"
#include "quick_slots.h"
#include "case_letters.h"

enum { NATIVE, REGISTER, SELECT_SLOT };
enum { UP = 1 << 24, DOWN = 1 << 25, LEFT = 1 << 26, RIGHT = 1 << 27 };
#define CONFIRM (UINT64_C(1) << 31)
#define CANCEL ((UINT64_C(1) << 30) | (UINT64_C(1) << 45))

static struct {
    uintptr_t action, record, game;
    uint32_t frame, saved_frame;
    uint8_t phase, slot, last_direction, profile, saved;
    float x, y, width;
} choice;

static uintptr_t ptr(uintptr_t address)
{
    return *(const uintptr_t *)address;
}

void crm_case_assignment_reset(void)
{
    choice.action = 0;
}

static void native_highlight(uintptr_t action, uintptr_t menu, int rows, int selected)
{
    /* Same row-highlight ITA units as the original list at 4d2108. Keep
     * +2f4 inside the native table even when our additional row is selected. */
    for (int n = 0; n < rows; ++n) {
        uint8_t *unit = (uint8_t *)ptr(action + 0x50 + 16u*n);
        if (unit)
            *unit = (*unit & ~8u) | (n == selected ? 8u : 0u);
    }
    if (selected >= 0)
        *(uint8_t *)(menu + 0x2f4) = (uint8_t)selected;
    *(uint8_t *)(action + 0x125) = (uint8_t)selected;
}

static void cursor_sound(uintptr_t main)
{
    ((void (*)(int, int, void *, int, int, void *))(main + 0x261c20))(0, 10, 0, 0, 0, 0);
}

/* Called once per normal item action update, after the retail list origin
 * has been projected. Return 1 only for a command handled by this row. */
int crm_case_assignment_step(uintptr_t action, uintptr_t menu, uintptr_t main)
{
    uintptr_t game = ptr(main+0xb1ae08);
    uintptr_t puzzle = ptr(menu+0x338);
    uintptr_t piece = ptr(main+0x1272168);
    uintptr_t record = piece ? ptr(piece+0x30) : 0;
    int rows = *(int8_t *)(action+0x124);
    if (!game || !puzzle || !record || rows <= 0 || rows > 6 ||
        *(uint32_t *)(action+0x120) || (*(uint8_t *)(menu+0x2c)&4) ||
        ptr(puzzle) != ptr(puzzle+0x58) || ptr(puzzle+0x20) || ptr(puzzle+0x28)) {
        crm_case_assignment_reset();
        return 0;
    }
    uint32_t frame = *(uint32_t *)(game+0x5380);
    if (choice.action != action || choice.record != record || choice.game != game || frame-choice.frame > 1) {
        enum CrmCampaign campaign = crm_campaign((void *)game);
        if (!campaign || !crm_shortcut_can_bind(main,record)) {
            crm_case_assignment_reset();
            return 0;
        }
        choice.action = action;
        choice.game = game;
        choice.record = record;
        choice.phase = NATIVE;
        choice.profile = (uint8_t)(campaign-1);
        choice.saved = 0;
    }
    choice.frame = frame;
    uintptr_t origin = ptr(action+0x20), border = ptr(action+0x30);
    if (!origin || !border) {
        crm_case_assignment_reset();
        return 0;
    }
    // The retail case uses centered 640x480 coordinates, with Y upwards.
    choice.x = 256.f + .8f * *(float *)(origin+0xa4);
    choice.y = 192.f - .8f * *(float *)(origin+0xa8) + .8f * *(float *)(border+0xf0);
    choice.width = .8f * *(float *)(border+0xa4);
    uintptr_t pad = main+0x124ec38;
    uint64_t pressed = *(uint64_t *)(pad+0x20), repeat = *(uint64_t *)(pad+0x30);
    int up = !!(repeat & UP), down = !!(repeat & DOWN);
    if (choice.phase == NATIVE) {
        if (pressed & (CONFIRM | CANCEL)) {
            crm_case_assignment_reset();
            return 0;
        }
        unsigned selected = *(uint8_t *)(menu+0x2f4);
        if (!(up && !down && selected == 0) && !(down && !up && selected == (unsigned)(rows-1)))
            return 0;
        native_highlight(action,menu,rows,-1);
        choice.phase = REGISTER;
        cursor_sound(main);
        return 1;
    }
    if (choice.phase == REGISTER) {
        if (pressed & CANCEL) {
            crm_case_assignment_reset();
            return 0; // Native B closes the list.
        }
        if (pressed & CONFIRM) {
            choice.phase = SELECT_SLOT;
            choice.slot = 0;
            choice.last_direction = 0;
            choice.saved = 0;
            for (unsigned n = 0; n < 8; ++n) {
                if (crm_shortcut_get(main,choice.profile,n) == *(uint16_t *)record) {
                    choice.slot = (uint8_t)n;
                    break;
                }
            }
            cursor_sound(main);
        } else if (up != down) {
            native_highlight(action,menu,rows,up ? rows-1 : 0);
            choice.phase = NATIVE;
            choice.saved = 0;
            cursor_sound(main);
        }
        return 1;
    }
    if (pressed & CANCEL) {
        choice.phase = REGISTER;
        cursor_sound(main);
    } else if (pressed & CONFIRM) {
        if (crm_shortcut_bind_record(main,record,choice.slot)) {
            choice.saved_frame = frame;
            choice.saved = 1;
            choice.phase = REGISTER;
        }
    } else {
        unsigned dirs = ((unsigned)pressed >> 24) & 15u;
        if (dirs && !(dirs & (dirs-1))) {
            unsigned first = dirs == 1 ? 0 : dirs == 4 ? 2 : dirs == 2 ? 4 : 6;
            choice.slot = choice.last_direction == dirs ? choice.slot ^ 1u : first;
            choice.last_direction = (uint8_t)dirs;
            cursor_sound(main);
        }
    }
    return 1;
}

/* UI art uses small bitmap legends so both Chinese scripts remain legible
 * even with an alternate game item font. Each horizontal stroke is one quad. */
static void legend(uintptr_t main, const uint16_t *text, float x,float y,float scale,uint32_t color)
{
    CrmHudRect batch[96];
    unsigned n = 0;
    for (; *text; ++text) {
        unsigned i = 0;
        while (i < sizeof(case_letters)/sizeof(case_letters[0]) && case_letters[i].code != *text)
            ++i;
        if (i == sizeof(case_letters)/sizeof(case_letters[0])) continue;
        for (unsigned yy=0; yy<16; ++yy) {
            uint16_t bits = case_letters[i].rows[yy];
            for (unsigned xx=0; bits;) {
                while (!(bits & 1u)) {++xx; bits >>= 1;}
                unsigned left = xx;
                do {++xx;bits >>= 1;} while (bits & 1u);
                batch[n++] = (CrmHudRect){x+left*scale,y+yy*scale,(xx-left)*scale,scale,color};
                if (n == sizeof(batch)/sizeof(batch[0])) {
                    crm_shortcut_rects(main,batch,n);
                    n = 0;
                }
            }
        }
        x += case_letters[i].advance*scale;
    }
    if (n) crm_shortcut_rects(main,batch,n);
}

void crm_case_assignment_draw(uintptr_t main)
{
    if (!choice.action || ptr(main+0xb1ae08) != choice.game ||
        *(uint32_t *)(choice.game+0x5380)-choice.frame > 1)
        return;
    uintptr_t sys = ptr(main+0xb1ae10);
    int lang = sys ? *(uint8_t *)(sys+8) : 0;
    const uint16_t *label = lang == 7 ? u"登记快捷键" : lang == 8 ? u"登記快捷鍵" : u"Set Shortcut";
    const uint32_t gold = 0xffdfa0ff, white = 0xf2eee5ff;
    if (choice.phase != SELECT_SLOT) {
        int focused = choice.phase == REGISTER;
        int saved = choice.saved && choice.frame-choice.saved_frame < 50;
        if (saved) label = lang == 7 ? u"已登记" : lang == 8 ? u"已登記" : u"Saved";
        float width = __builtin_fmaxf(72.f, choice.width);
        float x = __builtin_fmaxf(2.f,__builtin_fminf(choice.x, 510.f-width));
        float y = __builtin_fmaxf(50.f,__builtin_fminf(choice.y, 320.f));
        CrmHudRect row[] = {
            {x,y,width,17.f,0x403d35ff}, {x+1,y+1,width-2,15.f,focused ? 0x423824ff : 0x131210f4},
            {x+1,y+1,2,15.f,focused ? gold : 0x403d35ff}
        };
        crm_shortcut_rects(main,row,3);
        legend(main,label,x+5,y+2,.78f,focused ? gold : white);
        return;
    }
    CrmHudRect panel[] = {
        {137,103,238,173,0x847554ff},{138,104,236,171,0x161614fb},
        {150,127,212,1,0x665d48ff},{150,243,212,1,0x665d48ff}
    };
    crm_shortcut_rects(main,panel,4);
    legend(main,label,150,110,.92f,gold);
    uint16_t ids[8];
    crm_shortcut_owned_icons(main,choice.profile,ids);
    crm_shortcut_icons(main,ids,choice.slot,256,185,255,1.f);
    const uint16_t *instruction = lang == 7 ? u"再按同方向切换槽位" :
        lang == 8 ? u"再按同方向切換槽位" : u"Press the same direction for the second slot";
    const uint16_t *confirm = lang == 7 ? u"A  确认    B  返回" :
        lang == 8 ? u"A  確認    B  返回" : u"A  Confirm    B  Back";
    legend(main,instruction,150,245,lang == 7 || lang == 8 ? .72f : .62f,white);
    legend(main,confirm,150,260,.76f,gold);
}
