#include <stdint.h>

extern __attribute__((visibility("hidden"))) char __module_start[];

/* r21b's two vertical retaining-wall triangles cross the passage underneath
 * its walkable ramp (faces 396/397). A slow walker contacts the buried lip
 * before reaching the crest. The moving stone door has its own collider. */
__attribute__((section(".text.crm_wall_contact")))
int crm_wall_contact(const uint8_t *mesh, const uint16_t *face, const float *from,
                     float *to, unsigned flags, unsigned group, float radius)
{
    uintptr_t main = (uintptr_t)__module_start - 0x23b8000;
    if ((flags & 0x1000) && face[3] == 18 && face[2] == 84 &&
        ((face[0] == 698 && face[1] == 699) || (face[0] == 699 && face[1] == 85))) {
        const uint8_t *game = *(const uint8_t **)(main + 0xb1ae08);
        const float (*v)[3] = *(const float (**)[3])(mesh + 0x18);
        if (game && *(const uint16_t *)(game + 0x5020) == 0x21b &&
            *(const uint16_t *)(mesh + 0x38) == 851 && v &&
            from[0] >= v[85][0] && from[0] <= v[84][0] &&
            to[0] >= v[85][0] && to[0] <= v[84][0] &&
            to[2] >= v[81][2] && to[2] <= v[84][2] + radius)
            return 0;
    }
    typedef int (*Contact)(const uint8_t *, const uint16_t *, const float *,
                           float *, unsigned, unsigned, float);
    return ((Contact)(main + 0xdaa0))(mesh, face, from, to, flags, group, radius);
}
