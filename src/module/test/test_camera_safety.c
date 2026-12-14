// Exercise the final output, after pitch correction and transition blending.
#define main original_camera_tests
#include "test_camera.c"
#undef main

int main(void)
{
    int outside = 0, invalid = 0, samples = 0;
    float worst_margin = 1e9f;
    const float base_eye[3] = {-617, 1957, -1121}, base_target[3] = {-194, 1053, 1352};
    const float pivot[3] = {-242, 1606, -22};
    for (int back = 250; back <= 1750; back += 250)
    for (int side = 250; side <= 1000; side += 150)
    for (int ceiling = 1900; ceiling <= 3100; ceiling += 300) {
        crm_camera_reset(); reset_world();
        wall_z = M[11] - (float)back;
        wall_x = M[3] - (float)side;
        wall_y = M[7] + (float)ceiling;
        floor_y = M[7];
        for (int f = 0; f < 240; f++) {
            // Simulate a doorway/overhang and rapidly changing side clearance.
            wall_y = M[7] + (float)ceiling - (f >= 100 && f < 150 ? 180.0f : 0.0f);
            wall_x = M[3] - (float)side - (f < 100 ? 400.0f : 0.0f);
            float pitch = 0.95f * sinf(f * 0.035f), c = cosf(pitch), s = sinf(pitch);
            float eye[3], target[3];
            const float *input[2] = {base_eye, base_target};
            float *output[2] = {eye, target};
            for (int k = 0; k < 2; k++) {
                float y = input[k][1] - 1656, z = input[k][2] + 22;
                output[k][0] = input[k][0];
                output[k][1] = 1656 + c * y - s * z;
                output[k][2] = -22 + s * y + c * z;
            }
            struct out result = step(eye, pivot, target, 1);
            float *w = result.r.eye_w;
            float margin = fminf(w[1] - floor_y, fminf(w[0] - wall_x, fminf(w[2] - wall_z, wall_y - w[1])));
            worst_margin = fminf(worst_margin, margin);
            if (margin < -0.1f) {
                if (outside < 4) printf("outside: back=%d side=%d ceiling=%d frame=%d margin=%.1f\n", back, side, ceiling, f, margin);
                outside++;
            }
            if (!isfinite(w[0] + w[1] + w[2]) || dist3(result.eye, result.tgt) < 1.0f || result.r.left)
                invalid++;
            samples++;
        }
    }
    printf("Safety sweep: %d frames; outside=%d invalid=%d minimum wall margin=%.2f\n",
           samples, outside, invalid, worst_margin);
    return outside || invalid;
}
