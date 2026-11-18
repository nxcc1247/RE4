#include <stdint.h>
#include "camera.h"

typedef struct {
    float eye[3];
    float target[3];
    float roll;
    float fov;
} CameraPose;

enum {
    GAME = 0xb1ae08,
    PLAYER = 0x113b398,
    SMOOTHER_PTR = 0xb25e70,
    CHASE_MODE = 0x0a,
    LOOKAT_MODE = 0x0b,
    CONTROLLER_MODE = 0x54,
    CONTROLLER_CAMERA = 0x88,
    CONTROLLER_INTERPOLATION = 0x280,
    CONTROLLER_PROCESSOR = 0x7b0,
    CAMERA_POSE = 0xa4,
    CAMERA_BASIS = 0xc4,
    PROCESSOR_POSE = 0xac,
    SMOOTHER_FLAGS = 0xf8,
    SMOOTHER_POSE = 0x100,
    SMOOTHER_SAVED_FLAG = 0x12c,
    SMOOTHER_SAVED_POSE = 0x130,
};

static int valid_pose(const CameraPose *pose)
{
    float distance2 = 0.0f;
    for (unsigned axis = 0; axis < 3; ++axis) {
        float delta = pose->target[axis] - pose->eye[axis];
        distance2 += delta * delta;
    }
    return distance2 > 1.0f && distance2 < 1.0e12f &&
        __builtin_isfinite(pose->roll) && pose->fov > 1.0f && pose->fov < 179.0f;
}

int crm_camera_renderable(const uint8_t *camera)
{
    if (!valid_pose((const CameraPose *)(camera + CAMERA_POSE)))
        return 0;
    const float *matrix = (const float *)camera;
    const float *basis = (const float *)(camera + CAMERA_BASIS);
    for (unsigned i = 0; i < 12; ++i)
        if (!__builtin_isfinite(matrix[i]))
            return 0;
    for (unsigned i = 0; i < 9; ++i)
        if (!__builtin_isfinite(basis[i]))
            return 0;
    return 1;
}

static CameraPose player_pose(uintptr_t main)
{
    CameraPose pose = { .target = {0.0f, 1000.0f, 0.0f}, .fov = 45.0f };
    const uint8_t *player = *(const uint8_t *const *)(main + PLAYER);
    float yaw = 0.0f;
    if (player) {
        const float *position = (const float *)(player + 0xa4);
        for (unsigned axis = 0; axis < 3; ++axis)
            if (__builtin_fabsf(position[axis]) < 1.0e7f)
                pose.target[axis] += position[axis];
        float body_yaw = *(const float *)(player + 0xb4);
        if (__builtin_fabsf(body_yaw) < 16.0f)
            yaw = body_yaw;
    }
    pose.eye[0] = pose.target[0] - 2500.0f * crm_sinf(yaw);
    pose.eye[1] = pose.target[1] + 900.0f;
    pose.eye[2] = pose.target[2] - 2500.0f * crm_cosf(yaw);
    return pose;
}

static CameraPose fallback_pose(uintptr_t main)
{
    const uint8_t *game = *(const uint8_t *const *)(main + GAME);
    if (game) {
        const CameraPose *last = (const CameraPose *)(game + 0xa8 + CAMERA_POSE);
        if (valid_pose(last))
            return *last;
    }
    return player_pose(main);
}

void crm_lookat_construct(uint8_t *processor, const uint8_t *camera, uintptr_t main)
{
    const CameraPose *seed = (const CameraPose *)(camera + CAMERA_POSE);
    int valid_seed = valid_pose(seed);
    CameraPose pose = valid_seed ? *seed : fallback_pose(main);

    typedef void (*Construct)(uint8_t *, const uint8_t *);
    Construct native = (Construct)(main + 0x176d0);
    if (valid_seed) {
        native(processor, camera);
    } else {
        // The native constructor reads only the pose at +0xa4 from this argument.
        union {
            uint8_t bytes[CAMERA_POSE + sizeof(CameraPose)];
            struct { uint8_t storage[CAMERA_POSE]; CameraPose pose; } camera;
        } replacement = { .camera.pose = pose };
        native(processor, replacement.bytes);
    }
    CameraPose *initial = (CameraPose *)(processor + PROCESSOR_POSE);
    if (!valid_pose(initial))
        *initial = pose;
}

static void reset_transition(uint8_t *controller, CameraPose *interpolation,
                             uint8_t *smoother, const CameraPose *pose)
{
    *interpolation = *pose;
    float *frames = (float *)(interpolation + 1);
    frames[0] = frames[1] = 0.0f;
    // This flag makes the native smoother replace both history slots.
    *(uint32_t *)(smoother + SMOOTHER_FLAGS) |= 1u;
    uint8_t *processor = *(uint8_t **)(controller + CONTROLLER_PROCESSOR);
    if (processor && controller[CONTROLLER_MODE] == LOOKAT_MODE) {
        CameraPose *current = (CameraPose *)(processor + PROCESSOR_POSE);
        if (!valid_pose(current))
            *current = *pose;
    }
}

void crm_lookat_interpolate(CameraPose *interpolation, CameraPose *current, uintptr_t main)
{
    typedef void (*Interpolate)(CameraPose *, CameraPose *);
    Interpolate native = (Interpolate)(main + 0x13770);
    uint8_t *controller = (uint8_t *)interpolation - CONTROLLER_INTERPOLATION;
    if (controller[CONTROLLER_MODE] != LOOKAT_MODE) {
        native(interpolation, current);
        return;
    }

    uint8_t *smoother = *(uint8_t **)(main + SMOOTHER_PTR);
    CameraPose *recent = (CameraPose *)(smoother + SMOOTHER_POSE);
    float pending_frames = *(const float *)(interpolation + 1);
    int valid_current = valid_pose(current);
    CameraPose pose = valid_current ? *current :
        valid_pose(recent) ? *recent : fallback_pose(main);
    if (!valid_current)
        *current = pose;
    if (!valid_current || !__builtin_isfinite(pending_frames) ||
        (pending_frames > 0.0f && !valid_pose(interpolation)) ||
        !valid_pose(recent) || (smoother[SMOOTHER_SAVED_FLAG] &&
        !valid_pose((const CameraPose *)(smoother + SMOOTHER_SAVED_POSE))))
        reset_transition(controller, interpolation, smoother, &pose);

    native(interpolation, current);
    if (!valid_pose(interpolation))
        reset_transition(controller, interpolation, smoother, &pose);
}

void crm_camera_render(uint8_t *camera, uintptr_t main)
{
    typedef void (*MakeView)(uint8_t *);
    MakeView aim_view = (MakeView)(main + 0x5793d8);
    uint8_t *controller = camera - CONTROLLER_CAMERA;
    int mode = controller[CONTROLLER_MODE];
    if (mode != CHASE_MODE && mode != LOOKAT_MODE) {
        aim_view(camera);
        return;
    }

    CameraPose *pose = (CameraPose *)(camera + CAMERA_POSE);
    CameraPose seed = *pose;
    if (valid_pose(&seed)) {
        // The old aim hook runs after interpolation and can replace the target.
        aim_view(camera);
        if (crm_camera_renderable(camera))
            return;
        *pose = seed;
    } else {
        // A bad pose at this point may have reached both smoother history slots.
        *pose = fallback_pose(main);
        uint8_t *smoother = *(uint8_t **)(main + SMOOTHER_PTR);
        reset_transition(controller, (CameraPose *)(controller + CONTROLLER_INTERPOLATION),
                         smoother, pose);
        *(CameraPose *)(smoother + SMOOTHER_POSE) = *pose;
        *(CameraPose *)(smoother + SMOOTHER_SAVED_POSE) = *pose;
    }

    // For a vertical look direction, the native builder can reuse the prior right axis.
    __builtin_memset(camera, 0, 0x30);
    MakeView native = (MakeView)(main + 0x19f60);
    native(camera);
    if (!crm_camera_renderable(camera)) {
        *pose = player_pose(main);
        __builtin_memset(camera, 0, 0x30);
        native(camera);
    }
}
