/* The medium and the slow way to compress blocks of 4 x 4 texels for DDS files: BC7 with all of its modes, and the colours of BC1, BC2
   and BC3. core/skin_maker/dds.py has the fast way, which does everywhere without this library.

   Texels are straight RGBA, 16 of a block one after the other. Every function works on the thread that calls it. */
#include <immintrin.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define API __declspec(dllexport)

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int16_t i16;

/* ------------------------------------------------------------------------------------------------- what BC7 lays down */
typedef struct {
    int parts, shapes, turns, swaps;    /* parts of a block; bits that say how it is cut, which channel is with alpha, which steps are finer */
    int color, alpha, own, shared;      /* bits of a colour, of alpha; one more for every end, one more for both ends of a part */
    int steps, steps2;                  /* bits of a step, and of the second set of steps */
} Mode;

static const Mode MODES[8] = {
    {3, 4, 0, 0, 4, 0, 1, 0, 3, 0}, {2, 6, 0, 0, 6, 0, 0, 1, 3, 0}, {3, 6, 0, 0, 5, 0, 0, 0, 2, 0}, {2, 6, 0, 0, 7, 0, 1, 0, 2, 0},
    {1, 0, 2, 1, 5, 6, 0, 0, 2, 3}, {1, 0, 2, 0, 7, 8, 0, 0, 2, 2}, {1, 0, 0, 0, 7, 7, 1, 0, 4, 0}, {2, 6, 0, 0, 5, 5, 1, 0, 2, 0}};

static const int WEIGHTS[5][16] = {{0}, {0}, {0, 21, 43, 64}, {0, 9, 18, 27, 37, 46, 55, 64},
                                   {0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64}};

static const u16 PAIRS[64] = {              /* bit i: texel i belongs to the second part */
    0xCCCC, 0x8888, 0xEEEE, 0xECC8, 0xC880, 0xFEEC, 0xFEC8, 0xEC80, 0xC800, 0xFFEC, 0xFE80, 0xE800,
    0xFFE8, 0xFF00, 0xFFF0, 0xF000, 0xF710, 0x008E, 0x7100, 0x08CE, 0x008C, 0x7310, 0x3100, 0x8CCE,
    0x088C, 0x3110, 0x6666, 0x366C, 0x17E8, 0x0FF0, 0x718E, 0x399C, 0xAAAA, 0xF0F0, 0x5A5A, 0x33CC,
    0x3C3C, 0x55AA, 0x9696, 0xA55A, 0x73CE, 0x13C8, 0x324C, 0x3BDC, 0x6996, 0xC33C, 0x9966, 0x0660,
    0x0272, 0x04E4, 0x4E40, 0x2720, 0xC936, 0x936C, 0x39C6, 0x639C, 0x9336, 0x9CC6, 0x817E, 0xE718,
    0xCCF0, 0x0FCC, 0x7744, 0xEE22};
static const u32 TRIPLES[64] = {            /* two bits a texel */
    0xAA685050u, 0x6A5A5040u, 0x5A5A4200u, 0x5450A0A8u, 0xA5A50000u, 0xA0A05050u, 0x5555A0A0u, 0x5A5A5050u,
    0xAA550000u, 0xAA555500u, 0xAAAA5500u, 0x90909090u, 0x94949494u, 0xA4A4A4A4u, 0xA9A59450u, 0x2A0A4250u,
    0xA5945040u, 0x0A425054u, 0xA5A5A500u, 0x55A0A0A0u, 0xA8A85454u, 0x6A6A4040u, 0xA4A45000u, 0x1A1A0500u,
    0x0050A4A4u, 0xAAA59090u, 0x14696914u, 0x69691400u, 0xA08585A0u, 0xAA821414u, 0x50A4A450u, 0x6A5A0200u,
    0xA9A58000u, 0x5090A0A8u, 0xA8A09050u, 0x24242424u, 0x00AA5500u, 0x24924924u, 0x24499224u, 0x50A50A50u,
    0x500AA550u, 0xAAAA4444u, 0x66660000u, 0xA5A0A5A0u, 0x50A050A0u, 0x69286928u, 0x44AAAA44u, 0x66666600u,
    0xAA444444u, 0x54A854A8u, 0x95809580u, 0x96969600u, 0xA85454A8u, 0x80959580u, 0xAA141414u, 0x96960000u,
    0xAAAA1414u, 0xA05050A0u, 0xA0A5A5A0u, 0x96000000u, 0x40804080u, 0xA9A8A9A8u, 0xAAAAAA44u, 0x2A4A5254u};
static const u8 ANCHOR2[64] = {
    15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 2, 8, 2, 2, 8, 8, 15, 2, 8, 2, 2, 8, 8, 2, 2,
    15, 15, 6, 8, 2, 8, 15, 15, 2, 8, 2, 2, 2, 15, 15, 6, 6, 2, 6, 8, 15, 15, 2, 2, 15, 15, 15, 15, 15, 2, 2, 15};
static const u8 ANCHOR3[64][2] = {
    {3, 15}, {3, 8}, {15, 8}, {15, 3}, {8, 15}, {3, 15}, {15, 3}, {15, 8}, {8, 15}, {8, 15}, {6, 15}, {6, 15},
    {6, 15}, {5, 15}, {3, 15}, {3, 8}, {3, 15}, {3, 8}, {8, 15}, {15, 3}, {3, 15}, {3, 8}, {6, 15}, {10, 8},
    {5, 3}, {8, 15}, {8, 6}, {6, 10}, {8, 15}, {5, 15}, {15, 10}, {15, 8}, {8, 15}, {15, 3}, {3, 15}, {5, 10},
    {6, 10}, {10, 8}, {8, 9}, {15, 10}, {15, 6}, {3, 15}, {15, 8}, {5, 15}, {15, 3}, {15, 6}, {15, 6}, {15, 8},
    {3, 15}, {15, 3}, {5, 15}, {5, 15}, {5, 15}, {8, 15}, {5, 15}, {10, 15}, {5, 15}, {10, 15}, {8, 15}, {13, 15},
    {15, 3}, {12, 15}, {3, 15}, {3, 8}};

/* [bits][the additional bit: 0, 1, none][value]: the number that comes nearest, and what a number means */
static u8 nearest[9][3][256], meant[9][3][256];

void blocks_start(void) {
    int bits, extra, q, v;
    for (bits = 4; bits <= 8; bits++)
        for (extra = 0; extra < 3; extra++) {
            const int all = bits + (extra < 2);
            if (all > 8) continue;
            for (q = 0; q < 1 << bits; q++) {
                const int whole = (extra < 2 ? q << 1 | extra : q) << (8 - all);
                meant[bits][extra][q] = (u8)(whole | whole >> all);
            }
            for (v = 0; v < 256; v++) {
                int best = 0, least = 1 << 20;
                for (q = 0; q < 1 << bits; q++) {
                    const int off = abs(meant[bits][extra][q] - v);
                    if (off < least) least = off, best = q;
                }
                nearest[bits][extra][v] = (u8)best;
            }
        }
}

/* ------------------------------------------------------------------------------------------------- points on a line */
/* Which step comes nearest to each point (channels that do not count are 0 in both). Returns the squared error. */
static int assign(const i16 (*points)[4], int count, const u8 *a, const u8 *b, int bits, u8 *steps) {
    __declspec(align(32)) i16 line[16][4];
    const __m128i first = _mm_cvtepu8_epi16(_mm_cvtsi32_si128(*(const int *)a)), last = _mm_cvtepu8_epi16(_mm_cvtsi32_si128(*(const int *)b));
    const __m256i order = _mm256_setr_epi32(0, 1, 4, 5, 2, 3, 6, 7), eight = _mm256_set1_epi32(8);
    int i, total = 0;
    for (i = 0; i < 1 << bits; i++) {
        const int w = WEIGHTS[bits][i];
        const __m128i v = _mm_add_epi16(_mm_mullo_epi16(first, _mm_set1_epi16((short)(64 - w))), _mm_mullo_epi16(last, _mm_set1_epi16((short)w)));
        _mm_storel_epi64((__m128i *)line[i], _mm_srli_epi16(_mm_add_epi16(v, _mm_set1_epi16(32)), 6));
    }
    for (i = 0; i < count; i++) {
        const __m256i point = _mm256_broadcastq_epi64(_mm_loadl_epi64((const __m128i *)points[i]));
        __m256i d = _mm256_sub_epi16(_mm256_load_si256((const __m256i *)line[0]), point);
        __m128i low;
        int found;
        d = _mm256_madd_epi16(d, d);
        if (bits == 2) {
            low = _mm_hadd_epi32(_mm256_castsi256_si128(d), _mm256_extracti128_si256(d, 1));
            low = _mm_or_si128(_mm_slli_epi32(low, 4), _mm_setr_epi32(0, 1, 2, 3));
        } else {
            __m256i e = _mm256_sub_epi16(_mm256_load_si256((const __m256i *)line[4]), point), best;
            best = _mm256_or_si256(_mm256_slli_epi32(_mm256_hadd_epi32(d, _mm256_madd_epi16(e, e)), 4), order);
            if (bits == 4) {
                d = _mm256_sub_epi16(_mm256_load_si256((const __m256i *)line[8]), point);
                e = _mm256_sub_epi16(_mm256_load_si256((const __m256i *)line[12]), point);
                d = _mm256_hadd_epi32(_mm256_madd_epi16(d, d), _mm256_madd_epi16(e, e));
                best = _mm256_min_epi32(best, _mm256_or_si256(_mm256_slli_epi32(d, 4), _mm256_add_epi32(order, eight)));
            }
            low = _mm_min_epi32(_mm256_castsi256_si128(best), _mm256_extracti128_si256(best, 1));
        }
        low = _mm_min_epi32(low, _mm_shuffle_epi32(low, 0x4E));
        low = _mm_min_epi32(low, _mm_shuffle_epi32(low, 0xB1));
        found = _mm_cvtsi128_si32(low);
        steps[i] = (u8)(found & 15);
        total += found >> 4;
    }
    return total;
}

/* The direction in which the points lie, from how they vary together (rows of 4). Returns how much varies along it. */
static float direction(const float m[4][4], int from, int to, float *axis) {
    int i, j, round, widest = from;
    float along = 0, size = 0;
    for (i = from; i < to; i++) if (m[i][i] > m[widest][widest]) widest = i;
    for (i = 0; i < 4; i++) axis[i] = i >= from && i < to ? m[widest][i] : 0;
    for (round = 0; round < 5; round++) {
        float next[4] = {0}, most = 1e-12f;
        for (i = from; i < to; i++) {
            for (j = from; j < to; j++) next[i] += m[i][j] * axis[j];
            if (fabsf(next[i]) > most) most = fabsf(next[i]);
        }
        for (i = from; i < to; i++) axis[i] = next[i] / most;
    }
    for (i = from; i < to; i++) {
        float row = 0;
        for (j = from; j < to; j++) row += m[i][j] * axis[j];
        along += row * axis[i], size += axis[i] * axis[i];
    }
    size = size > 1e-12f ? size : 1;
    for (i = from; i < to; i++) axis[i] /= sqrtf(size);
    return along / size;
}

static __forceinline int byte_of(float v) { return v <= 0 ? 0 : v >= 255 ? 255 : (int)(v + 0.5f); }

/* ------------------------------------------------------------------------------------------------- a part of a BC7 block */
typedef struct {
    int error;
    u8 q[2][4], extra[2], steps[16];
} Line;

typedef struct {
    int from, to;                       /* channels */
    int color, alpha, own, shared, bits;
    int full;                           /* the channel that has to stay 255, or -1 */
} Task;

static __forceinline int bits_of(const Task *t, int channel) { return channel == 3 ? t->alpha : t->color; }

static void mean_of(const Task *t, const u8 *q, int extra, u8 *out) {
    int c;
    memset(out, 0, 4);
    for (c = t->from; c < t->to; c++) out[c] = meant[bits_of(t, c)][extra][q[c]];
}

static int measured(const i16 (*points)[4], int count, const Task *t, Line *line) {
    u8 a[4], b[4];
    mean_of(t, line->q[0], line->extra[0], a);
    mean_of(t, line->q[1], line->extra[1], b);
    return line->error = assign(points, count, a, b, t->bits, line->steps);
}

/* The best line from one end to another, each end rounded to the numbers there are. */
static void fit(const i16 (*points)[4], int count, const Task *t, int rounds, Line *best) {
    float mean[4] = {0}, m[4][4] = {{0}}, axis[4], ends[2][4], low = 1e9f, high = -1e9f;
    int i, c, d, round;
    for (i = 0; i < count; i++) for (c = t->from; c < t->to; c++) mean[c] += points[i][c];
    for (c = t->from; c < t->to; c++) mean[c] /= count;
    for (i = 0; i < count; i++)
        for (c = t->from; c < t->to; c++)
            for (d = t->from; d < t->to; d++) m[c][d] += (points[i][c] - mean[c]) * (points[i][d] - mean[d]);
    direction(m, t->from, t->to, axis);
    for (i = 0; i < count; i++) {
        float along = 0;
        for (c = t->from; c < t->to; c++) along += (points[i][c] - mean[c]) * axis[c];
        if (along < low) low = along;
        if (along > high) high = along;
    }
    for (c = 0; c < 4; c++) ends[0][c] = mean[c] + low * axis[c] * (c >= t->from && c < t->to), ends[1][c] = mean[c] + high * axis[c] * (c >= t->from && c < t->to);
    best->error = 1 << 30;
    for (round = 0; round < rounds; round++) {
        Line here;
        int choice, better = 0;
        const int choices = t->own ? 4 : t->shared ? 2 : 1;
        float aa = 0, bb = 0, ab = 0, x[4] = {0}, y[4] = {0}, size;
        here.error = 1 << 30;
        if (t->full >= 0) ends[0][t->full] = ends[1][t->full] = 255;
        for (choice = 0; choice < choices; choice++) {
            Line line;
            int e;
            if (t->full >= 0 && (t->own && choice != 3 || t->shared && choice != 1)) continue;     /* (only an odd number is 255) */
            line.extra[0] = (u8)(t->own ? choice & 1 : t->shared ? choice : 2);
            line.extra[1] = (u8)(t->own ? choice >> 1 : t->shared ? choice : 2);
            memset(line.q, 0, sizeof line.q);
            for (e = 0; e < 2; e++)
                for (c = t->from; c < t->to; c++) line.q[e][c] = nearest[bits_of(t, c)][line.extra[e]][byte_of(ends[e][c])];
            if (measured(points, count, t, &line) < here.error) here = line;
        }
        if (here.error < best->error) *best = here, better = 1;
        if (!best->error || !better || round + 1 == rounds) return;
        /* the best ends for these steps */
        for (i = 0; i < count; i++) {
            const float b = WEIGHTS[t->bits][here.steps[i]] / 64.0f, a = 1 - b;
            aa += a * a, bb += b * b, ab += a * b;
            for (c = t->from; c < t->to; c++) x[c] += a * points[i][c], y[c] += b * points[i][c];
        }
        size = aa * bb - ab * ab;
        if (size < 1e-4f) return;
        for (c = t->from; c < t->to; c++) {
            ends[0][c] = (x[c] * bb - y[c] * ab) / size;
            ends[1][c] = (y[c] * aa - x[c] * ab) / size;
        }
    }
}

/* One number up or down at a time, as long as that helps. */
static void polish(const i16 (*points)[4], int count, const Task *t, Line *best) {
    int round, e, c, way, better = 1;
    for (round = 0; round < 6 && better && best->error; round++) {
        better = 0;
        for (e = 0; e < 2; e++)
            for (c = t->from; c < t->to; c++) {
                if (c == t->full) continue;
                for (way = -1; way <= 1; way += 2) {
                    Line line = *best;
                    const int q = line.q[e][c] + way;
                    if (q < 0 || q >= 1 << bits_of(t, c)) continue;
                    line.q[e][c] = (u8)q;
                    if (measured(points, count, t, &line) < best->error) *best = line, better = 1;
                }
            }
    }
}

/* ------------------------------------------------------------------------------------------------- a whole BC7 block */
typedef struct {
    int error, mode, shape, turn, swap;
    Line lines[3], second;
} Choice;

static __forceinline int part_of(int parts, int shape, int i) {
    return parts == 1 ? 0 : parts == 2 ? PAIRS[shape] >> i & 1 : (int)(TRIPLES[shape] >> 2 * i & 3);
}

static int gathered(const u8 *block, int parts, int shape, int part, int channels, i16 (*points)[4]) {
    int i, c, count = 0;
    for (i = 0; i < 16; i++) {
        if (part_of(parts, shape, i) != part) continue;
        for (c = 0; c < 4; c++) points[count][c] = c < channels ? block[4 * i + c] : 0;
        count++;
    }
    return count;
}

static Task task_of(int mode, int opaque) {
    const Mode *m = MODES + mode;
    Task t = {0, m->alpha ? 4 : 3, m->color, m->alpha, m->own, m->shared, m->steps, -1};
    if (m->alpha && opaque) t.full = 3;
    return t;
}

static void try_cut(const u8 *block, int opaque, int mode, int shape, int rounds, Choice *best) {
    const int parts = MODES[mode].parts;
    const Task t = task_of(mode, opaque);
    Choice made;
    int part;
    made.error = 0, made.mode = mode, made.shape = shape, made.turn = made.swap = 0;
    for (part = 0; part < parts; part++) {
        i16 points[16][4];
        const int count = gathered(block, parts, shape, part, t.to, points);
        fit(points, count, &t, rounds, made.lines + part);
        made.error += made.lines[part].error;
        if (made.error >= best->error) return;
    }
    *best = made;
}

static void turned(const u8 *block, int turn, u8 *out) {
    int i;
    memcpy(out, block, 64);
    if (turn) for (i = 0; i < 16; i++) out[4 * i + 3] = block[4 * i + turn - 1], out[4 * i + turn - 1] = block[4 * i + 3];
}

/* The tasks of modes 4 and 5: colours, and the channel that has steps of its own. */
static void apart(int mode, int opaque, int turn, int swap, Task *colors, Task *single) {
    const Mode *m = MODES + mode;
    const Task a = {0, 3, m->color, 0, 0, 0, swap ? m->steps2 : m->steps, opaque && turn ? turn - 1 : -1};
    const Task b = {3, 4, 0, m->alpha, 0, 0, swap ? m->steps : m->steps2, opaque && !turn ? 3 : -1};
    *colors = a, *single = b;
}

static void split_points(const u8 *block, i16 (*colors)[4], i16 (*single)[4]) {
    int i, c;
    for (i = 0; i < 16; i++) {
        for (c = 0; c < 4; c++) colors[i][c] = c < 3 ? block[4 * i + c] : 0, single[i][c] = c < 3 ? 0 : block[4 * i + c];
    }
}

static void try_apart(const u8 *block, int opaque, int mode, int turn, int swap, Choice *best) {
    u8 other[64];
    i16 colors[16][4], single[16][4];
    Task a, b;
    Choice made;
    turned(block, turn, other);
    split_points(other, colors, single);
    apart(mode, opaque, turn, swap, &a, &b);
    made.mode = mode, made.shape = 0, made.turn = turn, made.swap = swap;
    fit(single, 16, &b, 3, &made.second);
    if (made.second.error >= best->error) return;
    fit(colors, 16, &a, 4, made.lines);
    made.error = made.second.error + made.lines[0].error;
    if (made.error < best->error) *best = made;
}

static void finish(const u8 *block, int opaque, Choice *best) {
    const int parts = MODES[best->mode].parts;
    int part;
    if (best->mode == 4 || best->mode == 5) {
        u8 other[64];
        i16 colors[16][4], single[16][4];
        Task a, b;
        turned(block, best->turn, other);
        split_points(other, colors, single);
        apart(best->mode, opaque, best->turn, best->swap, &a, &b);
        polish(colors, 16, &a, best->lines);
        polish(single, 16, &b, &best->second);
        return;
    }
    for (part = 0; part < parts; part++) {
        i16 points[16][4];
        const Task t = task_of(best->mode, opaque);
        const int count = gathered(block, parts, best->shape, part, t.to, points);
        polish(points, count, &t, best->lines + part);
    }
}

/* The ways to cut a block that leave the least off the lines through the parts, best first. */
static void good_cuts(const u8 *block, int parts, int shapes, int channels, int *found, int wanted) {
    __declspec(align(32)) float terms[16][16];
    float least[16];
    int i, shape, have = 0;
    for (i = 0; i < 16; i++) {
        const float r = block[4 * i], g = block[4 * i + 1], b = block[4 * i + 2], a = channels == 4 ? block[4 * i + 3] : 0.0f;
        const float row[16] = {r, g, b, a, r * r, r * g, r * b, r * a, g * g, g * b, g * a, b * b, b * a, a * a, 1, 0};
        memcpy(terms[i], row, sizeof row);
    }
    for (shape = 0; shape < shapes; shape++) {
        __m256 sums[3][2];
        float off = 0;
        int part;
        memset(sums, 0, sizeof sums);
        for (i = 0; i < 16; i++) {
            part = part_of(parts, shape, i);
            sums[part][0] = _mm256_add_ps(sums[part][0], _mm256_load_ps(terms[i]));
            sums[part][1] = _mm256_add_ps(sums[part][1], _mm256_load_ps(terms[i] + 8));
        }
        for (part = 0; part < parts; part++) {
            __declspec(align(32)) float s[16];
            float m[4][4], axis[4], n;
            int c, d, at = 4;
            _mm256_store_ps(s, sums[part][0]);
            _mm256_store_ps(s + 8, sums[part][1]);
            n = 1 / s[14];
            for (c = 0; c < 4; c++) for (d = c; d < 4; d++, at++) m[c][d] = m[d][c] = s[at] - s[c] * s[d] * n;
            off += m[0][0] + m[1][1] + m[2][2] + m[3][3] - direction(m, 0, channels, axis);
        }
        if (have < wanted || off < least[have - 1]) {
            int at = have < wanted ? have++ : have - 1;
            for (; at > 0 && least[at - 1] > off; at--) least[at] = least[at - 1], found[at] = found[at - 1];
            least[at] = off, found[at] = shape;
        }
    }
}

typedef struct { u64 part[2]; int at; } Bits;

static __forceinline void put(Bits *b, u64 value, int count) {
    if (b->at < 64) {
        b->part[0] |= value << b->at;
        if (b->at + count > 64) b->part[1] |= value >> (64 - b->at);
    } else b->part[1] |= value << (b->at - 64);
    b->at += count;
}

/* The first texel's step has one bit less: turn the line round where it needs that bit. */
static void turn_round(Line *line, int at, int bits) {
    const int most = (1 << bits) - 1;
    int i;
    if (line->steps[at] <= most >> 1) return;
    for (i = 0; i < 16; i++) line->steps[i] = (u8)(most - line->steps[i]);
    for (i = 0; i < 4; i++) { const u8 q = line->q[0][i]; line->q[0][i] = line->q[1][i], line->q[1][i] = q; }
    { const u8 q = line->extra[0]; line->extra[0] = line->extra[1], line->extra[1] = q; }
}

static void written(Choice *best, u8 *out) {
    const Mode *m = MODES + best->mode;
    const int pair = best->mode == 4 || best->mode == 5;
    Bits b = {{0, 0}, 0};
    int part, c, i, e, seen[3] = {0}, anchors[3] = {0, 0, 0};
    if (m->parts == 2) anchors[1] = ANCHOR2[best->shape];
    if (m->parts == 3) anchors[1] = ANCHOR3[best->shape][0], anchors[2] = ANCHOR3[best->shape][1];
    for (part = 0; part < m->parts; part++) {
        int at = 0;
        for (i = 0; i < anchors[part]; i++) at += part_of(m->parts, best->shape, i) == part;
        turn_round(best->lines + part, at, pair && best->swap ? m->steps2 : m->steps);
    }
    if (pair) turn_round(&best->second, 0, best->swap ? m->steps : m->steps2);
    put(&b, 1ull << best->mode, best->mode + 1);
    put(&b, best->shape, m->shapes);
    put(&b, best->turn, m->turns);
    put(&b, best->swap, m->swaps);
    for (c = 0; c < 3; c++)
        for (part = 0; part < m->parts; part++) for (e = 0; e < 2; e++) put(&b, best->lines[part].q[e][c], m->color);
    if (m->alpha)
        for (part = 0; part < m->parts; part++) for (e = 0; e < 2; e++) put(&b, (pair ? &best->second : best->lines + part)->q[e][3], m->alpha);
    for (part = 0; part < m->parts; part++) {
        if (m->own) put(&b, best->lines[part].extra[0], 1), put(&b, best->lines[part].extra[1], 1);
        if (m->shared) put(&b, best->lines[part].extra[0], 1);
    }
    if (pair) {
        const Line *first = best->swap ? &best->second : best->lines, *then = best->swap ? best->lines : &best->second;
        for (i = 0; i < 16; i++) put(&b, first->steps[i], m->steps - !i);
        for (i = 0; i < 16; i++) put(&b, then->steps[i], m->steps2 - !i);
    } else
        for (i = 0; i < 16; i++) {
            part = part_of(m->parts, best->shape, i);
            put(&b, best->lines[part].steps[seen[part]++], m->steps - (i == anchors[part]));
        }
    memcpy(out, b.part, 16);
}

/* Most of what the careful way below gains, in a small part of its time: only blocks that are visibly off are looked at any further, and
   only the most likely ways to cut them. */
static void most_of_it(const u8 *texels, int opaque, Choice *best) {
    enum { ENOUGH = 96, FAR = 1000 };                   /* (squared, for a whole block: 2 to 3, and 8 of 255 for each texel) */
    int cuts[12], k;
    if (best->error <= ENOUGH) return;
    if (opaque) {
        good_cuts(texels, 2, 64, 3, cuts, 2);
        try_cut(texels, 1, 1, cuts[0], 3, best), try_cut(texels, 1, 3, cuts[0], 3, best), try_cut(texels, 1, 1, cuts[1], 3, best);
        if (best->error <= FAR) return;
        good_cuts(texels, 3, 16, 3, cuts, 2);
        for (k = 0; k < 2; k++) try_cut(texels, 1, 0, cuts[k], 3, best);
        good_cuts(texels, 3, 64, 3, cuts, 2);
        for (k = 0; k < 2; k++) try_cut(texels, 1, 2, cuts[k], 3, best);
    }
    try_apart(texels, opaque, 5, 0, 0, best), try_apart(texels, opaque, 4, 0, 0, best), try_apart(texels, opaque, 4, 0, 1, best);
    if (best->error <= FAR) return;
    if (!opaque) {
        good_cuts(texels, 2, 64, 4, cuts, 3);
        for (k = 0; k < 3; k++) try_cut(texels, 0, 7, cuts[k], 3, best);
    }
    finish(texels, opaque, best);
}

/* ``slow``: everything that may help, otherwise most_of_it. */
API void fast_bc7(const u8 *texels, u8 *out, int64_t count, int slow) {
    int64_t at;
    for (at = 0; at < count; at++, texels += 64, out += 16) {
        Choice best;
        int i, k, turn, opaque = 1, cuts[12];
        for (i = 0; i < 16; i++) opaque &= texels[4 * i + 3] == 255;
        best.error = 1 << 30;
        try_cut(texels, opaque, 6, 0, 4, &best);
        if (!slow) most_of_it(texels, opaque, &best);
        else if (best.error > 8) {                      /* (less than one step in one channel of every second texel: good enough) */
            for (turn = 0; turn < 4; turn++) {
                try_apart(texels, opaque, 5, turn, 0, &best);
                try_apart(texels, opaque, 4, turn, 0, &best);
                try_apart(texels, opaque, 4, turn, 1, &best);
            }
            if (opaque) {
                good_cuts(texels, 2, 64, 3, cuts, 8);
                for (k = 0; k < 8; k++) try_cut(texels, 1, 1, cuts[k], 4, &best), try_cut(texels, 1, 3, cuts[k], 4, &best);
                good_cuts(texels, 3, 16, 3, cuts, 4);
                for (k = 0; k < 4; k++) try_cut(texels, 1, 0, cuts[k], 4, &best);
                good_cuts(texels, 3, 64, 3, cuts, 6);
                for (k = 0; k < 6; k++) try_cut(texels, 1, 2, cuts[k], 4, &best);
            } else {
                good_cuts(texels, 2, 64, 4, cuts, 10);
                for (k = 0; k < 10; k++) try_cut(texels, 0, 7, cuts[k], 4, &best);
            }
            finish(texels, opaque, &best);
        }
        written(&best, out);
    }
}

/* ------------------------------------------------------------------------------------------------- the colours of BC1, BC2 and BC3 */
typedef struct { int error, q[2][3]; u8 steps[16]; } Colors;

/* ``middle``: colours between the two ends, 2 or 1. The steps count from the first end to the last. */
static void measured_565(const u8 (*points)[4], int count, int middle, Colors *c) {
    int line[4][3], i, k, s, steps = middle == 2 ? 4 : 3;
    for (k = 0; k < 3; k++) {
        const int a = k == 1 ? c->q[0][k] << 2 | c->q[0][k] >> 4 : c->q[0][k] << 3 | c->q[0][k] >> 2;
        const int b = k == 1 ? c->q[1][k] << 2 | c->q[1][k] >> 4 : c->q[1][k] << 3 | c->q[1][k] >> 2;
        line[0][k] = a, line[steps - 1][k] = b;
        if (middle == 2) line[1][k] = (2 * a + b + 1) / 3, line[2][k] = (a + 2 * b + 1) / 3;
        else line[1][k] = (a + b) / 2;
    }
    c->error = 0;
    for (i = 0; i < count; i++) {
        int least = 1 << 30;
        for (s = 0; s < steps; s++) {
            const int r = points[i][0] - line[s][0], g = points[i][1] - line[s][1], b = points[i][2] - line[s][2], off = r * r + g * g + b * b;
            if (off < least) least = off, c->steps[i] = (u8)s;
        }
        c->error += least;
    }
}

/* The best line between two ends, from where they are. */
static void walked(const u8 (*points)[4], int n, int middle, float (*ends)[3], Colors *best) {
    static const int MOST[3] = {31, 63, 31};
    int round, e, k, i;
    best->error = 1 << 30;
    for (round = 0; round < 6; round++) {
        Colors here;
        float aa = 0, bb = 0, ab = 0, x[3] = {0}, y[3] = {0}, size;
        for (e = 0; e < 2; e++) for (k = 0; k < 3; k++) here.q[e][k] = (byte_of(ends[e][k]) * MOST[k] + 127) / 255;
        measured_565(points, n, middle, &here);
        if (here.error >= best->error) break;
        *best = here;
        for (i = 0; i < n; i++) {
            const float b = here.steps[i] / (middle == 2 ? 3.0f : 2.0f), a = 1 - b;
            aa += a * a, bb += b * b, ab += a * b;
            for (k = 0; k < 3; k++) x[k] += a * points[i][k], y[k] += b * points[i][k];
        }
        size = aa * bb - ab * ab;
        if (size < 1e-4f) break;
        for (k = 0; k < 3; k++) ends[0][k] = (x[k] * bb - y[k] * ab) / size, ends[1][k] = (y[k] * aa - x[k] * ab) / size;
    }
}

/* One number up or down at a time, as long as that helps. */
static void polished(const u8 (*points)[4], int n, int middle, Colors *best) {
    static const int MOST[3] = {31, 63, 31};
    int round, better, e, k, way;
    for (round = 0, better = 1; round < 8 && better && best->error; round++)
        for (better = 0, e = 0; e < 3; e++)              /* (one end, the other, both) */
            for (k = 0; k < 3; k++)
                for (way = -1; way <= 1; way += 2) {
                    Colors here = *best;
                    if (e != 1) here.q[0][k] += way;
                    if (e != 0) here.q[1][k] += way;
                    if (here.q[0][k] < 0 || here.q[0][k] > MOST[k] || here.q[1][k] < 0 || here.q[1][k] > MOST[k]) continue;
                    measured_565(points, n, middle, &here);
                    if (here.error < best->error) *best = here, better = 1;
                }
}

/* The ends that fit best of all ways to give the points, in their order along a line, to the steps between the ends. */
static void every_split(const u8 (*points)[4], int n, int middle, const float *axis, float (*ends)[3]) {
    __m128 before[17], total;
    float along[16], least = 1e30f;
    int order[16], i, k, one, two, three;
    for (i = 0; i < n; i++) {
        const float v = points[i][0] * axis[0] + points[i][1] * axis[1] + points[i][2] * axis[2];
        for (k = i; k > 0 && along[k - 1] > v; k--) along[k] = along[k - 1], order[k] = order[k - 1];
        along[k] = v, order[k] = i;
    }
    before[0] = _mm_setzero_ps();
    for (i = 0; i < n; i++) before[i + 1] = _mm_add_ps(before[i], _mm_setr_ps(points[order[i]][0], points[order[i]][1], points[order[i]][2], 0));
    total = before[n];
    for (one = 0; one <= n; one++)                       /* the first ``one`` are the first end, those up to ``two`` the next step ... */
        for (two = one; two <= n; two++)
            for (three = middle == 2 ? two : n; three <= n; three++) {
                const float p = (float)one, q = (float)(two - one), r = (float)((middle == 2 ? three : two) - two), s = (float)(n - (middle == 2 ? three : two));
                const float aa = middle == 2 ? p + q * (4 / 9.0f) + r * (1 / 9.0f) : p + q * 0.25f, bb = middle == 2 ? s + r * (4 / 9.0f) + q * (1 / 9.0f) : s + q * 0.25f;
                const float ab = middle == 2 ? (q + r) * (2 / 9.0f) : q * 0.25f, size = aa * bb - ab * ab;
                __m128 x, y, a, b, off;
                float got[4];
                if (size < 1e-4f) continue;
                x = middle == 2 ? _mm_mul_ps(_mm_add_ps(_mm_add_ps(before[one], before[two]), before[three]), _mm_set1_ps(1 / 3.0f))
                                : _mm_mul_ps(_mm_add_ps(before[one], before[two]), _mm_set1_ps(0.5f));
                y = _mm_sub_ps(total, x);
                a = _mm_mul_ps(_mm_sub_ps(_mm_mul_ps(x, _mm_set1_ps(bb)), _mm_mul_ps(y, _mm_set1_ps(ab))), _mm_set1_ps(1 / size));
                b = _mm_mul_ps(_mm_sub_ps(_mm_mul_ps(y, _mm_set1_ps(aa)), _mm_mul_ps(x, _mm_set1_ps(ab))), _mm_set1_ps(1 / size));
                a = _mm_min_ps(_mm_max_ps(a, _mm_setzero_ps()), _mm_set1_ps(255)), b = _mm_min_ps(_mm_max_ps(b, _mm_setzero_ps()), _mm_set1_ps(255));
                off = _mm_add_ps(_mm_add_ps(_mm_mul_ps(_mm_mul_ps(a, a), _mm_set1_ps(aa)), _mm_mul_ps(_mm_mul_ps(b, b), _mm_set1_ps(bb))),
                                 _mm_mul_ps(_mm_sub_ps(_mm_mul_ps(_mm_mul_ps(a, b), _mm_set1_ps(ab)), _mm_add_ps(_mm_mul_ps(a, x), _mm_mul_ps(b, y))), _mm_set1_ps(2)));
                _mm_storeu_ps(got, off);
                if (got[0] + got[1] + got[2] < least) {
                    least = got[0] + got[1] + got[2];
                    _mm_storeu_ps(got, a);
                    for (k = 0; k < 3; k++) ends[0][k] = got[k];
                    _mm_storeu_ps(got, b);
                    for (k = 0; k < 3; k++) ends[1][k] = got[k];
                }
            }
}

/* ``holes``: texels less than half opaque become transparent (three colours and nothing, only BC1 has that). ``three``: a block may have
   three colours without that too (not those of BC2 and BC3). ``slow``: every way to share out the steps, not only the most likely one. */
API void fast_bc1(const u8 *texels, u8 *out, int64_t count, int holes, int three, int slow) {
    static const u8 CODES4[4] = {0, 2, 3, 1}, CODES3[3] = {0, 2, 1};
    int64_t at;
    for (at = 0; at < count; at++, texels += 64, out += 8) {
        u8 points[16][4], place[16];
        float mean[4] = {0}, m[4][4] = {{0}}, axis[4], ends[2][3], low = 1e9f, high = -1e9f;
        int i, k, d, e, n = 0, middle;
        u32 codes, words[2];
        Colors best;
        for (i = 0; i < 16; i++)
            if (!holes || texels[4 * i + 3] >= 128) memcpy(points[n], texels + 4 * i, 4), place[n++] = (u8)i;
        if (!n) {                                       /* (nothing to see) */
            words[0] = 0, words[1] = 0xFFFFFFFFu;
            memcpy(out, words, 8);
            continue;
        }
        middle = n == 16 ? 2 : 1;
        for (i = 0; i < n; i++) for (k = 0; k < 3; k++) mean[k] += points[i][k];
        for (k = 0; k < 3; k++) mean[k] /= n;
        for (i = 0; i < n; i++) for (k = 0; k < 3; k++) for (d = 0; d < 3; d++) m[k][d] += (points[i][k] - mean[k]) * (points[i][d] - mean[d]);
        direction(m, 0, 3, axis);
        for (i = 0; i < n; i++) {
            const float along = (points[i][0] - mean[0]) * axis[0] + (points[i][1] - mean[1]) * axis[1] + (points[i][2] - mean[2]) * axis[2];
            if (along < low) low = along;
            if (along > high) high = along;
        }
        for (k = 0; k < 3; k++) ends[0][k] = mean[k] + low * axis[k], ends[1][k] = mean[k] + high * axis[k];
        walked(points, n, middle, ends, &best);
        polished(points, n, middle, &best);
        if (slow && best.error > 8 && high - low > 1) {
            const int first = middle;
            for (d = first; d >= (three ? 1 : first); d--) {
                Colors other;
                every_split(points, n, d, axis, ends);
                walked(points, n, d, ends, &other);
                polished(points, n, d, &other);
                if (other.error < best.error) best = other, middle = d;
            }
        }
        for (e = 0; e < 2; e++) words[e] = (u32)(best.q[e][0] << 11 | best.q[e][1] << 5 | best.q[e][2]);
        /* the order of the ends says whether there are four colours or three */
        if (middle == 2 ? words[0] < words[1] : words[0] > words[1]) {
            const u32 word = words[0];
            words[0] = words[1], words[1] = word;
            for (i = 0; i < n; i++) best.steps[i] = (u8)((middle == 2 ? 3 : 2) - best.steps[i]);
        }
        codes = 0xFFFFFFFFu;
        for (i = 0; i < n; i++) {
            const u32 code = middle == 2 ? words[0] == words[1] ? 0 : CODES4[best.steps[i]] : CODES3[best.steps[i]];
            codes = codes & ~(3u << 2 * place[i]) | code << 2 * place[i];
        }
        words[0] |= words[1] << 16, words[1] = codes;
        memcpy(out, words, 8);
    }
}
