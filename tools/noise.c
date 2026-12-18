/* Šum pro materiály ateliéru: gradientní šum 3D (fbm, hřbet) a buňkový šum (Worley F1, F2).
   Volá se přes ctypes nad poli float32 (x, y, z po trojicích). Překlad: gcc -O3 -shared -fPIC. */
#include <math.h>
#include <stdint.h>

static inline uint32_t hash3(int x, int y, int z, uint32_t seed) {
    uint32_t h = (uint32_t)x * 0x8da6b343u ^ (uint32_t)y * 0xd8163841u ^ (uint32_t)z * 0xcb1ab31fu ^ seed * 0x9e3779b9u;
    h ^= h >> 16; h *= 0x7feb352du; h ^= h >> 15; h *= 0x846ca68bu; h ^= h >> 16;
    return h;
}
static inline float grad(uint32_t h, float x, float y, float z) {
    switch (h & 15) {
        case 0: return x + y; case 1: return -x + y; case 2: return x - y; case 3: return -x - y;
        case 4: return x + z; case 5: return -x + z; case 6: return x - z; case 7: return -x - z;
        case 8: return y + z; case 9: return -y + z; case 10: return y - z; case 11: return -y - z;
        case 12: return x + y; case 13: return -x + y; case 14: return -y + z; default: return -y - z;
    }
}
static inline float fade(float t) { return t * t * t * (t * (t * 6 - 15) + 10); }
static inline float lerp(float a, float b, float t) { return a + (b - a) * t; }

static float perlin(float x, float y, float z, uint32_t seed) {
    int xi = (int)floorf(x), yi = (int)floorf(y), zi = (int)floorf(z);
    float xf = x - xi, yf = y - yi, zf = z - zi;
    float u = fade(xf), v = fade(yf), w = fade(zf);
    float a = lerp(grad(hash3(xi, yi, zi, seed), xf, yf, zf), grad(hash3(xi + 1, yi, zi, seed), xf - 1, yf, zf), u);
    float b = lerp(grad(hash3(xi, yi + 1, zi, seed), xf, yf - 1, zf), grad(hash3(xi + 1, yi + 1, zi, seed), xf - 1, yf - 1, zf), u);
    float c = lerp(grad(hash3(xi, yi, zi + 1, seed), xf, yf, zf - 1), grad(hash3(xi + 1, yi, zi + 1, seed), xf - 1, yf, zf - 1), u);
    float d = lerp(grad(hash3(xi, yi + 1, zi + 1, seed), xf, yf - 1, zf - 1), grad(hash3(xi + 1, yi + 1, zi + 1, seed), xf - 1, yf - 1, zf - 1), u);
    return lerp(lerp(a, b, v), lerp(c, d, v), w) * 0.7f;   /* přibližně -1..1 */
}

/* fbm: součet oktáv; sx, sy, sz natahují prostor (pruhy, kresba dřeva) */
void fbm3(const float *p, int n, float freq, float sx, float sy, float sz, int oct, float lac, float gain,
          int seed, float *out) {
    for (int i = 0; i < n; i++) {
        float x = p[3 * i] * freq * sx, y = p[3 * i + 1] * freq * sy, z = p[3 * i + 2] * freq * sz;
        float s = 0, a = 1, norm = 0;
        for (int o = 0; o < oct; o++) {
            s += a * perlin(x, y, z, (uint32_t)(seed + 131 * o));
            norm += a; a *= gain; x *= lac; y *= lac; z *= lac;
        }
        out[i] = s / norm;
    }
}

/* Worley: vzdálenost k nejbližšímu a druhému bodu (F1, F2) v jednotkách buňky */
void cell3(const float *p, int n, float freq, int seed, float *f1, float *f2, float *id) {
    for (int i = 0; i < n; i++) {
        float x = p[3 * i] * freq, y = p[3 * i + 1] * freq, z = p[3 * i + 2] * freq;
        int xi = (int)floorf(x), yi = (int)floorf(y), zi = (int)floorf(z);
        float d1 = 1e9f, d2 = 1e9f; uint32_t best = 0;
        for (int dz = -1; dz <= 1; dz++) for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
            uint32_t h = hash3(xi + dx, yi + dy, zi + dz, (uint32_t)seed);
            float px = xi + dx + (h & 1023) / 1023.0f, py = yi + dy + ((h >> 10) & 1023) / 1023.0f,
                  pz = zi + dz + ((h >> 20) & 1023) / 1023.0f;
            float d = sqrtf((px - x) * (px - x) + (py - y) * (py - y) + (pz - z) * (pz - z));
            if (d < d1) { d2 = d1; d1 = d; best = h; } else if (d < d2) d2 = d;
        }
        f1[i] = d1; f2[i] = d2; id[i] = (best & 0xffff) / 65535.0f;
    }
}
