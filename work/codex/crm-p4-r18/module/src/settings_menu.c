/* settings_menu.c — Settings menu rows and tooltips for Switch 1.0.2 native game.
 *
 * Freestanding C11. No libc. No relocations to string pointer arrays.
 *
 * Hooks:
 *   crm_menu_draw : called as native menu row drawer.
 *   crm_menu_tip  : called as native menu tooltip lookup.
 */

#include <stdint.h>
#include "gyro_settings.h"
#include "custom_buttons.h"

/* Extern bits from settings word. Bit0 = gyro aim, bit1 = auto scene QTE,
 * bit2 = auto grab escape, bit3 = auto boss QTE. Provided by the settings hook
 * module. */
extern uint32_t crm_settings_word;
uint32_t crm_controls_page;
enum { PAGE_QTE = 1, PAGE_GYRO, PAGE_BUTTONS };
void crm_settings_load(uintptr_t base);

/* Native function signatures. */
typedef void   (*draw_fn_t)(void *menu, const char *label, const char *value,
                            uint32_t flags, uint32_t style, float alignment);
typedef const char *(*lookup_fn_t)(const void *dict, const char *key);

/* Offsets from base (main module). */
#define OFF_DRAW_ORIG        0x2F6970UL
#define OFF_DRAW_SINGLE      0x2F5FA0UL
#define OFF_LOOKUP           0x21A40UL
#define OFF_P_SYS            0xB1AE10UL

/* Menu struct offsets. */
#define MENU_ROW_COUNT       0x1F4
#define MENU_SELECTED_INDEX  0x1E8

/* Language codes. */
#define LANG_SIMPLIFIED      7
#define LANG_TRADITIONAL     6

/* Native draw call, single place, exactly original signature. */
static void native_draw(uintptr_t base, void *menu, const char *label,
                        const char *value, uint32_t flags, uint32_t style,
                        float alignment)
{
    draw_fn_t fn = (draw_fn_t)(base + OFF_DRAW_ORIG);
    fn(menu, label, value, flags, style, alignment);
}

static const char *native_lookup(uintptr_t base, const void *dict,
                                 const char *key)
{
    lookup_fn_t fn = (lookup_fn_t)(base + OFF_LOOKUP);
    return fn(dict, key);
}

/* Dereference verified native global pSys and read language at +8.
 * Returns -1 when pSys is null. */
static int active_language(uintptr_t base)
{
    void *const *psys_slot = (void *const *)(base + OFF_P_SYS);
    void *psys = *psys_slot;
    if (psys == 0)
        return -1;
    return (int)(*(const uint8_t *)((uintptr_t)psys + 8u));
}

/* ----- Localized row labels ----- */

static const char *label_gyro(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "体感瞄准";
    case LANG_TRADITIONAL: return "體感瞄準";
    default:               return "Gyro Aim";
    }
}

static const char *label_layout(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "自定义按键";
    case LANG_TRADITIONAL: return "自定按鍵";
    default:               return "Customize Buttons";
    }
}

static const char *label_sensitivity(int lang)
{
    if (lang == LANG_SIMPLIFIED) return "体感灵敏度";
    if (lang == LANG_TRADITIONAL) return "體感靈敏度";
    return "Gyro Sensitivity";
}

static const char *tip_sensitivity(int lang)
{
    if (lang == LANG_SIMPLIFIED) return "左右调整体感灵敏度";
    if (lang == LANG_TRADITIONAL) return "左右調整體感靈敏度";
    return "Adjust motion sensitivity left or right. Default: 5";
}

const char *crm_button_name(unsigned button)
{
    static const char names[CRM_BUTTON_COUNT][8] = {
        "A","B","X","Y","L","R","ZL","ZR","L3","R3","+"
    };
    return names[button];
}

/* Use the native six-row scrolling viewport. The widget has 16 row-color slots. */
static const uint8_t actions[] = {CRM_AIM, CRM_ATTACK, CRM_RELOAD, CRM_KNIFE,
    CRM_INTERACT, CRM_PARTNER, CRM_SPRINT, CRM_RECENTER, CRM_INVENTORY, CRM_MAP};
enum { ACTION_COUNT = sizeof actions / sizeof actions[0], ROW_RESTORE = ACTION_COUNT,
       ROW_BACK = ACTION_COUNT + 1 };
_Static_assert(ROW_BACK < 16, "native row capacity");
static const char action_names[3][ACTION_COUNT][36] = {
    {"Aim","Fire / Attack","Reload","Ready Knife","Interact / Melee","Command Partner",
     "Sprint","Recenter / Quick Turn","Open Inventory","Open Map"},
    {"瞄准","射击/攻击","换弹","准备小刀","调查/近身攻击","同伴指令",
     "奔跑","镜头回正/快速转身","打开物品菜单","打开地图"},
    {"瞄準","射擊/攻擊","換彈","準備小刀","調查/近身攻擊","同伴指令",
     "奔跑","鏡頭回正/快速轉身","開啟物品選單","開啟地圖"}
};

static const char *label_restore(int lang)
{
    if (lang == LANG_SIMPLIFIED) return "恢复初始按键";
    if (lang == LANG_TRADITIONAL) return "恢復初始按鍵";
    return "Restore Defaults";
}

enum { CAPTURE_IDLE, CAPTURE_RELEASE, CAPTURE_LISTEN, CAPTURE_DRAIN };
static unsigned capture_state, capture_action, save_failed;

/* Read the physical key before menu Confirm/Cancel or navigation sees it.
 * Drain both the opening press and the accepted key through release. */
int crm_capture_button(uintptr_t base, unsigned raw)
{
    if (!capture_state) return 0;
    if (crm_controls_page != PAGE_BUTTONS) {
        capture_state = CAPTURE_IDLE;
        return 0;
    }
    unsigned digital = raw & 0xffff;
    if (capture_state != CAPTURE_LISTEN) {
        if (!digital) capture_state = capture_state == CAPTURE_RELEASE ? CAPTURE_LISTEN : CAPTURE_IDLE;
        return 1;
    }
    if (digital == 0x2000) {
        capture_state = CAPTURE_DRAIN;
    } else if (digital & (digital-1)) {
        capture_state = CAPTURE_RELEASE;
    } else if (digital) {
        for (unsigned i = 0; i < CRM_BUTTON_COUNT; ++i)
            if (digital == crm_button_masks[i]) {
                save_failed = !crm_change_button(base, capture_action, i);
                capture_state = CAPTURE_DRAIN;
                break;
            }
    }
    return 1;
}

unsigned crm_custom_select(uintptr_t base, unsigned row, unsigned edges)
{
    if (crm_controls_page != PAGE_BUTTONS || !(edges >> 31) || capture_state) return 0;
    if (row == ROW_BACK) {
        crm_controls_page = 0;
        return 2 + 3; /* Focus Customize Buttons on the parent page. */
    }
    if (row == ROW_RESTORE) {
        save_failed = !crm_change_button(base, CRM_BUTTON_COUNT, 0);
        return !save_failed;
    }
    if (row >= ACTION_COUNT) return 0;
    capture_action = actions[row];
    save_failed = 0;
    capture_state = CAPTURE_RELEASE;
    return 1;
}

static const char *label_auto_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "自动 QTE";
    case LANG_TRADITIONAL: return "自動 QTE";
    default:               return "Auto QTE";
    }
}

static const char *label_back(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "返回";
    case LANG_TRADITIONAL: return "返回";
    default:               return "Back";
    }
}

static const char *label_scene_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "自动关卡 QTE";
    case LANG_TRADITIONAL: return "自動關卡 QTE";
    default:               return "Auto Scene QTE";
    }
}

static const char *label_grab_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "自动解围 QTE";
    case LANG_TRADITIONAL: return "自動解圍 QTE";
    default:               return "Auto Grab Escape";
    }
}

static const char *label_boss_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "自动头目 QTE";
    case LANG_TRADITIONAL: return "自動頭目 QTE";
    default:               return "Auto Boss QTE";
    }
}

/* ----- Localized tooltips ----- */

static const char *tip_gyro(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "体感控制瞄准方向";
    case LANG_TRADITIONAL: return "體感控制瞄準方向";
    default:               return "Aim using motion controls";
    }
}

static const char *tip_scene_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "关卡 QTE 自动完成";
    case LANG_TRADITIONAL: return "關卡 QTE 自動完成";
    default:               return "Scene QTEs are performed automatically";
    }
}

static const char *tip_grab_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "被抓时自动解围";
    case LANG_TRADITIONAL: return "被抓時自動解圍";
    default:               return "Grab escapes are performed automatically";
    }
}

static const char *tip_boss_qte(int lang)
{
    switch (lang) {
    case LANG_SIMPLIFIED:  return "头目战专用 QTE 自动完成";
    case LANG_TRADITIONAL: return "頭目戰專用 QTE 自動完成";
    default:               return "Boss QTEs are performed automatically";
    }
}

/* Look up a text key natively. If dict is null, or the lookup returns null,
 * or returns the same pointer as the key, fall back to the supplied
 * English literal. */
static const char *localized_or(uintptr_t base, const void *dict,
                                const char *key, const char *fallback)
{
    if (dict == 0)
        return fallback;
    const char *res = native_lookup(base, dict, key);
    if (res == 0 || res == key)
        return fallback;
    return res;
}

/* ----- On/off value text via native dictionary, English fallback ----- */

static const char *value_for_bit(uintptr_t base, const void *dict, uint32_t bit)
{
    int on = (crm_settings_word & bit) != 0u;
    const char *key = on ? "text_on" : "text_off";
    return localized_or(base, dict, key, on ? "On" : "Off");
}

/* ----- Menu draw hook ----- */

void crm_menu_draw(uintptr_t base, void *menu, const char *label,
                   const char *value, uint32_t flags, uint32_t style,
                   const void *dict, float alignment)
{
    if (crm_controls_page)
        return;
    native_draw(base, menu, label, value, flags, style, alignment);

    if (menu == 0)
        return;

    int rows = *(const int *)((uintptr_t)menu + MENU_ROW_COUNT);
    if (rows != 3)
        return;

    int lang = active_language(base);
    crm_settings_load(base);

    typedef void (*DrawSingle)(void *, const char *, uint32_t);
    DrawSingle draw_single = (DrawSingle)(base + OFF_DRAW_SINGLE);
    draw_single(menu, label_layout(lang), flags);
    draw_single(menu, label_gyro(lang), flags);
    draw_single(menu, label_auto_qte(lang), flags);
}

void crm_menu_first(uintptr_t base, void *menu, const char *label,
                    uint32_t flags, const void *dict)
{
    typedef void (*DrawSingle)(void *, const char *, uint32_t);
    DrawSingle draw_single = (DrawSingle)(base + OFF_DRAW_SINGLE);
    if (!crm_controls_page) {
        capture_state = save_failed = 0;
        draw_single(menu, label, flags);
        return;
    }
    int lang = active_language(base);
    if (crm_controls_page == PAGE_BUTTONS) {
        unsigned language = lang == LANG_SIMPLIFIED ? 1 : lang == LANG_TRADITIONAL ? 2 : 0;
        for (unsigned i = 0; i < ACTION_COUNT; ++i) {
            unsigned action = actions[i];
            const char *key = crm_button_name(crm_button_bindings[action]);
            if ((capture_state == CAPTURE_RELEASE || capture_state == CAPTURE_LISTEN) && capture_action == action)
                key = language == 1 ? "请按新键" : language == 2 ? "請按新鍵" : "Press a button";
            native_draw(base, menu, action_names[language][i], key, flags, 1, 0);
        }
        draw_single(menu, label_restore(lang), flags);
        draw_single(menu, label_back(lang), flags);
        return;
    }
    if (crm_controls_page == PAGE_GYRO) {
        static const char levels[][3] = {"1","2","3","4","5","6","7","8","9","10"};
        native_draw(base, menu, label_gyro(lang), value_for_bit(base, dict, 1u), 1, 1, 0);
        native_draw(base, menu, label_sensitivity(lang), levels[crm_sensitivity(crm_settings_word) - 1], 1, 1, 0);
        draw_single(menu, label_back(lang), 1);
        return;
    }
    const char *(*const labels[])(int) = {label_scene_qte, label_grab_qte, label_boss_qte};
    const char *values[2] = {0};
    for (unsigned row = 0; row < sizeof labels / sizeof labels[0]; ++row) {
        unsigned bit = 1u << (row + 1);
        unsigned on = !!(crm_settings_word & bit);
        if (!values[on])
            values[on] = value_for_bit(base, dict, bit);
        native_draw(base, menu, labels[row](lang), values[on], 1, 1, 0);
    }
    draw_single(menu, label_back(lang), 1);
}

/* ----- Tooltip hook ----- */

const char *crm_menu_tip(uintptr_t base, const void *dict, const char *key,
                         const void *menu)
{
    if (menu != 0) {
        uint8_t idx = *(const uint8_t *)((uintptr_t)menu + MENU_SELECTED_INDEX);
        if (crm_controls_page == PAGE_BUTTONS) {
            int lang = active_language(base);
            if (save_failed) return crm_button_error(lang);
            if (idx == ROW_RESTORE) return label_restore(lang);
            if (idx >= ACTION_COUNT) return label_back(lang);
            if (capture_state == CAPTURE_RELEASE || capture_state == CAPTURE_LISTEN) {
                if (lang == LANG_SIMPLIFIED) return "请按新键。按 - 取消。";
                if (lang == LANG_TRADITIONAL) return "請按新鍵。按 - 取消。";
                return "Press a button. Press - to cancel.";
            }
            if (lang == LANG_SIMPLIFIED) return "按确认更改。已使用的按键会自动对换。";
            if (lang == LANG_TRADITIONAL) return "按確認更改。已使用的按鍵會自動對換。";
            return "Confirm to change. Assigned buttons swap.";
        }
        if (crm_controls_page == PAGE_GYRO) {
            int lang = active_language(base);
            const char *notice = crm_settings_notice(lang);
            if (idx < 2 && notice) return notice;
            if (idx == 0) return tip_gyro(lang);
            if (idx == 1) return tip_sensitivity(lang);
            return label_back(lang);
        }
        if (crm_controls_page == PAGE_QTE) {
            int lang = active_language(base);
            const char *notice = crm_settings_notice(lang);
            if (idx < 3 && notice) return notice;
            switch (idx) {
            case 0: return tip_scene_qte(lang);
            case 1: return tip_grab_qte(lang);
            case 2: return tip_boss_qte(lang);
            default: return label_back(lang);
            }
        }
        if (idx == 3u) {
            int lang = active_language(base);
            if (lang == LANG_SIMPLIFIED) return "更改动作按键";
            if (lang == LANG_TRADITIONAL) return "更改動作按鍵";
            return "Change your gameplay button assignments";
        }
        if (idx == 4u) {
            int lang = active_language(base);
            if (lang == LANG_SIMPLIFIED) return "设置体感瞄准";
            if (lang == LANG_TRADITIONAL) return "設定體感瞄準";
            return "Configure gyro aiming";
        }
        if (idx == 5u) {
            int lang = active_language(base);
            if (lang == LANG_SIMPLIFIED) return "设置自动 QTE";
            if (lang == LANG_TRADITIONAL) return "設定自動 QTE";
            return "Configure automatic QTEs";
        }
    }
    return native_lookup(base, dict, key);
}
