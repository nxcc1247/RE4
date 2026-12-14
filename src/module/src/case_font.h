#ifndef CRM_CASE_FONT_H
#define CRM_CASE_FONT_H

#include <stdint.h>

/* x/y are the top left of the capital letters in 512x384 menu coordinates.
 * Shrink a line to fit max_width. [A] and [B] select the stock button glyphs. */
void crm_case_text(uintptr_t main, const char *ascii, float x, float y,
                   float height, float max_width, uint32_t rgba);

/* Use the native row's full letter height even in a narrow cell. */
void crm_case_row_text(uintptr_t main, const char *ascii, float x, float y,
                       float height, float max_width, uint32_t rgba);

#endif
