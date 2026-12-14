// Smooth gameplay camera. Platform-neutral so it can be unit tested on the PC.
#pragma once
#include <stdint.h>
#include <stddef.h>

// Native ordinary-gun pose control per radian of optical elevation.
#define CRM_AIM_CONTROL_GAIN 1.34f

// Native ray cast (main 0x10940): hit point and normal out, segment from -> to in world space.
typedef uint32_t (*cam_ray_fn)(float *hit, float *normal, float fx, float fy, float fz, float tx, float ty, float tz);

struct cam_env {
    cam_ray_fn ray;
    float *cam_store;     // native camera cache: eye xyz, target xyz (local), or NULL
    uint64_t tick, tick_hz;
    int aiming;
    // Non-zero while the player is in the melee stance (crm.c: state16 == STATE_KNIFE). The
    // native knife camera can drop the eye to leg height while the real view points steeply up,
    // so the module raises the eye and the target by the same local Y (the view vector is then
    // exactly the native one). Old callers leave it zero and get the previous behaviour.
    int melee;
    int follow_return;      // finish the aim-exit filter while the follow camera is still moving
    int walk_turn;          // an intentional orbit driven by the native quick-turn clip
};

struct cam_tune {
    float enter_frames, enter_max, blend_frames, exit_frames, max_frames, avg_turn;
    float cut_eye, cut_tgt, switch_len, switch_off, switch_frames, switch_hold, reset_jump, reset_dt;
    float k_in, out_omega, out_decay, aim_out_omega, aim_out_decay;
    float head_up, room_aim, room_follow, len_min_aim, len_min_follow, lift_step, lift_max, lift_up, lift_down, lift_hold;
    float probe_extra, probe_side, clear, aim_ray;
    float pitch_head, pitch_rate;
    float ret_window, ret_w;
    // v1.1 narrow-room stability: keep the follow camera from pumping in and out when a
    // nearby wall makes the collision length change every few frames.
    float narrow_room;        // native head distance below this is a narrow room (mm)
    float lift_up_narrow;     // slower tilt-in rate there
    float lift_db;            // tilt goal hysteresis (radians)
    float out_step;           // maximum outward release (mm per 60 Hz frame)
    // v1.1 knife stance: the native knife camera sometimes puts the eye at ankle height while
    // the real view points steeply up, so Leon's legs fill the picture. The eye is raised to a
    // floor derived from Leon's body height, and never through a ceiling.
    float knife_eye_frac;     // eye floor as a fraction of the head height above the feet (hips)
    float knife_clear;        // wanted clearance between the sight line and the body (mm)
    float knife_lift_max;     // never raise the eye more than this (mm)
    float knife_up;           // mm per 60 Hz frame toward the lift goal
    float knife_down;         // mm per 60 Hz frame back out (knife release)
};

struct cam_report {
    // d_native: hard limit along the boom actually used; d_probe: free length along the native boom
    float d_want, d_native, d_probe, d_smooth, d_final, blend;
    float eye[3], tgt[3], eye_w[3], tgt_w[3];
    float lift, lift_goal;    // boom tilt above the native elevation (radians) and its goal
    uint32_t blends, resets, switches;
    int aim;
    int left;                 // telemetry compatibility: always zero (fixed right shoulder)
    int native;               // the picture is the native one (right-shoulder follow, no blend or ease)
    int hold;                 // first aim frame: the previous picture is shown again
    float d_left, d_right;    // level free distances from the head to Leon's left and right
};

extern struct cam_tune crm_cam_tune;
int crm_camera_frame(uint8_t *frame, const struct cam_env *env, struct cam_report *rep);
void crm_camera_reset(void);
// The picture actually shown this frame (world), when it was the native one: later blends start
// from it (the native filter between the camera and the display moves it a little). If the
// picture carries the v1.1 knife offset, this call converts it back to the un-lifted base pose.
void crm_camera_shown(const float *eye_w, const float *tgt_w);
int crm_camera_renderable(const uint8_t *camera);
int crm_ordinary_gun_aim(uintptr_t main, const uint8_t *player, const uint8_t *game);
void crm_arm_hit_sight(uintptr_t main, const uint8_t *player, const uint8_t *game, const uint8_t *gun);
const float *crm_handgun_redraw_wall(uintptr_t main, const uint8_t *player, const uint8_t *game, const uint8_t *gun);
void crm_draw_grip_contact(uintptr_t main, unsigned slot, unsigned kind, float hit_x, float hit_z);
int crm_take_throw_pitch(uintptr_t main, uintptr_t player, float *normalized);
void crm_center_gun_stance(uintptr_t main, uint8_t *player);
void crm_remember_aim_entry(uintptr_t main);
void crm_recover_scope_wall(uintptr_t main, uint8_t *scope);
int crm_rifle_raise_view(uintptr_t main, float *eye, float *target);
// Display copy hook (crm.c), entered from crt0's crm_hook_display.
void crm_display_hook(uint8_t *dst, const uint8_t *src, size_t n, uintptr_t ret);
float crm_sinf(float x);
float crm_cosf(float x);
float crm_atan2f(float y, float x);
float crm_expneg(float w);
