/* Three loadable segments in NSO order (text RX, rodata R, data RW + bss), page aligned. */
OUTPUT_ARCH(aarch64)
ENTRY(__module_start)

PHDRS
{
    text    PT_LOAD FLAGS(5);
    rodata  PT_LOAD FLAGS(4);
    data    PT_LOAD FLAGS(6);
    dyn     PT_DYNAMIC;
}

SECTIONS
{
    . = 0;
    .text : {
        KEEP(*(.text.crt0))
        KEEP(*(.text.c7_clear))
        KEEP(*(.text.gyro_hooks))
        KEEP(*(.text.walk_turn))
        KEEP(*(.text.walk_gait))
        KEEP(*(.text.crm_wall_contact))
        KEEP(*(.text.red9_grip))
        KEEP(*(.text.handgun_ray))
        KEEP(*(.text.action_camera))
        KEEP(*(.text.knife_draw))
        KEEP(*(.text.settings_menu))
        KEEP(*(.text.control_layout))
        KEEP(*(.text.quick_equip_hooks))
        KEEP(*(.text.qte))
        KEEP(*(.text.pickup_hooks))
        *(.text .text.*)
    } :text

    . = ALIGN(0x1000);
    .rodata : { *(.rodata .rodata.*) } :rodata
    .dynsym : { *(.dynsym) } :rodata
    .dynstr : { *(.dynstr) } :rodata
    .hash : { *(.hash) } :rodata
    .gnu.hash : { *(.gnu.hash) } :rodata
    .rela.dyn : { *(.rela.dyn) *(.rela.plt) *(.rela.*) } :rodata
    .eh_frame_hdr : {
        HIDDEN(__eh_frame_hdr_start = .);
        *(.eh_frame_hdr)
        HIDDEN(__eh_frame_hdr_end = .);
    } :rodata
    .eh_frame : { KEEP(*(.eh_frame)) } :rodata

    . = ALIGN(0x1000);
    .dynamic : { *(.dynamic) } :data :dyn
    .got : { *(.got) *(.got.plt) } :data
    .data : {
        KEEP(*(.data.crm_settings))
        *(.data .data.*)
    } :data
    .bss (NOLOAD) : {
        HIDDEN(__bss_start = .);
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(16);
        HIDDEN(__module_object = .);
        . += 0x100;
        HIDDEN(__bss_end = .);
    } :data

    /DISCARD/ : { *(.note .note.*) *(.comment) *(.interp) }
}
