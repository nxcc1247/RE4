// Special-weapon display-only aim view.
//
// The ordinary P4R1 optical chain (r8_aim_capture / r8_view_identity) deliberately
// rejects grenade and rifle controllers.  This module owns an independent,
// display-only session for those weapons: it captures the ray the player really
// saw before the aim press, selects a legal hit or far target, briefly anchors
// the display direction to that world point while the native ready camera
// settles, then keeps a constant angular offset on top of the still-live native
// aim.  It never writes player/weapon/camera control fields and never widens the
// shared camera classifier.
//
// Anchor lifetime (CRM_SV_ANCHOR).  The anchor exists only to hide the automatic
// aim-entry/ready camera.  It therefore ends at the first of:
//   * the native vertical control (wstate+0x28) moves by more than SV_CONTROL_EPS
//     - that accumulator carries the RS/gyro pitch input,
//   * the caller's verified real right-stick flag (in->right_stick) is set - the
//     mapped physical pair outside the native radial dead zone, exactly the
//     judgement P4R1's aim anchor uses.  Native yaw motion alone is NEVER input:
//     the ready/raise camera turns the picture by itself,
//   * the native camera settled (unchanged),
//   * the SV_FRAME_MAX guard.
// The handoff freezes the previous camera frame's calibration, so the native step
// produced by the input that triggered the takeover is shown rather than folded
// into the new offset.  Scope keeps its own optics (no third-person offset) and
// the session never re-adopts a post-press ray after release/scope/failed begin.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include "camera.h"

#define CRM_SV_KIND_NONE     0
#define CRM_SV_KIND_GRENADE  1
#define CRM_SV_KIND_RIFLE_A  2
#define CRM_SV_KIND_RIFLE_B  3

#define CRM_SV_OFF      0   // no session
#define CRM_SV_ANCHOR   1   // short initialization anchor to the captured target
#define CRM_SV_RELATIVE 2   // constant offset, native yaw/pitch still live
#define CRM_SV_SCOPE    3   // scope camera: no third-person correction
#define CRM_SV_INVALID  4   // failed closed for this aim press

struct crm_sv_identity {
    uintptr_t owner;        // player object (P)
    uintptr_t wstate;       // P+0x938
    uintptr_t gun;          // wstate+0x38 (heap gun object, NOT the controller code)
    uintptr_t ctl;          // main+0x1265A28 controller CODE function
    uintptr_t scene;        // P+0x668, 0 means unavailable
    uint32_t room;          // G+0x5020 packed room/life token
    uint32_t generation;    // main+0xB2CC4C reset generation (not B2C4C)
    uint32_t input_epoch;   // main+0xB2C7E0 (recorded for runtime alignment)
    int kind;               // CRM_SV_KIND_*
};

struct crm_sv_snapshot {
    float eye[3];
    float tgt[3];
};

struct crm_sv_input {
    struct crm_sv_identity id;
    float player[3];
    float control;          // wstate+0x28 native control (radians)
    float g_eye[3];         // current native display Eye (world)
    float g_tgt[3];         // current native display Target (world)
    int scope;              // camera mode 0x11
    int camera_tick;        // 1 only on the last display copy of a camera frame
    // Verified real right stick for this frame: the w0 of P4R1's
    // right_camera_vector (main+0x2B5A68), i.e. the mapped physical pair outside
    // its native radial dead zone (8/63).  The caller supplies it; 0 also means
    // the helper is not available for this build.  Never derived from the camera.
    int right_stick;
    uint32_t frame;
};

struct crm_sv_report {
    int phase;
    int kind;
    int have_target;
    uint32_t epoch;
    uint32_t frames;
    uint32_t stable;
    uint32_t hit_kind;      // 1 when the camera-collision ray reported bit0, else 0
    uint32_t ray_result;    // raw main+0x10940 result (bitmask, NOT 0x1D1980 kind)
    uint32_t clear_reason;
    float cap_g_yaw, cap_g_pitch;           // degrees, original G at the press
    float cap_shown_yaw, cap_shown_pitch;   // degrees, ray actually shown before it
    float target[3];                        // selected world target at capture
    float player[3];                        // owner origin at capture
    float off_yaw, off_pitch;               // radians
    float out_yaw, out_pitch;               // radians (display direction)
    float nat_yaw, nat_pitch;               // radians (native display direction)
};

// Starts one session for a new aim press.  The shown ray must be the ray the
// display really produced on the last normal frame, not the post-press G.
int crm_sv_begin(const struct crm_sv_identity *id,
                 const struct crm_sv_snapshot *shown,
                 const struct crm_sv_snapshot *g,
                 const float player[3], float control, uint32_t frame);
// Per-frame identity/scope/release lifetime.  Returns 1 while the session lives.
int crm_sv_tick(const struct crm_sv_identity *id, int scope, uint32_t frame);
// Captures (once), anchors or applies the constant offset.  Returns 1 when a
// finite display direction is available.  camera_tick marks the last display copy
// of a camera frame; only that copy advances the anchor lifetime.
int crm_sv_direction(const struct crm_sv_input *in, cam_ray_fn ray,
                     float *yaw, float *pitch);
// Once-only body/control seed source for the C6/C8 call boundary.  It returns
// the prepress shown yaw and the selected world target translated by player
// movement.  Identity, room, generation and scene must still match the live
// session; a missing target fails closed rather than falling back to postpress G.
int crm_sv_seed_for_body(const struct crm_sv_identity *id, const float player_now[3],
                         cam_ray_fn ray, float *body_yaw, float target[3]);
// Builds the displayed target at the original native display length.
int crm_sv_compose(const struct crm_sv_input *in, float yaw, float pitch,
                   float out_tgt[3]);
const struct crm_sv_report *crm_sv_report(void);
int crm_sv_active(void);
// Ends the session; reason is recorded for telemetry.  A failed begin uses the
// same fail-closed path so no later frame can adopt a post-press ray.
void crm_sv_cancel(uint32_t reason);
void crm_sv_reset(void);