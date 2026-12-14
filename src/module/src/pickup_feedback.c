#include <stdint.h>

static struct {
    uintptr_t item, message;
    int y;
} pickup;

static uint16_t pickup_with_count[128];

static void set_pickup_count(uintptr_t message, uintptr_t item, uintptr_t main, uint16_t id)
{
    const uint16_t **text = (const uint16_t **)(message + 0xb8);
    const uint16_t *source = *text;
    if (!source || source[0] != 0)
        return;

    // Native message bytecode. Add the number before the dismissal prompt.
    static const uint8_t args[] = {0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 1, 0, 1, 1};
    unsigned end = 1, name = 0, has_number = 0, wait = 0;
    while (end < 125 && source[end] != 1 && source[end] != 4) {
        uint16_t code = source[end];
        if (code < 0x80) {
            if (code >= sizeof(args))
                return;
            if (code == 0x10)
                name = end;
            if (code == 0x0a)
                has_number = 1;
            if (code == 0x08 && !wait)
                wait = end;
            end += args[code];
        }
        ++end;
    }
    if (!name || end >= 125)
        return;

    uint16_t count = *(const uint16_t *)(item + 0x98);
    if (!count) {
        // The native inventory insertion uses the item-table default for zero.
        uint16_t descriptor[4] = {0, 0x0100, 0, 0};
        ((void (*)(unsigned, uint16_t *))(main + 0x2970d0))(id, descriptor);
        count = descriptor[1] >> 8;
    }
    ((void (*)(uintptr_t, unsigned, unsigned, unsigned))(main + 0x2b2960))
        (message + 0x10, count, 0, 0);
    if (has_number)
        return;

    if (!wait)
        wait = end;
    for (unsigned i = 0; i < wait; ++i)
        pickup_with_count[i] = source[i];
    pickup_with_count[wait] = 0x80;
    pickup_with_count[wait + 1] = 0x0a;
    for (unsigned i = wait; i <= end; ++i)
        pickup_with_count[i + 2] = source[i];
    *text = pickup_with_count;
}

void crm_pickup_begin(uintptr_t item, uintptr_t main)
{
    pickup.item = item;
    pickup.message = 0;
    ((void (*)(uintptr_t))(main + 0x4a2100))(item);
}

void crm_pickup_remember(uintptr_t message, uintptr_t item, int y)
{
    if (pickup.item == item) {
        pickup.message = message;
        pickup.y = y;
    }
}

static void finish_pickup(uintptr_t item, uintptr_t main, uintptr_t viewer, int show)
{
    if (pickup.item != item)
        return;
    uintptr_t message = pickup.message;
    int y = pickup.y;
    pickup.item = pickup.message = 0;
    if (show && message) {
        uint16_t id = *(const uint16_t *)(item + 0x94);
        ((void (*)(uintptr_t, int, int, int, unsigned, int, int, int, int))
            (main + 0x2b15c0))(message, 0x15, 100, y, 0x11, 0, 0, 5, 0);
        *(uint16_t *)(message + 0x32) = id;
        set_pickup_count(message, item, main, id);
        ((void (*)(int, int, void *, int, int, void *))(main + 0x261c20))
            (0, 0x10, 0, 0, 0, 0);

        // Dispatch the same preview updates as the native modeled pickup.
        // The message can be dismissed in the same way as a peseta notice.
        const volatile uint8_t *active = (const volatile uint8_t *)(message + 0x24);
        for (int frames = 0; frames < 90 && (*active & 1u); ++frames) {
            if (viewer) {
                ((void (*)(uintptr_t))(main + 0x210de0))(viewer);
                ((void (*)(uintptr_t))(main + 0x211760))(viewer);
            }
            ((void (*)(int))(main + 0x4a6740))(1);
        }
        if (*active & 1u)
            ((void (*)(uintptr_t, int))(main + 0x2b1b50))(message, 0);
    }
}

void crm_pickup_finish_model(uintptr_t viewer, uintptr_t item, unsigned accepted,
                             uintptr_t main)
{
    int show = (accepted & 1u) && *(const uint8_t *)(main + 0x126bccc) == 0;
    finish_pickup(item, main, viewer, show);
    ((void (*)(uintptr_t))(main + 0x211770))(viewer);
}

void crm_pickup_finish_unloaded(uintptr_t item, uintptr_t main)
{
    finish_pickup(item, main, 0, 1);
}
