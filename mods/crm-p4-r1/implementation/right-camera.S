// Camera sees the final mapped pair. Input runs earlier in the native poll
// and uses the pair mapped for that poll. Both sources return 卤32767 units.
right_camera_vector:
    str x30, [sp, #-16]!
    bl r6_look_source
    b right_vector_response
right_input_vector:
    str x30, [sp, #-16]!
    bl r6_look_input_source
right_vector_response:
    mov w8, w0
    mov w9, w1
    mov w10, #32767
    ldr x30, [sp], #16
    b right_r6_radial
