// Smooth gameplay camera. Platform-neutral so it can be unit tested on the PC.
#pragma once
#include <stdint.h>
#include <stddef.h>

// Native ray cast (main 0x10940): hit point and normal out, segment from -> to in world space.
typedef uint32_t (*cam_ray_fn)(float *hit, float *normal, float fx, float fy, float fz, float tx, float ty, float tz);

struct cam_env {
    cam_ray_fn ray;
    float *cam_store;     // native camera cache: eye xyz, target xyz (local), or NULL
    uint64_t tick, tick_hz;
    int aiming;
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
// from it (the native filter between the camera and the display moves it a little).
void crm_camera_shown(const float *eye_w, const float *tgt_w);
// Display copy hook (crm.c), entered from crt0's crm_hook_display.
void crm_display_hook(uint8_t *dst, const uint8_t *src, size_t n, uintptr_t ret);
float crm_sinf(float x);
float crm_cosf(float x);
float crm_atan2f(float y, float x);
float crm_expneg(float w);
