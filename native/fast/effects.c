/* The inner loops of some effects (core/skin_maker/effects.py). These run on the thread that calls them: an effect is worked out
   for many tiles at once on the app's own threads. Part of fast64.dll, see fast.c. */

#include <immintrin.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "system.h"
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;

/* ------------------------------------------------------------------------ texels at any places */
static __inline __m256i way(__m256i a, __m256i b, __m256i t) {             /* t (twice in 32 bits): so many 256ths from a to b */
    const __m256i odd = _mm256_set1_epi32(0x00FF00FF), half = _mm256_set1_epi16(128), rest = _mm256_sub_epi16(_mm256_set1_epi16(256), t);
    __m256i low = _mm256_add_epi16(_mm256_mullo_epi16(_mm256_and_si256(a, odd), rest), _mm256_mullo_epi16(_mm256_and_si256(b, odd), t));
    __m256i high = _mm256_add_epi16(_mm256_mullo_epi16(_mm256_and_si256(_mm256_srli_epi32(a, 8), odd), rest),
                                    _mm256_mullo_epi16(_mm256_and_si256(_mm256_srli_epi32(b, 8), odd), t));
    low = _mm256_srli_epi16(_mm256_add_epi16(low, half), 8);
    return _mm256_or_si256(low, _mm256_andnot_si256(odd, _mm256_add_epi16(high, half)));
}

static __inline __m256i eight(const int *texels, int width, __m256i left, __m256i top, __m256 x, __m256 y, int smooth) {
    const __m256 x0 = _mm256_floor_ps(x), y0 = _mm256_floor_ps(y), whole = _mm256_set1_ps(256), half = _mm256_set1_ps(0.5f);
    const __m256i wide = _mm256_set1_epi32(width);
    __m256i at = _mm256_add_epi32(_mm256_mullo_epi32(_mm256_sub_epi32(_mm256_cvttps_epi32(y0), top), wide),
                                  _mm256_sub_epi32(_mm256_cvttps_epi32(x0), left)), tx, ty, a, b, c, d;
    if (!smooth) return _mm256_i32gather_epi32(texels, at, 4);
    tx = _mm256_cvttps_epi32(_mm256_add_ps(_mm256_mul_ps(_mm256_sub_ps(x, x0), whole), half));
    ty = _mm256_cvttps_epi32(_mm256_add_ps(_mm256_mul_ps(_mm256_sub_ps(y, y0), whole), half));
    tx = _mm256_or_si256(tx, _mm256_slli_epi32(tx, 16)), ty = _mm256_or_si256(ty, _mm256_slli_epi32(ty, 16));
    a = _mm256_i32gather_epi32(texels, at, 4), b = _mm256_i32gather_epi32(texels + 1, at, 4);
    c = _mm256_i32gather_epi32(texels + width, at, 4), d = _mm256_i32gather_epi32(texels + width + 1, at, 4);
    return way(way(a, b, tx), way(c, d, tx), ty);
}

/* ``count`` places in a picture of ``width`` texels a row whose first one is at left, top. All of them (and, for smooth ones, their
   neighbours to the right and below) have to be inside. */
API void fast_places(u32 *out, const float *x, const float *y, int64_t count, const int *texels, int width, int left, int top, int smooth) {
    const __m256i l = _mm256_set1_epi32(left), t = _mm256_set1_epi32(top);
    int64_t i = 0;
    for (; i + 8 <= count; i += 8)
        _mm256_storeu_si256((__m256i *)(out + i), eight(texels, width, l, t, _mm256_loadu_ps(x + i), _mm256_loadu_ps(y + i), smooth));
    if (i < count) {
        float a[8], b[8];
        u32 made[8];
        int j, rest = (int)(count - i);
        for (j = 0; j < 8; j++) a[j] = x[i + (j < rest ? j : 0)], b[j] = y[i + (j < rest ? j : 0)];
        _mm256_storeu_si256((__m256i *)made, eight(texels, width, l, t, _mm256_loadu_ps(a), _mm256_loadu_ps(b), smooth));
        memcpy(out + i, made, rest * 4);
    }
}

/* Add the texels of a picture that lies turned, larger or smaller under the tile to ``total`` (four 16-bit sums a texel; the sides
   are multiples of 8). m: x = m0 * column + m1 * row + m2, y = m3 * column + m4 * row + m5; low and high: the places are kept in there. */
API void fast_pile(u16 *total, int side, const float *m, const float *low, const float *high, const int *texels, int width, int left, int top) {
    const __m256i l = _mm256_set1_epi32(left), t = _mm256_set1_epi32(top), none = _mm256_setzero_si256();
    const __m256 low_x = _mm256_set1_ps(low[0]), low_y = _mm256_set1_ps(low[1]), high_x = _mm256_set1_ps(high[0]), high_y = _mm256_set1_ps(high[1]);
    int column, row;
    for (row = 0; row < side; row++) {
        const __m256 px = _mm256_set1_ps(m[1] * row + m[2]), py = _mm256_set1_ps(m[4] * row + m[5]);
        for (column = 0; column < side; column += 8, total += 32) {
            const __m256 at = _mm256_add_ps(_mm256_set1_ps((float)column), _mm256_setr_ps(0, 1, 2, 3, 4, 5, 6, 7));
            const __m256 x = _mm256_add_ps(_mm256_mul_ps(at, _mm256_set1_ps(m[0])), px), y = _mm256_add_ps(_mm256_mul_ps(at, _mm256_set1_ps(m[3])), py);
            const __m256i made = eight(texels, width, l, t, _mm256_min_ps(_mm256_max_ps(x, low_x), high_x), _mm256_min_ps(_mm256_max_ps(y, low_y), high_y), 1);
            const __m256i a = _mm256_unpacklo_epi8(made, none), b = _mm256_unpackhi_epi8(made, none);
            __m256i *to = (__m256i *)total;
            _mm256_storeu_si256(to, _mm256_add_epi16(_mm256_loadu_si256(to), _mm256_permute2x128_si256(a, b, 0x20)));
            _mm256_storeu_si256(to + 1, _mm256_add_epi16(_mm256_loadu_si256(to + 1), _mm256_permute2x128_si256(a, b, 0x31)));
        }
    }
}

/* ------------------------------------------------------------------------ what is around a texel */
typedef struct {
    float *out;                             /* (h - 2 * reach) * (w - 2 * reach) * channels */
    const u8 *texels;                       /* h * w * channels */
    const int32_t *half;                    /* the rows of the circle: so far to the left and right; 2 * tall + 1 of them */
    const float *weight;                    /* similar: marks * 256, how much a value counts for each mark, then the same times the value */
    int32_t w, h, channels, reach, tall, marks;
    float share, spare;
} Around;

#define STEPS 24

static __forceinline float at_share(const u64 *found, int first, int last, double goal, float least, float most, double unit) {
    const double width = 255.0 / STEPS;
    double total = 0, here = 0, mean, way_, low, room;
    int i;
    for (i = first; i <= last; i++) {
        here = (double)(found[i] >> 32), total += here;
        if (total >= goal) break;
    }
    if (i > last) i = last;
    mean = here > 0 ? (double)(u32)found[i] / here * unit : 0;
    way_ = here > 0 ? (goal - total + here) / here : 0;
    way_ = way_ < 0 ? 0 : way_ > 1 ? 1 : way_;
    low = i * width, room = mean - low < low + width - mean ? mean - low : low + width - mean;
    mean += (2 * way_ - 1) * (room > 0 ? room : 0);
    return (float)(mean < least ? least : mean > most ? most : mean);
}

/* In every channel the value that ``share`` of the texels in a circle are not above. */
API int fast_ranked(const Around *a) {
    const int w = a->w, h = a->h, n = a->channels, reach = a->reach, tall = a->tall, wide = w - 2 * reach, high = h - 2 * reach;
    u64 of[256];
    u8 step[256], *plane = malloc((size_t)w * h);
    int channel, i, x, y, dy, area = 0;
    if (!plane) return 0;
    for (i = 0; i < 256; i++) step[i] = (u8)(i * STEPS / 255 < STEPS - 1 ? i * STEPS / 255 : STEPS - 1), of[i] = (u64)1 << 32 | i;
    for (dy = -tall; dy <= tall; dy++) area += 2 * a->half[dy + tall] + 1;
    for (channel = 0; channel < n; channel++) {
        u8 first = 255, last = 0;
        for (i = 0; i < w * h; i++) {
            const u8 v = plane[i] = a->texels[(size_t)i * n + channel];
            if (v < first) first = v;
            if (v > last) last = v;
        }
        for (y = 0; y < high; y++) {
            float *out = a->out + (size_t)y * wide * n + channel;
            u64 found[STEPS] = {0};
            if (first == last) { for (x = 0; x < wide; x++) out[(size_t)x * n] = first; continue; }
            for (dy = -tall; dy <= tall; dy++) {
                const u8 *row = plane + (size_t)(y + reach + dy) * w + reach;
                const int half = a->half[dy + tall];
                for (i = -half; i <= half; i++) found[step[row[i]]] += of[row[i]];
            }
            for (x = 0; ; x++) {
                out[(size_t)x * n] = at_share(found, step[first], step[last], (double)a->share * area, first, last, 1);
                if (x == wide - 1) break;
                for (dy = -tall; dy <= tall; dy++) {
                    const u8 *row = plane + (size_t)(y + reach + dy) * w + reach + x;
                    const int half = a->half[dy + tall];
                    const u8 comes = row[half + 1], goes = row[-half];
                    if (comes != goes) found[step[comes]] += of[comes], found[step[goes]] -= of[goes];
                }
            }
        }
    }
    free(plane);
    return 1;
}

static float mean_near(const u16 *found, const float *weight, const float *heavy, int low, int high, float area, float mark) {
    __m256 total = _mm256_setzero_ps(), sum = total;
    __m128 a, b;
    float t, s;
    int i;
    for (i = low & ~7; i <= high; i += 8) {
        const __m256 count = _mm256_cvtepi32_ps(_mm256_cvtepu16_epi32(_mm_loadu_si128((const __m128i *)(found + i))));
        total = _mm256_add_ps(total, _mm256_mul_ps(count, _mm256_loadu_ps(weight + i)));
        sum = _mm256_add_ps(sum, _mm256_mul_ps(count, _mm256_loadu_ps(heavy + i)));
    }
    a = _mm_add_ps(_mm256_castps256_ps128(total), _mm256_extractf128_ps(total, 1)), b = _mm_add_ps(_mm256_castps256_ps128(sum), _mm256_extractf128_ps(sum, 1));
    a = _mm_hadd_ps(a, b), a = _mm_hadd_ps(a, a);
    t = _mm_cvtss_f32(a), s = _mm_cvtss_f32(_mm_shuffle_ps(a, a, 1));
    return t > 1e-4f * area ? s / t : mark;
}

/* The mean of the texels in a circle that are not much different. */
API int fast_similar(const Around *a) {
    const int w = a->w, h = a->h, n = a->channels, reach = a->reach, tall = a->tall, wide = w - 2 * reach, high = h - 2 * reach, marks = a->marks;
    const float *heavy = a->weight + (size_t)marks * 256;
    int from[64], to[64], channel, i, x, y, dy, area = 0;
    u8 *plane = malloc((size_t)w * h);
    if (!plane || marks > 64) { free(plane); return 0; }
    for (dy = -tall; dy <= tall; dy++) area += 2 * a->half[dy + tall] + 1;
    for (i = 0; i < marks; i++) {
        const float *row = a->weight + (size_t)i * 256;
        for (from[i] = 0; from[i] < 255 && !(row[from[i]] > 0); from[i]++);
        for (to[i] = 255; to[i] > 0 && !(row[to[i]] > 0); to[i]--);
    }
    for (channel = 0; channel < n; channel++) {
        u8 first = 255, last = 0;
        for (i = 0; i < w * h; i++) {
            const u8 v = plane[i] = a->texels[(size_t)i * n + channel];
            if (v < first) first = v;
            if (v > last) last = v;
        }
        for (y = 0; y < high; y++) {
            float *out = a->out + (size_t)y * wide * n + channel;
            u16 found[256] = {0};
            if (first == last) { for (x = 0; x < wide; x++) out[(size_t)x * n] = first; continue; }
            for (dy = -tall; dy <= tall; dy++) {
                const u8 *row = plane + (size_t)(y + reach + dy) * w + reach;
                const int half = a->half[dy + tall];
                for (i = -half; i <= half; i++) found[row[i]]++;
            }
            for (x = 0; ; x++) {
                const float at = plane[(size_t)(y + reach) * w + reach + x] / 255.0f * (marks - 1);
                const int low = (int)at < marks - 2 ? (int)at : marks - 2;
                const float one = mean_near(found, a->weight + (size_t)low * 256, heavy + (size_t)low * 256, from[low], to[low], (float)area, 255.0f * low / (marks - 1));
                const float two = mean_near(found, a->weight + (size_t)(low + 1) * 256, heavy + (size_t)(low + 1) * 256, from[low + 1], to[low + 1], (float)area, 255.0f * (low + 1) / (marks - 1));
                out[(size_t)x * n] = one + (two - one) * (at - low);
                if (x == wide - 1) break;
                for (dy = -tall; dy <= tall; dy++) {
                    const u8 *row = plane + (size_t)(y + reach + dy) * w + reach + x;
                    const int half = a->half[dy + tall];
                    found[row[half + 1]]++, found[row[-half]]--;
                }
            }
        }
    }
    free(plane);
    return 1;
}

/* The mean colour of the brightness (``grey``: 0 to steps - 1) that is most frequent in a square of 2 * size + 1 texels a side.
   out: w * h * 4; within ``size`` of the edge nothing is written. */
static __forceinline __m128i texel(const void *texels, size_t at, int wide) {
    return wide ? _mm_cvtepu16_epi32(_mm_loadl_epi64((const __m128i *)((const u16 *)texels + at * 4))) :
                  _mm_cvtepu8_epi32(_mm_cvtsi32_si128(*(const int *)((const u8 *)texels + at * 4)));
}

static __forceinline void oil(float *out, const void *texels, const u8 *grey, int w, int h, int size, int steps, int wide) {
    int x, y, dx, dy, i;
    for (y = size; y < h - size; y++) {
        __m128i sums[256];
        int32_t count[264] = {0};
        for (i = 0; i < steps; i++) sums[i] = _mm_setzero_si128();
        for (dy = -size; dy <= size; dy++)
            for (dx = 0; dx <= 2 * size; dx++) {
                const size_t at = (size_t)(y + dy) * w + dx;
                count[grey[at]]++;
                sums[grey[at]] = _mm_add_epi32(sums[grey[at]], texel(texels, at, wide));
            }
        for (x = size; ; x++) {
            int most = 0, best = 0;
            __m256i top = _mm256_setzero_si256();
            __m128i t;
            for (i = 0; i < steps; i += 8) top = _mm256_max_epi32(top, _mm256_loadu_si256((const __m256i *)(count + i)));
            t = _mm_max_epi32(_mm256_castsi256_si128(top), _mm256_extracti128_si256(top, 1));
            t = _mm_max_epi32(t, _mm_shuffle_epi32(t, 0x4E)), t = _mm_max_epi32(t, _mm_shuffle_epi32(t, 0xB1)), most = _mm_cvtsi128_si32(t);
            while (count[best] != most) best++;
            _mm_storeu_ps(out + ((size_t)y * w + x) * 4, _mm_div_ps(_mm_cvtepi32_ps(sums[best]), _mm_set1_ps((float)(most > 0 ? most : 1) * (wide ? 257 : 1))));
            if (x == w - size - 1) break;
            for (dy = -size; dy <= size; dy++) {
                const size_t in = (size_t)(y + dy) * w + x + size + 1, gone = in - 2 * size - 1;
                count[grey[in]]++, count[grey[gone]]--;
                sums[grey[in]] = _mm_add_epi32(sums[grey[in]], texel(texels, in, wide));
                sums[grey[gone]] = _mm_sub_epi32(sums[grey[gone]], texel(texels, gone, wide));
            }
        }
    }
}

API void fast_oil(float *out, const u8 *texels, const u8 *grey, int w, int h, int size, int steps) { oil(out, texels, grey, w, h, size, steps, 0); }

/* With texels of 16 bits a channel; ``size`` up to 90. */
API void fast_oil_wide(float *out, const u16 *texels, const u8 *grey, int w, int h, int size, int steps) { oil(out, texels, grey, w, h, size, steps, 1); }

/* ------------------------------------------------------------------------ fractals */
/* How many steps z -> z * z + c takes to be ``bound`` or more away (squared), and how far it is then. ``step``: ``most`` for those
   that do not leave. The count is a multiple of 16. */
API void fast_escape(int32_t *step, double *far_, const double *x, const double *y, const double *cx, const double *cy, int64_t count, int most, double bound) {
    const __m256d edge = _mm256_set1_pd(bound), two = _mm256_set1_pd(2);
    int64_t at;
    for (at = 0; at < count; at += 16) {
        __m256d a[4], b[4], p[4], q[4];
        int k, j, i, left = 0xFFFF;
        for (k = 0; k < 4; k++)
            a[k] = _mm256_loadu_pd(x + at + k * 4), b[k] = _mm256_loadu_pd(y + at + k * 4), p[k] = _mm256_loadu_pd(cx + at + k * 4), q[k] = _mm256_loadu_pd(cy + at + k * 4);
        for (j = 0; j < 16; j++) step[at + j] = most, far_[at + j] = 1;
        for (i = 0; i < most && left; i++) {
            __m256d s[4];
            int gone = 0;
            for (k = 0; k < 4; k++) {
                const __m256d xx = _mm256_mul_pd(a[k], a[k]), yy = _mm256_mul_pd(b[k], b[k]);
                s[k] = _mm256_add_pd(xx, yy);
                gone |= _mm256_movemask_pd(_mm256_cmp_pd(s[k], edge, _CMP_GE_OQ)) << (k * 4);
                b[k] = _mm256_add_pd(_mm256_mul_pd(_mm256_mul_pd(two, a[k]), b[k]), q[k]);
                a[k] = _mm256_add_pd(_mm256_sub_pd(xx, yy), p[k]);
            }
            if (gone & left) {
                double some[16];
                for (k = 0; k < 4; k++) _mm256_storeu_pd(some + k * 4, s[k]);
                for (j = 0; j < 16; j++)
                    if (gone & left & (1 << j)) step[at + j] = i, far_[at + j] = some[j];
                left &= ~gone;
            }
        }
    }
}

/* The value with ``rank`` smaller ones before it in a square of ``side`` texels, in every channel. */
API int fast_rank(const Around *a, int side, int rank) {
    const int w = a->w, h = a->h, n = a->channels, reach = a->reach, wide = w - 2 * reach, high = h - 2 * reach, half = side / 2;
    int channel, i, x, y, dy;
    u8 *plane = malloc((size_t)w * h);
    if (!plane) return 0;
    for (channel = 0; channel < n; channel++) {
        for (i = 0; i < w * h; i++) plane[i] = a->texels[(size_t)i * n + channel];
        for (y = 0; y < high; y++) {
            float *out = a->out + (size_t)y * wide * n + channel;
            const u8 *row = plane + (size_t)(y + reach - half) * w + reach;
            u16 found[256] = {0};
            int value = 0, below = 0;                   /* below: how many are smaller than ``value`` */
            for (dy = 0; dy < side; dy++)
                for (i = -half; i <= half; i++) found[row[(size_t)dy * w + i]]++;
            for (x = 0; ; x++) {
                while (below > rank) below -= found[--value];
                while (below + found[value] <= rank) below += found[value++];
                out[(size_t)x * n] = (float)value;
                if (x == wide - 1) break;
                for (dy = 0; dy < side; dy++) {
                    const u8 comes = row[(size_t)dy * w + x + half + 1], goes = row[(size_t)dy * w + x - half];
                    found[comes]++, found[goes]--;
                    below += (comes < value) - (goes < value);
                }
            }
        }
    }
    free(plane);
    return 1;
}

/* ------------------------------------------------------------------------ the same for pictures with 16 bits a channel */
/* Here the texels of ``Around`` are floats from 0 to 255; they are counted as whole numbers from 0 to 65535. */
#define UNIT (1 / 257.0)

static void words(u16 *plane, const float *texels, int count, int n, int *first, int *last) {
    int i, least = 65535, most = 0;
    for (i = 0; i < count; i++) {
        const float v = texels[(size_t)i * n] * 257 + 0.5f;
        const int whole = v > 0 ? v < 65535 ? (int)v : 65535 : 0;
        plane[i] = (u16)whole;
        if (whole < least) least = whole;
        if (whole > most) most = whole;
    }
    *first = least, *last = most;
}

API int fast_ranked_fine(const Around *a) {
    const int w = a->w, h = a->h, n = a->channels, reach = a->reach, tall = a->tall, wide = w - 2 * reach, high = h - 2 * reach;
    const float *texels = (const float *)a->texels;
    u16 *plane = malloc((size_t)w * h * 3);
    u8 *step = (u8 *)(plane + (size_t)w * h);
    int channel, i, x, y, dy, area = 0;
    if (!plane) return 0;
    for (dy = -tall; dy <= tall; dy++) area += 2 * a->half[dy + tall] + 1;
    for (channel = 0; channel < n; channel++) {
        int first, last, low, top;
        words(plane, texels + channel, w * h, n, &first, &last);
        for (i = 0; i < w * h; i++) step[i] = (u8)(plane[i] * STEPS / 65535 < STEPS - 1 ? plane[i] * STEPS / 65535 : STEPS - 1);
        low = first * STEPS / 65535 < STEPS - 1 ? first * STEPS / 65535 : STEPS - 1, top = last * STEPS / 65535 < STEPS - 1 ? last * STEPS / 65535 : STEPS - 1;
        for (y = 0; y < high; y++) {
            float *out = a->out + (size_t)y * wide * n + channel;
            u64 found[STEPS] = {0};
            if (first == last) { for (x = 0; x < wide; x++) out[(size_t)x * n] = (float)(first * UNIT); continue; }
            for (dy = -tall; dy <= tall; dy++) {
                const size_t at = (size_t)(y + reach + dy) * w + reach;
                const int half = a->half[dy + tall];
                for (i = -half; i <= half; i++) found[step[at + i]] += (u64)1 << 32 | plane[at + i];
            }
            for (x = 0; ; x++) {
                out[(size_t)x * n] = at_share(found, low, top, (double)a->share * area, (float)(first * UNIT), (float)(last * UNIT), UNIT);
                if (x == wide - 1) break;
                for (dy = -tall; dy <= tall; dy++) {
                    const size_t at = (size_t)(y + reach + dy) * w + reach + x;
                    const int half = a->half[dy + tall];
                    const size_t comes = at + half + 1, goes = at - half;
                    found[step[comes]] += (u64)1 << 32 | plane[comes], found[step[goes]] -= (u64)1 << 32 | plane[goes];
                }
            }
        }
    }
    free(plane);
    return 1;
}

#define BINS 4096

/* ``mark``: from 0 to 65535, ``slope``: how much less a value counts for every step it is away from it. What is in a bin counts as
   much as its mean does. */
static float fine_near(const int32_t *count, const int32_t *sum, int low, int high, float area, float mark, float slope) {
    const __m256 center = _mm256_set1_ps(mark), less = _mm256_set1_ps(slope), one = _mm256_set1_ps(1), none = _mm256_setzero_ps(), sign = _mm256_set1_ps(-0.0f);
    __m256 total = none, all = none;
    __m128 a, b;
    float t, s;
    int i;
    for (i = low & ~7; i <= high; i += 8) {
        const __m256 c = _mm256_cvtepi32_ps(_mm256_loadu_si256((const __m256i *)(count + i)));
        const __m256 away = _mm256_sub_ps(_mm256_div_ps(_mm256_cvtepi32_ps(_mm256_loadu_si256((const __m256i *)(sum + i))), _mm256_max_ps(c, one)), center);
        const __m256 much = _mm256_mul_ps(c, _mm256_max_ps(_mm256_sub_ps(one, _mm256_mul_ps(_mm256_andnot_ps(sign, away), less)), none));
        total = _mm256_add_ps(total, much);
        all = _mm256_add_ps(all, _mm256_mul_ps(much, away));
    }
    a = _mm_add_ps(_mm256_castps256_ps128(total), _mm256_extractf128_ps(total, 1)), b = _mm_add_ps(_mm256_castps256_ps128(all), _mm256_extractf128_ps(all, 1));
    a = _mm_hadd_ps(a, b), a = _mm_hadd_ps(a, a);
    t = _mm_cvtss_f32(a), s = _mm_cvtss_f32(_mm_shuffle_ps(a, a, 1));
    return t > 1e-4f * area ? mark + s / t : mark;
}

/* share: how far away a value still counts (0 to 255). */
API int fast_similar_fine(const Around *a) {
    const int w = a->w, h = a->h, n = a->channels, reach = a->reach, tall = a->tall, wide = w - 2 * reach, high = h - 2 * reach, marks = a->marks;
    const float *texels = (const float *)a->texels, far_ = a->share * 257, slope = 1 / far_;
    int from[64], to[64], channel, i, x, y, dy, area = 0, bins = 256, shift = 8;
    float mark[64];
    int32_t *count = malloc((BINS + 8) * 2 * sizeof(int32_t)), *sum = count + BINS + 8;
    u16 *plane = malloc((size_t)w * h * 2);
    if (!plane || !count || marks > 64) { free(plane), free(count); return 0; }
    while (bins < BINS && a->share * 2 * bins < 48 * 255) bins *= 2, shift--;           /* (many of them where a value counts) */
    for (dy = -tall; dy <= tall; dy++) area += 2 * a->half[dy + tall] + 1;
    for (i = 0; i < marks; i++) {
        mark[i] = 65535.0f * i / (marks - 1);
        from[i] = mark[i] - far_ > 0 ? (int)(mark[i] - far_) >> shift : 0;
        to[i] = mark[i] + far_ < 65535 ? (int)(mark[i] + far_) >> shift : bins - 1;
    }
    for (channel = 0; channel < n; channel++) {
        int first, last;
        words(plane, texels + channel, w * h, n, &first, &last);
        for (y = 0; y < high; y++) {
            float *out = a->out + (size_t)y * wide * n + channel;
            if (first == last) { for (x = 0; x < wide; x++) out[(size_t)x * n] = (float)(first * UNIT); continue; }
            memset(count, 0, (BINS + 8) * 2 * sizeof(int32_t));
            for (dy = -tall; dy <= tall; dy++) {
                const u16 *row = plane + (size_t)(y + reach + dy) * w + reach;
                const int half = a->half[dy + tall];
                for (i = -half; i <= half; i++) count[row[i] >> shift]++, sum[row[i] >> shift] += row[i];
            }
            for (x = 0; ; x++) {
                const float at = plane[(size_t)(y + reach) * w + reach + x] / 65535.0f * (marks - 1);
                const int low = (int)at < marks - 2 ? (int)at : marks - 2;
                const float one = fine_near(count, sum, from[low], to[low], (float)area, mark[low], slope);
                const float two = fine_near(count, sum, from[low + 1], to[low + 1], (float)area, mark[low + 1], slope);
                out[(size_t)x * n] = (float)((one + (two - one) * (at - low)) * UNIT);
                if (x == wide - 1) break;
                for (dy = -tall; dy <= tall; dy++) {
                    const u16 *row = plane + (size_t)(y + reach + dy) * w + reach + x;
                    const int half = a->half[dy + tall], comes = row[half + 1], goes = row[-half];
                    count[comes >> shift]++, sum[comes >> shift] += comes, count[goes >> shift]--, sum[goes >> shift] -= goes;
                }
            }
        }
    }
    free(plane), free(count);
    return 1;
}

/* A list of (a, b): when these are put in order one after the other, the value of this rank is in its place. For up to 49 values;
   Batcher's way to sort, without the pairs that only matter for the others. */
static int pairs_for(int count, int rank, u8 (*list)[2]) {
    static const int most = 49 * 16;
    u8 needed[64] = {0}, all[49 * 16][2];
    int p, k, j, i, found = 0, kept = 0;
    for (p = 1; p < count; p *= 2)
        for (k = p; k >= 1; k /= 2)
            for (j = k % p; j <= count - 1 - k; j += 2 * k)
                for (i = 0; i < k && i + j + k < count; i++)
                    if ((i + j) / (2 * p) == (i + j + k) / (2 * p) && found < most) all[found][0] = (u8)(i + j), all[found][1] = (u8)(i + j + k), found++;
    needed[rank] = 1;
    for (i = found - 1; i >= 0; i--)
        if (needed[all[i][0]] || needed[all[i][1]]) needed[all[i][0]] = needed[all[i][1]] = 1, kept++;
        else all[i][0] = all[i][1] = 0;
    for (i = j = 0; i < found; i++)
        if (all[i][0] != all[i][1]) list[j][0] = all[i][0], list[j][1] = all[i][1], j++;
    return kept;
}

/* ``side``: 3, 5 or 7 */
API int fast_rank_fine(const Around *a, int side, int rank) {
    const int w = a->w, n = a->channels, reach = a->reach, wide = (w - 2 * reach) * n, high = a->h - 2 * reach, half = side / 2;
    u8 list[49 * 16][2];
    int x, y, dx, dy, i, pairs;
    if (side > 7) return 0;
    pairs = pairs_for(side * side, rank, list);
    for (y = 0; y < high; y++) {
        const float *row = (const float *)a->texels + ((size_t)(y + reach - half) * w + reach - half) * n;
        float *out = a->out + (size_t)y * wide;
        for (x = 0; x < wide; x += 8) {
            const int left = wide - x;
            const __m256i some_ = _mm256_cmpgt_epi32(_mm256_set1_epi32(left), _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7));
            __m256 v[49];
            for (dy = i = 0; dy < side; dy++)
                for (dx = 0; dx < side; dx++, i++) v[i] = _mm256_maskload_ps(row + ((size_t)dy * w + dx) * n + x, some_);
            for (i = 0; i < pairs; i++) {
                const __m256 p = v[list[i][0]], q = v[list[i][1]];
                v[list[i][0]] = _mm256_min_ps(p, q), v[list[i][1]] = _mm256_max_ps(p, q);
            }
            _mm256_maskstore_ps(out + x, some_, v[rank]);
        }
    }
    return 1;
}

/* ------------------------------------------------------------------------ chance and clouds (plugin_api._hash and noise) */
static __inline __m256 chance(__m256i x, __m256i y, __m256i seed) {
    __m256i h = _mm256_add_epi32(_mm256_add_epi32(_mm256_mullo_epi32(x, _mm256_set1_epi32(374761393)), _mm256_mullo_epi32(y, _mm256_set1_epi32(668265263))), seed);
    h = _mm256_mullo_epi32(_mm256_xor_si256(h, _mm256_srli_epi32(h, 13)), _mm256_set1_epi32(1274126177));
    h = _mm256_mullo_epi32(_mm256_xor_si256(h, _mm256_srli_epi32(h, 16)), _mm256_set1_epi32((int)2654435769u));
    h = _mm256_xor_si256(h, _mm256_srli_epi32(h, 15));
    return _mm256_mul_ps(_mm256_add_ps(_mm256_mul_ps(_mm256_cvtepi32_ps(_mm256_srli_epi32(h, 16)), _mm256_set1_ps(65536)),
                                       _mm256_cvtepi32_ps(_mm256_and_si256(h, _mm256_set1_epi32(0xFFFF)))), _mm256_set1_ps(1 / 4294967296.0f));
}

static __inline __m256 some(const float *from, int64_t left) {              /* the next eight, or as many as there are */
    float part[8];
    int i;
    if (left >= 8) return _mm256_loadu_ps(from);
    for (i = 0; i < 8; i++) part[i] = from[i < left ? i : 0];
    return _mm256_loadu_ps(part);
}

static __inline void put(float *to, __m256 v, int64_t left) {
    float part[8];
    if (left >= 8) { _mm256_storeu_ps(to, v); return; }
    _mm256_storeu_ps(part, v);
    memcpy(to, part, (size_t)left * 4);
}

/* All places have to be less than 2^30 from 0. */
API void fast_chance(float *out, const float *x, const float *y, int64_t count, u32 seed) {
    const __m256i add = _mm256_set1_epi32((int)(seed * 2246822519u));
    int64_t i;
    for (i = 0; i < count; i += 8)
        put(out + i, chance(_mm256_cvttps_epi32(some(x + i, count - i)), _mm256_cvttps_epi32(some(y + i, count - i)), add), count - i);
}

/* Add an octave: amount * how cloudy it is at x / size, y / size. */
API void fast_clouds(float *total, const float *x, const float *y, int64_t count, float size, float amount, u32 seed) {
    const __m256 wide = _mm256_set1_ps(size), much = _mm256_set1_ps(amount), six = _mm256_set1_ps(6), fifteen = _mm256_set1_ps(15), ten = _mm256_set1_ps(10), one = _mm256_set1_ps(1);
    const __m256i add = _mm256_set1_epi32((int)(seed * 2246822519u));
    int64_t i;
    for (i = 0; i < count; i += 8) {
        const __m256 px = _mm256_div_ps(some(x + i, count - i), wide), py = _mm256_div_ps(some(y + i, count - i), wide);
        const __m256 x0 = _mm256_floor_ps(px), y0 = _mm256_floor_ps(py);
        const __m256i l = _mm256_cvttps_epi32(x0), t = _mm256_cvttps_epi32(y0), r = _mm256_cvttps_epi32(_mm256_add_ps(x0, one)), u = _mm256_cvttps_epi32(_mm256_add_ps(y0, one));
        __m256 fx = _mm256_sub_ps(px, x0), fy = _mm256_sub_ps(py, y0), a, b, c, d, upper;
        fx = _mm256_mul_ps(_mm256_mul_ps(_mm256_mul_ps(fx, fx), fx), _mm256_add_ps(_mm256_mul_ps(fx, _mm256_sub_ps(_mm256_mul_ps(fx, six), fifteen)), ten));
        fy = _mm256_mul_ps(_mm256_mul_ps(_mm256_mul_ps(fy, fy), fy), _mm256_add_ps(_mm256_mul_ps(fy, _mm256_sub_ps(_mm256_mul_ps(fy, six), fifteen)), ten));
        a = chance(l, t, add), b = chance(r, t, add), c = chance(l, u, add), d = chance(r, u, add);
        upper = _mm256_add_ps(a, _mm256_mul_ps(_mm256_sub_ps(b, a), fx));
        a = _mm256_sub_ps(_mm256_add_ps(c, _mm256_mul_ps(_mm256_sub_ps(d, c), fx)), upper);
        a = _mm256_mul_ps(_mm256_add_ps(upper, _mm256_mul_ps(a, fy)), much);
        put(total + i, _mm256_add_ps(some(total + i, count - i), a), count - i);
    }
}

/* ------------------------------------------------------------------------ tiles of GIMP's files */
/* Some tiles that are packed GIMP's way: runs of the same byte, and bytes as they are, one channel (each of its bytes) after the other. In out the
   bytes of a texel (channels) lie side by side. starts: where each tile begins; size: bytes of one. 0: the data is damaged. */
API int fast_unpack(u8 *out, const u8 *data, int64_t count, const int64_t *starts, int tiles, int size, int channels) {
    const int texels = size / channels;
    int tile, channel;
    for (tile = 0; tile < tiles; tile++, out += size) {
        int64_t at = starts[tile];
        for (channel = 0; channel < channels; channel++) {
            u8 *to = out + channel;
            int left = texels;
            while (left > 0) {
                int code, length;
                if (at < 0 || at + 2 > count) return 0;
                code = data[at++];
                if (code == 127 || code == 128) {
                    if (at + 3 > count) return 0;
                    length = data[at] << 8 | data[at + 1], at += 2;
                } else length = code < 127 ? code + 1 : 256 - code;
                if (length <= 0 || length > left) return 0;
                left -= length;
                if (code >= 128) {
                    if (at + length > count) return 0;
                    for (; length > 0; length--, to += channels) *to = data[at++];
                } else {
                    const u8 same = data[at++];
                    for (; length > 0; length--, to += channels) *to = same;
                }
            }
        }
    }
    return 1;
}
