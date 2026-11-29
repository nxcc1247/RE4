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

/* Extern bits from settings word. Bit0 = gyro aim, bit1 = auto scene QTE,
 * bit2 = auto grab escape, bit3 = auto boss QTE. Provided by the settings hook
 * module. */
extern uint32_t crm_settings_word;
uint32_t crm_controls_page;
enum { PAGE_QTE = 1, PAGE_GYRO = 2 };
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
#define LANG_TRADITIONAL     8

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
    case LANG_SIMPLIFIED:  return "键位方案";
    case LANG_TRADITIONAL: return "按鍵配置";
    default:               return "Button Preset";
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

static const char *layout_value(int lang)
{
    int modern = (crm_settings_word & (1u << 4)) != 0;
    switch (lang) {
    case LANG_SIMPLIFIED:  return modern ? "现代" : "标准";
    case LANG_TRADITIONAL: return modern ? "現代" : "標準";
    default:               return modern ? "Modern" : "Official";
    }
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

    native_draw(base, menu, label_layout(lang), layout_value(lang), flags, style, alignment);
    typedef void (*DrawSingle)(void *, const char *, uint32_t);
    DrawSingle draw_single = (DrawSingle)(base + OFF_DRAW_SINGLE);
    draw_single(menu, label_gyro(lang), flags);
    draw_single(menu, label_auto_qte(lang), flags);
}

void crm_menu_first(uintptr_t base, void *menu, const char *label,
                    uint32_t flags, const void *dict)
{
    typedef void (*DrawSingle)(void *, const char *, uint32_t);
    DrawSingle draw_single = (DrawSingle)(base + OFF_DRAW_SINGLE);
    if (!crm_controls_page) {
        draw_single(menu, label, flags);
        return;
    }
    int lang = active_language(base);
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
        if (crm_controls_page == PAGE_GYRO) {
            int lang = active_language(base);
            if (idx == 0) return tip_gyro(lang);
            if (idx == 1) return tip_sensitivity(lang);
            return label_back(lang);
        }
        if (crm_controls_page == PAGE_QTE) {
            int lang = active_language(base);
            switch (idx) {
            case 0: return tip_scene_qte(lang);
            case 1: return tip_grab_qte(lang);
            case 2: return tip_boss_qte(lang);
            default: return label_back(lang);
            }
        }
        if (idx == 3u) {
            int lang = active_language(base);
            if (lang == LANG_SIMPLIFIED) return "切换标准或现代键位";
            if (lang == LANG_TRADITIONAL) return "切換標準或現代按鍵";
            return "Switch between official and modern buttons";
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
