// Applied to the event decision AFTER the original pad or escape-count read.
// step: handler, setting bit, decision, native progress, native idle.
step scene_1bca6c, 1, 0x1bca6c, 0x1bca70, 0x1bcaac
step scene_179a3c, 1, 0x179a3c, 0x179a40, 0x179a50
step scene_20823c, 1, 0x20823c, 0x208240, 0x20824c
step scene_2e770c, 1, 0x2e770c, 0x2e7710, 0x2e7738
step scene_3ecf34, 1, 0x3ecf34, 0x3ecf38, 0x3ecf68
step scene_3eeeb0, 1, 0x3eeeb0, 0x3eeeb4, 0x3eeec8
step scene_3eef60, 1, 0x3eef60, 0x3eef64, 0x3eef78
step scene_41f810, 1, 0x41f810, 0x41f828, 0x41f814
step scene_41f824, 1, 0x41f824, 0x41f828, 0x41f838
step scene_448bcc, 1, 0x448bcc, 0x448bd0, 0x448be0
step scene_448c78, 1, 0x448c78, 0x448c7c, 0x448c8c
step scene_39af4c, 1, 0x39af4c, 0x39af50, 0x39afcc
step scene_3adf30, 1, 0x3adf30, 0x3adf34, 0x3adc2c
step scene_3bf0b8, 1, 0x3bf0b8, 0x3bf0bc, 0x3bf138
step scene_3e9f00, 1, 0x3e9f00, 0x3e9f04, 0x3e9c0c
step boss_10432c, 3, 0x10432c, 0x104330, 0x10433c
step boss_104ce4, 3, 0x104ce4, 0x104ce8, 0x104cf4
step boss_104da8, 3, 0x104da8, 0x104dac, 0x104f78
step boss_306ef8, 3, 0x306ef8, 0x306efc, 0x306f58

// escape: native condition, taken target and whether that path releases the grab.
// select_escape: native registers used to select the escape action priority.
escape grab_b7f24, 0xb7f24, lo, 0xb7f64, 0
select_escape grab_b9194, 0xb9194, w20, w24
escape grab_b91a0, 0xb91a0, lo, 0xb91b0, 0
// Native struggle check before the grab branches on health and animation time.
escape grab_b94a4, 0xb94a4, hs, 0xb94b4, 1
escape grab_baca0, 0xbaca0, hi, 0xbacc8, 1
select_escape grab_baf50, 0xbaf50, w21, w25
escape grab_baf5c, 0xbaf5c, lo, 0xbaf6c, 0
escape grab_bbdbc, 0xbbdbc, lo, 0xbbf4c, 0
// Successful timed struggles skip the two immediate grab-damage calls.
escape grab_e3910, 0xe3910, hi, 0xe3928, 1
escape grab_ebcd0, 0xebcd0, hi, 0xebce8, 1
escape grab_fe470, 0xfe470, lo, 0xfe47c, 0
escape grab_11de14, 0x11de14, lo, 0x11e1b0, 0
escape grab_12291c, 0x12291c, lo, 0x122c44, 0
escape grab_13ff18, 0x13ff18, hs, 0x13ff2c, 1
escape grab_1427a0, 0x1427a0, lo, 0x1428e0, 0
escape grab_143680, 0x143680, lo, 0x143830, 0
escape grab_14cf5c, 0x14cf5c, ls, 0x14d020, 0
escape grab_14e208, 0x14e208, lo, 0x14e22c, 0
escape grab_15b1f8, 0x15b1f8, lo, 0x15b224, 0
escape grab_15d0a0, 0x15d0a0, lo, 0x15d114, 0
escape grab_1721b8, 0x1721b8, lo, 0x1721c4, 0
escape grab_197d88, 0x197d88, lo, 0x197d9c, 0
