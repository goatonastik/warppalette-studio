#include <stdint.h>
#include <stddef.h>

#define EXPORT __declspec(dllexport)

static int same_alpha_region(int source, int target, int tolerance) {
    return (!source == !target)
        && source - target <= tolerance && target - source <= tolerance;
}

/* The input buffer carries accumulated error between row blocks. */
EXPORT void diffuse(float *work, const uint8_t *palette, int count, uint8_t *indices,
                    const uint8_t *active, const uint8_t *alpha, int width, int height,
                    int start, int end, int serpentine, int barrier, int tolerance, float strength,
                    const int *taps, int tap_count, int divisor) {
    for (int y = start; y < end; ++y) {
        int direction = (serpentine && (y % 2)) ? -1 : 1;
        int first = direction == 1 ? 0 : width - 1;
        for (int step = 0; step < width; ++step) {
            int x = first + step * direction;
            size_t pixel = (size_t)y * width + x;
            float *rgb = work + pixel * 3;
            float value[3];
            for (int c = 0; c < 3; ++c)
                value[c] = rgb[c] < 0 ? 0 : rgb[c] > 255 ? 255 : rgb[c];
            float best = 1e30f;
            int chosen = 0;
            for (int i = 0; i < count; ++i) {
                float r = value[0] - palette[3*i];
                float g = value[1] - palette[3*i+1];
                float b = value[2] - palette[3*i+2];
                float distance = r*r + g*g + b*b;
                if (distance < best) {
                    best = distance;
                    chosen = i;
                }
            }
            indices[pixel] = (uint8_t)chosen;
            if (!active[pixel]) continue;

            float unit_error[3];
            for (int c = 0; c < 3; ++c)
                unit_error[c] = (value[c] - palette[3*chosen+c]) * (strength / divisor);
            for (int t = 0; t < tap_count; ++t) {
                int dx = taps[3*t] * direction, dy = taps[3*t+1];
                int nx = x + dx, ny = y + dy;
                if (nx < 0 || nx >= width || ny >= height) continue;
                size_t target = (size_t)ny * width + nx;
                if (!active[target]) continue;
                if (barrier) {
                    if (!same_alpha_region(alpha[pixel], alpha[target], tolerance)) continue;
                    int blocked = 0;
                    /* Check the intervening cells for long and diagonal taps. */
                    for (int j = 0; j <= dy && !blocked; ++j) {
                        int span = dx < 0 ? -dx : dx;
                        for (int i = 0; i <= span; ++i) {
                            size_t crossed = (size_t)(y+j) * width + x + (dx < 0 ? -i : i);
                            if (!same_alpha_region(alpha[pixel], alpha[crossed], tolerance) || !active[crossed]) {
                                blocked = 1;
                                break;
                            }
                        }
                    }
                    if (blocked) continue;
                }
                float weight = (float)taps[3*t+2];
                for (int c = 0; c < 3; ++c)
                    work[target*3+c] += unit_error[c] * weight;
            }
        }
    }
}

static unsigned get_neighbors(uint32_t pixel, uint32_t width, uint32_t total, uint32_t *neighbors) {
    unsigned count = 0;
    uint32_t x = pixel % width;
    if (x) neighbors[count++] = pixel - 1;
    if (x + 1 < width) neighbors[count++] = pixel + 1;
    if (pixel >= width) neighbors[count++] = pixel - width;
    if (pixel < total - width) neighbors[count++] = pixel + width;
    return count;
}

/* Label all palette colors in one walk over the indexed image. */
EXPORT void cleanup_speckles(const uint8_t *indices, const uint8_t *allowed,
                              const uint8_t *interior, uint8_t *result, uint8_t *seen,
                              uint32_t *queue, uint32_t *boundary,
                              uint32_t width, uint32_t total, uint32_t start,
                              uint32_t stop, uint32_t max_size) {
    uint32_t neighbors[4];
    for (uint32_t pixel = start; pixel < stop; ++pixel) {
        if (!allowed[pixel] || seen[pixel]) continue;
        uint8_t color = indices[pixel];
        uint32_t count = 1;
        int entirely_interior = 1;
        queue[0] = pixel;
        seen[pixel] = 1;
        for (uint32_t read = 0; read < count; ++read) {
            uint32_t point = queue[read];
            entirely_interior &= interior[point] != 0;
            unsigned degree = get_neighbors(point, width, total, neighbors);
            for (unsigned i = 0; i < degree; ++i) {
                uint32_t next = neighbors[i];
                if (allowed[next] && !seen[next] && indices[next] == color) {
                    seen[next] = 1;
                    queue[count++] = next;
                }
            }
        }
        if (!entirely_interior || count > max_size) continue;

        uint32_t histogram[256] = {0};
        uint32_t stamp = pixel + 1;
        for (uint32_t i = 0; i < count; ++i) {
            unsigned degree = get_neighbors(queue[i], width, total, neighbors);
            for (unsigned n = 0; n < degree; ++n) {
                uint32_t edge = neighbors[n];
                if (indices[edge] != color && boundary[edge] != stamp) {
                    boundary[edge] = stamp;
                    ++histogram[indices[edge]];
                }
            }
        }
        uint32_t best_count = 0;
        uint8_t best = color;
        for (unsigned i = 0; i < 256; ++i) {
            if (histogram[i] > best_count) {
                best_count = histogram[i];
                best = (uint8_t)i;
            }
        }
        for (uint32_t i = 0; i < count; ++i) result[queue[i]] = best;
    }
}
