"""Install only entry points whose displaced instructions match the retail main."""
from prepare_workspace import once

NEW_HOOKS = [
    (0x319020, 'p4r1_hand_layer', False, 'e80f1dfc'),
    (0x31FF5C, 'p4r1_knife_init', True, '0dcff397'),
]

def wire(layout, builder):
    layout = once(layout, "'r7_reentry_offset':isym['r7_reentry_heading'],",
                  "'r7_reentry_offset':isym['r7_reentry_heading'],'main_p4r1_knife_capture':isym['p4r1_knife_capture'],")
    builder = once(builder, 'def build():', f'HOOKS += {NEW_HOOKS!r}\n\ndef build():')
    return layout, builder
