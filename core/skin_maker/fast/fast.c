/* The parts of the Skin Maker that touch every texel, for all processor cores. core/skin_maker/fast/__init__.py calls them.

   Everything here gives the same bytes as the Python and Qt code it stands in for; without this library (another system, an old
   processor) that code does the work. Built by build.bat; cpu.c is compiled without AVX2, so that it can say whether it is there.

   Texels are premultiplied BGRA, four bytes each. A tile has 256 x 256. */
#include "shared.h"

static struct {
    SRWLOCK lock, owner;
    CONDITION_VARIABLE news, over;
    int threads, active, open, count;
    unsigned round;
    volatile LONG next;
    Work work;
    void *what;
} pool = {SRWLOCK_INIT, SRWLOCK_INIT, CONDITION_VARIABLE_INIT, CONDITION_VARIABLE_INIT};

static void *volatile spare;

static Room *room_taken(void) {
    void *room = InterlockedExchangePointer((void *volatile *)&spare, NULL);
    return (Room *)(room ? room : _aligned_malloc(sizeof(Room), 64));
}

static void room_back(Room *room) {
    room = (Room *)InterlockedExchangePointer((void *volatile *)&spare, room);
    if (room) _aligned_free(room);
}

static void take_part(Room *room) {
    for (;;) {
        LONG number = InterlockedIncrement(&pool.next) - 1;
        if (number >= pool.count) return;
        pool.work(pool.what, (int)number, room);
    }
}

static DWORD WINAPI worker(LPVOID none) {
    Room *room = (Room *)_aligned_malloc(sizeof(Room), 64);
    unsigned seen = 0;
    (void)none;
    if (!room) return 0;
    AcquireSRWLockExclusive(&pool.lock);
    for (;;) {
        while (!pool.open || pool.round == seen) SleepConditionVariableSRW(&pool.news, &pool.lock, INFINITE, 0);
        seen = pool.round;
        pool.active++;
        ReleaseSRWLockExclusive(&pool.lock);
        take_part(room);
        AcquireSRWLockExclusive(&pool.lock);
        if (!--pool.active) WakeConditionVariable(&pool.over);
    }
}

API void fast_start(int threads) {
    AcquireSRWLockExclusive(&pool.lock);
    while (pool.threads < threads - 1) {
        HANDLE thread = CreateThread(NULL, 1 << 18, worker, NULL, STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
        if (!thread) break;
        CloseHandle(thread);
        pool.threads++;
    }
    ReleaseSRWLockExclusive(&pool.lock);
}

int spread(Work work, void *what, int count) {
    int i, helpers;
    if (count > 1 && pool.threads && TryAcquireSRWLockExclusive(&pool.owner)) {
        Room *room = room_taken();
        if (!room) { ReleaseSRWLockExclusive(&pool.owner); return 0; }
        AcquireSRWLockExclusive(&pool.lock);
        pool.work = work, pool.what = what, pool.count = count, pool.next = 0, pool.open = 1, pool.round++;
        ReleaseSRWLockExclusive(&pool.lock);
        helpers = count - 1 < pool.threads ? count - 1 : pool.threads;
        if (helpers == pool.threads) WakeAllConditionVariable(&pool.news);
        else for (i = 0; i < helpers; i++) WakeConditionVariable(&pool.news);
        take_part(room);
        AcquireSRWLockExclusive(&pool.lock);
        pool.open = 0;
        while (pool.active) SleepConditionVariableSRW(&pool.over, &pool.lock, INFINITE, 0);
        ReleaseSRWLockExclusive(&pool.lock);
        ReleaseSRWLockExclusive(&pool.owner);
        room_back(room);
    } else {
        Room *room = room_taken();
        if (!room) return 0;
        for (i = 0; i < count; i++) work(what, i, room);
        room_back(room);
    }
    return 1;
}

/* ------------------------------------------------------------------------------------------------- eight texels at a time */
#define LOAD(p) _mm256_loadu_si256((const __m256i *)(p))
#define STORE(p, v) _mm256_storeu_si256((__m256i *)(p), v)
#define LOW(v) _mm256_unpacklo_epi8(v, _mm256_setzero_si256())
#define HIGH(v) _mm256_unpackhi_epi8(v, _mm256_setzero_si256())
#define SAME(v) _mm256_set1_epi16((short)(v))
#define ALPHA16(v) _mm256_shufflehi_epi16(_mm256_shufflelo_epi16(v, 0xFF), 0xFF)
#define MUL(a, b) _mm256_mullo_epi16(a, b)
#define ADD(a, b) _mm256_add_epi16(a, b)
#define SUB(a, b) _mm256_sub_epi16(a, b)

static __forceinline __m256i by255(__m256i x) {         /* x / 255, as Qt rounds it */
    return _mm256_srli_epi16(ADD(ADD(x, _mm256_srli_epi16(x, 8)), SAME(128)), 8);
}

static __forceinline __m256i by255wide(__m256i x) {     /* the same of 32 bits */
    return _mm256_srli_epi32(_mm256_add_epi32(_mm256_add_epi32(x, _mm256_srli_epi32(x, 8)), _mm256_set1_epi32(128)), 8);
}

static __forceinline __m256i alphas(__m256i x) {        /* the alpha of every texel in all its bytes */
    return _mm256_shuffle_epi8(x, _mm256_setr_epi8(3, 3, 3, 3, 7, 7, 7, 7, 11, 11, 11, 11, 15, 15, 15, 15, 3, 3, 3, 3, 7, 7, 7, 7, 11, 11, 11, 11, 15, 15, 15, 15));
}

static __forceinline __m256i times(__m256i x, __m256i by) {     /* every byte by the same byte of the other, / 255 */
    return _mm256_packus_epi16(by255(MUL(LOW(x), LOW(by))), by255(MUL(HIGH(x), HIGH(by))));
}

static int all_opaque(const u8 *p, int n) {
    __m256i all = _mm256_set1_epi32(-1);
    int i;
    for (i = 0; i < n; i += 8) all = _mm256_and_si256(all, LOAD(p + i * 4));
    return _mm256_testc_si256(all, _mm256_set1_epi32((int)0xFF000000));
}

/* colours that are not premultiplied (still blue first), and back */
static void straight(u8 *out, const u8 *in, int n) {
    const __m256i full = _mm256_set1_epi32((int)0xFF000000), spread_ = _mm256_set1_epi32(255);
    int i;
    for (i = 0; i < n; i += 8) {
        __m256i x = LOAD(in + i * 4), a = _mm256_srli_epi32(x, 24);
        if (_mm256_testc_si256(x, full)) { STORE(out + i * 4, x); continue; }
        if (_mm256_testz_si256(x, full)) { STORE(out + i * 4, _mm256_setzero_si256()); continue; }
        {
            /* (Qt has 1 / alpha from the processor's quick guess, made better once) */
            const __m256 of = _mm256_cvtepi32_ps(a), guess = _mm256_rcp_ps(of);
            const __m256 by = _mm256_mul_ps(_mm256_sub_ps(_mm256_add_ps(guess, guess), _mm256_mul_ps(guess, _mm256_mul_ps(guess, of))), _mm256_set1_ps(255.0f));
            __m256i b = _mm256_cvtps_epi32(_mm256_mul_ps(_mm256_cvtepi32_ps(_mm256_and_si256(x, spread_)), by));
            __m256i g = _mm256_cvtps_epi32(_mm256_mul_ps(_mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srli_epi32(x, 8), spread_)), by));
            __m256i r = _mm256_cvtps_epi32(_mm256_mul_ps(_mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srli_epi32(x, 16), spread_)), by));
            __m256i made = _mm256_or_si256(_mm256_or_si256(b, _mm256_slli_epi32(g, 8)), _mm256_or_si256(_mm256_slli_epi32(r, 16), _mm256_and_si256(x, full)));
            STORE(out + i * 4, _mm256_andnot_si256(_mm256_cmpeq_epi32(a, _mm256_setzero_si256()), made));
        }
    }
}

static void premultiplied(u8 *out, const u8 *in, int n) {
    const __m256i full = _mm256_set1_epi32((int)0xFF000000);
    int i;
    for (i = 0; i < n; i += 8) {
        __m256i x = LOAD(in + i * 4);
        STORE(out + i * 4, _mm256_testc_si256(x, full) ? x : times(x, _mm256_or_si256(alphas(x), full)));
    }
}

/* how light a mask is: 0 to 255 */
static void lights(u8 *out, const u8 *mask, int outside, int n) {
    const __m256i byte = _mm256_set1_epi32(255), pick = _mm256_setr_epi8(0, 4, 8, 12, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
                                                                        0, 4, 8, 12, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1);
    int i;
    for (i = 0; i < n; i += 8) {
        __m256i x = LOAD(mask + i * 4), b = _mm256_and_si256(x, byte), g = _mm256_and_si256(_mm256_srli_epi32(x, 8), byte);
        __m256i r = _mm256_and_si256(_mm256_srli_epi32(x, 16), byte), v;
        v = _mm256_add_epi32(_mm256_mullo_epi16(b, _mm256_set1_epi32(29)), _mm256_mullo_epi16(g, _mm256_set1_epi32(150)));
        v = _mm256_srli_epi32(_mm256_add_epi32(_mm256_add_epi32(v, _mm256_mullo_epi16(r, _mm256_set1_epi32(77))), _mm256_set1_epi32(128)), 8);
        if (outside) {
            __m256i more = _mm256_mullo_epi16(_mm256_sub_epi32(byte, _mm256_srli_epi32(x, 24)), _mm256_set1_epi32(outside));
            more = _mm256_srli_epi32(_mm256_mullo_epi32(more, _mm256_set1_epi32(32897)), 23);           /* (whole numbers, rounded down) */
            v = _mm256_min_epi32(_mm256_add_epi32(v, more), byte);
        }
        v = _mm256_shuffle_epi8(v, pick);
        _mm_storel_epi64((__m128i *)(out + i), _mm_unpacklo_epi32(_mm256_castsi256_si128(v), _mm256_extracti128_si256(v, 1)));
    }
}

static __forceinline __m256i four(const u8 *light) {    /* eight bytes, each for all four of a texel */
    __m256i v = _mm256_cvtepu8_epi32(_mm_loadl_epi64((const __m128i *)light));
    return _mm256_shuffle_epi8(v, _mm256_setr_epi8(0, 0, 0, 0, 4, 4, 4, 4, 8, 8, 8, 8, 12, 12, 12, 12, 0, 0, 0, 0, 4, 4, 4, 4, 8, 8, 8, 8, 12, 12, 12, 12));
}

static void weigh(u8 *out, const u8 *in, const u8 *light, int value, int n) {
    int i;
    if (light) for (i = 0; i < n; i += 8) STORE(out + i * 4, times(LOAD(in + i * 4), four(light + i)));
    else {
        __m256i by = _mm256_set1_epi8((char)value);
        for (i = 0; i < n; i += 8) STORE(out + i * 4, times(LOAD(in + i * 4), by));
    }
}

/* ------------------------------------------------------------------------------------------------- blend modes */
static void over(u8 *dst, const u8 *src, int n, int part) {
    const __m256i ones = _mm256_set1_epi8(-1), by = _mm256_set1_epi8((char)part);
    int i;
    for (i = 0; i < n; i += 8) {
        __m256i s = LOAD(src + i * 4), left;
        if (_mm256_testz_si256(s, s)) continue;
        if (part < 255) s = times(s, by);
        left = _mm256_xor_si256(alphas(s), ones);
        STORE(dst + i * 4, _mm256_testz_si256(left, left) ? s : _mm256_add_epi8(s, times(LOAD(dst + i * 4), left)));
    }
}

static void atop(u8 *dst, const u8 *src, int n, int part) {
    const __m256i ones = _mm256_set1_epi8(-1), by = _mm256_set1_epi8((char)part);
    int i;
    for (i = 0; i < n; i += 8) {
        __m256i s = LOAD(src + i * 4), d = LOAD(dst + i * 4), da, left;
        if (_mm256_testz_si256(s, s)) continue;
        if (part < 255) s = times(s, by);
        da = alphas(d), left = _mm256_xor_si256(alphas(s), ones);
        STORE(dst + i * 4, _mm256_packus_epi16(by255(ADD(MUL(LOW(s), LOW(da)), MUL(LOW(d), LOW(left)))),
                                               by255(ADD(MUL(HIGH(s), HIGH(da)), MUL(HIGH(d), HIGH(left))))));
    }
}

/* one of Qt's modes, of half the texels: 16 bits for every colour */
static __forceinline __m256i mixed(int mode, __m256i d, __m256i s) {
    const __m256i full = SAME(255);
    __m256i da = ALPHA16(d), sa = ALPHA16(s), rest = ADD(MUL(s, SUB(full, da)), MUL(d, SUB(full, sa))), out, a;
    a = SUB(full, by255(MUL(SUB(full, sa), SUB(full, da))));
    switch (mode) {
    case DARKEN: out = by255(ADD(_mm256_min_epu16(MUL(s, da), MUL(d, sa)), rest)); break;
    case LIGHTEN: out = by255(ADD(_mm256_max_epu16(MUL(s, da), MUL(d, sa)), rest)); break;
    case MULTIPLY: out = by255(ADD(MUL(s, d), rest)); break;
    case SCREEN: out = SUB(full, by255(MUL(SUB(full, d), SUB(full, s)))); break;
    case OVERLAY: case HARD: {
        __m256i dark = MUL(ADD(s, s), d), bright = SUB(MUL(sa, da), MUL(ADD(SUB(da, d), SUB(da, d)), SUB(sa, s)));
        __m256i is_dark = mode == OVERLAY ? _mm256_cmpgt_epi16(da, ADD(d, d)) : _mm256_cmpgt_epi16(sa, ADD(s, s));
        out = by255(ADD(_mm256_blendv_epi8(bright, dark, is_dark), rest));
        break;
    }
    case EXCLUSION: out = SUB(ADD(s, d), _mm256_srli_epi16(MUL(s, d), 7)); break;
    default: {                                          /* (difference: twice a product needs more than 16 bits) */
        __m256i twice = _mm256_min_epu16(MUL(s, da), MUL(d, sa)), none = _mm256_setzero_si256();
        __m256i lo = by255wide(_mm256_slli_epi32(_mm256_unpacklo_epi16(twice, none), 1)), hi = by255wide(_mm256_slli_epi32(_mm256_unpackhi_epi16(twice, none), 1));
        out = SUB(ADD(s, d), _mm256_packus_epi32(lo, hi));
    }
    }
    return _mm256_blend_epi16(out, a, 0x88);
}

#define ALL(mode_) \
    for (i = 0; i < n; i += 8) { \
        __m256i d = LOAD(dst + i * 4), s = LOAD(src + i * 4), lo = LOW(d), hi = HIGH(d), a, b; \
        a = mixed(mode_, lo, LOW(s)), b = mixed(mode_, hi, HIGH(s)); \
        if (part < 255) { \
            a = by255(ADD(MUL(a, SAME(part)), MUL(lo, SAME(255 - part)))); \
            b = by255(ADD(MUL(b, SAME(part)), MUL(hi, SAME(255 - part)))); \
        } \
        STORE(dst + i * 4, _mm256_packus_epi16(a, b)); \
    } break

static __forceinline int div255(int x) { return (x + (x >> 8) + 128) >> 8; }

static __forceinline int one_burn(int d, int s, int da, int sa) {
    const int src_da = s * da, dst_sa = d * sa, sa_da = sa * da, rest = s * (255 - da) + d * (255 - sa);
    if (src_da + dst_sa < sa_da) return div255(rest);
    if (s == 0) return div255(dst_sa + rest);
    return div255(sa * (src_da + dst_sa - sa_da) / s + rest);
}

static __forceinline int one_dodge(int d, int s, int da, int sa) {
    const int src_da = s * da, dst_sa = d * sa, sa_da = sa * da, rest = s * (255 - da) + d * (255 - sa);
    if (src_da + dst_sa > sa_da) return div255(sa_da + rest);
    if (s == sa || sa == 0) return div255(rest);
    return div255(255 * dst_sa / (255 - 255 * s / sa) + rest);
}

static int roots[256];

static __forceinline int one_soft(int d, int s, int da, int sa) {
    const int twice = s << 1, of = da ? 255 * d / da : 0, rest = (s * (255 - da) + d * (255 - sa)) * 255;
    if (twice < sa) return (d * (sa * 255 + (twice - sa) * (255 - of)) + rest) / 65025;
    if (4 * d <= da) return (d * sa * 255 + da * (twice - sa) * ((((16 * of - 12 * 255) * of + 3 * 65025) * of) / 65025) + rest) / 65025;
    return (d * sa * 255 + da * (twice - sa) * (roots[of & 255] - of) + rest) / 65025;
}

#define EACH(fn) \
    for (i = 0; i < n * 4; i += 4) { \
        const int da = dst[i + 3], sa = src[i + 3]; \
        int j, v[4]; \
        if (!sa && !src[i] && !src[i + 1] && !src[i + 2]) continue; \
        for (j = 0; j < 3; j++) v[j] = fn(dst[i + j], src[i + j], da, sa); \
        v[3] = 255 - div255((255 - sa) * (255 - da)); \
        for (j = 0; j < 4; j++) dst[i + j] = (u8)(part == 255 ? v[j] : div255(v[j] * part + dst[i + j] * (255 - part))); \
    } break

static void qt_mode(u8 *dst, const u8 *src, int n, int mode, int part) {
    int i;
    switch (mode) {
    case DARKEN: ALL(DARKEN);
    case LIGHTEN: ALL(LIGHTEN);
    case MULTIPLY: ALL(MULTIPLY);
    case SCREEN: ALL(SCREEN);
    case OVERLAY: ALL(OVERLAY);
    case HARD: ALL(HARD);
    case DIFFERENCE: ALL(DIFFERENCE);
    case EXCLUSION: ALL(EXCLUSION);
    case PLUS:
        for (i = 0; i < n; i += 8) {
            __m256i d = LOAD(dst + i * 4), made = _mm256_adds_epu8(d, LOAD(src + i * 4));
            if (part < 255) made = _mm256_packus_epi16(by255(ADD(MUL(LOW(made), SAME(part)), MUL(LOW(d), SAME(255 - part)))),
                                                       by255(ADD(MUL(HIGH(made), SAME(part)), MUL(HIGH(d), SAME(255 - part)))));
            STORE(dst + i * 4, made);
        }
        break;
    case ERASE: {                                       /* (less of what is there) */
        const __m256i ones = _mm256_set1_epi8(-1);
        for (i = 0; i < n; i += 8) {
            __m256i left = _mm256_xor_si256(alphas(LOAD(src + i * 4)), ones);
            if (part < 255) left = _mm256_add_epi8(times(left, _mm256_set1_epi8((char)part)), _mm256_set1_epi8((char)(255 - part)));
            STORE(dst + i * 4, times(LOAD(dst + i * 4), left));
        }
        break;
    }
    case BURN: EACH(one_burn);
    case DODGE: EACH(one_dodge);
    case SOFT: EACH(one_soft);
    }
}

/* the modes that look at the three colours together: straight texels below and above -> colour (its alpha means nothing) */
typedef struct { __m256 r, g, b; } Three;

static __forceinline Three planes(__m256i x) {
    const __m256i byte = _mm256_set1_epi32(255);
    Three p;
    p.b = _mm256_cvtepi32_ps(_mm256_and_si256(x, byte));
    p.g = _mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srli_epi32(x, 8), byte));
    p.r = _mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srli_epi32(x, 16), byte));
    return p;
}

static __forceinline __m256 luma(Three p) {
    return _mm256_add_ps(_mm256_add_ps(_mm256_mul_ps(p.r, _mm256_set1_ps(0.3f)), _mm256_mul_ps(p.g, _mm256_set1_ps(0.59f))), _mm256_mul_ps(p.b, _mm256_set1_ps(0.11f)));
}

static __forceinline __m256 least(Three p) { return _mm256_min_ps(_mm256_min_ps(p.r, p.g), p.b); }
static __forceinline __m256 most(Three p) { return _mm256_max_ps(_mm256_max_ps(p.r, p.g), p.b); }

static __forceinline Three saturated(Three p, Three like) {
    __m256 low = least(p), by = _mm256_div_ps(_mm256_sub_ps(most(like), least(like)), _mm256_max_ps(_mm256_sub_ps(most(p), low), _mm256_set1_ps(1e-4f)));
    p.r = _mm256_mul_ps(_mm256_sub_ps(p.r, low), by), p.g = _mm256_mul_ps(_mm256_sub_ps(p.g, low), by), p.b = _mm256_mul_ps(_mm256_sub_ps(p.b, low), by);
    return p;
}

static __forceinline Three lit(Three p, __m256 light) {
    const __m256 tiny = _mm256_set1_ps(1e-4f);
    __m256 more = _mm256_sub_ps(light, luma(p)), low = least(p), high = most(p), by;
    by = _mm256_min_ps(_mm256_div_ps(light, _mm256_max_ps(_mm256_sub_ps(_mm256_sub_ps(light, low), more), tiny)),
                       _mm256_div_ps(_mm256_sub_ps(_mm256_set1_ps(255.0f), light), _mm256_max_ps(_mm256_sub_ps(_mm256_add_ps(high, more), light), tiny)));
    by = _mm256_min_ps(by, _mm256_set1_ps(1.0f));
    more = _mm256_sub_ps(more, light);
    p.r = _mm256_add_ps(_mm256_mul_ps(_mm256_add_ps(p.r, more), by), light);
    p.g = _mm256_add_ps(_mm256_mul_ps(_mm256_add_ps(p.g, more), by), light);
    p.b = _mm256_add_ps(_mm256_mul_ps(_mm256_add_ps(p.b, more), by), light);
    return p;
}

static __forceinline __m256i whole(__m256 v) {
    v = _mm256_add_ps(v, _mm256_set1_ps(0.5f));
    return _mm256_cvttps_epi32(_mm256_min_ps(_mm256_max_ps(v, _mm256_setzero_ps()), _mm256_set1_ps(255.0f)));
}

static void together(u8 *out, const u8 *below, const u8 *above, int n, int mode) {
    int i;
    for (i = 0; i < n; i += 8) {
        __m256i bx = LOAD(below + i * 4), sx = LOAD(above + i * 4);
        Three b = planes(bx), s = planes(sx), made;
        if (mode == DARKER || mode == LIGHTER) {
            __m256i weights = _mm256_setr_epi16(11, 59, 30, 0, 11, 59, 30, 0, 11, 59, 30, 0, 11, 59, 30, 0), more;
            __m256i bl = _mm256_hadd_epi32(_mm256_madd_epi16(LOW(bx), weights), _mm256_madd_epi16(HIGH(bx), weights));
            __m256i sl = _mm256_hadd_epi32(_mm256_madd_epi16(LOW(sx), weights), _mm256_madd_epi16(HIGH(sx), weights));
            more = _mm256_cmpgt_epi32(sl, bl);
            STORE(out + i * 4, mode == LIGHTER ? _mm256_blendv_epi8(bx, sx, more) : _mm256_blendv_epi8(sx, bx, more));
            continue;
        }
        switch (mode) {
        case HUE: made = lit(saturated(s, b), luma(b)); break;
        case SATURATION: made = lit(saturated(b, s), luma(b)); break;
        case COLOR: made = lit(s, luma(b)); break;
        default: made = lit(b, luma(s));
        }
        STORE(out + i * 4, _mm256_or_si256(whole(made.b), _mm256_or_si256(_mm256_slli_epi32(whole(made.g), 8), _mm256_slli_epi32(whole(made.r), 16))));
    }
}

static void by_numbers(u8 *dst, const u8 *src, int n, int mode, int part, const u8 *table, Room *room) {
    u8 *below = room->a, *above = room->b, *made = room->c;
    const __m256i full = _mm256_set1_epi32((int)0xFF000000), ones = _mm256_set1_epi8(-1);
    const int everywhere = all_opaque(dst, n);
    int i;
    straight(below, dst, n), straight(above, src, n);
    if (mode == BY_TABLE)
        for (i = 0; i < n * 4; i += 4) {
            made[i] = table[below[i] << 8 | above[i]];
            made[i + 1] = table[below[i + 1] << 8 | above[i + 1]];
            made[i + 2] = table[below[i + 2] << 8 | above[i + 2]];
        }
    else together(made, below, above, n, mode);
    for (i = 0; i < n; i += 8) {
        __m256i m = LOAD(made + i * 4), s = LOAD(above + i * 4);
        if (!everywhere) {                              /* (over nothing a colour stays as it is) */
            __m256i there = alphas(LOAD(dst + i * 4)), left = _mm256_xor_si256(there, ones), a, b;
            /* (x + 127) / 255, rounded down: the same as (x + 128 + ((x + 128) >> 8)) >> 8 */
            a = ADD(ADD(MUL(LOW(m), LOW(there)), MUL(LOW(s), LOW(left))), SAME(128)), b = ADD(ADD(MUL(HIGH(m), HIGH(there)), MUL(HIGH(s), HIGH(left))), SAME(128));
            a = _mm256_srli_epi16(ADD(a, _mm256_srli_epi16(a, 8)), 8), b = _mm256_srli_epi16(ADD(b, _mm256_srli_epi16(b, 8)), 8);
            m = _mm256_packus_epi16(a, b);
        }
        STORE(made + i * 4, _mm256_blendv_epi8(m, s, full));
    }
    premultiplied(made, made, n);
    over(dst, made, n, part);
}

static void blend(u8 *dst, const u8 *src, int n, int mode, int opacity, int keep, const u8 *table, Room *room) {
    const __m256i full = _mm256_set1_epi32((int)0xFF000000);
    const int part = opacity * 255 >> 8;
    u8 *before = room->light;
    int i;
    if (opacity <= 0) return;
    if (mode == OVER) {
        if (keep) atop(dst, src, n, part); else over(dst, src, n, part);
        return;
    }
    if (keep && all_opaque(dst, n)) keep = 0;
    if (keep) {                                         /* (what is there counts as full colours) */
        for (i = 0; i < n; i++) before[i] = dst[i * 4 + 3];
        straight(dst, dst, n);
        for (i = 0; i < n; i += 8) STORE(dst + i * 4, _mm256_or_si256(LOAD(dst + i * 4), full));
    }
    if (mode >= BY_TABLE) by_numbers(dst, src, n, mode, part, table, room);
    else qt_mode(dst, src, n, mode, part);
    if (keep) {
        for (i = 0; i < n; i++) dst[i * 4 + 3] = before[i];
        premultiplied(dst, dst, n);
    }
}

/* ------------------------------------------------------------------------------------------------- the layers of a tile */
typedef struct {
    u8 *out;
    const u8 *under;
    const Op *ops;
    int32_t count, state;                   /* state: 0 texels, 1 nothing, 2 one colour, 3 colours are not known yet: they are in ``out`` */
    u32 color;                              /* (then: so many) */
    int32_t at;                             /* (and the op that asks for them) */
} Job;

/* the light of an op's mask for a band; NULL: ``value`` everywhere */
static const u8 *shown(const Op *op, int from, Room *room) {
    if (!op->mask) return NULL;
    if (op->flags & BYTES) return op->mask + from;
    lights(room->light, op->mask + from * 4, op->value, COUNT);
    return room->light;
}

static int looked_up(u8 *made, const Op *op) {          /* straight texels, through the tables of an adjustment */
    int i;
    if (op->code == TABLE) {
        const u8 *r = op->table, *g = r + 256, *b = g + 256;
        for (i = 0; i < COUNT * 4; i += 4) made[i] = b[made[i]], made[i + 1] = g[made[i + 1]], made[i + 2] = r[made[i + 2]];
    } else {
        const u32 *table = (const u32 *)op->table;
        for (i = 0; i < COUNT * 4; i += 4) {
            u32 found = table[made[i + 2] | made[i + 1] << 8 | made[i] << 16];
            if (found < 0xFF000000u) return 0;
            made[i] = (u8)(found >> 16), made[i + 1] = (u8)(found >> 8), made[i + 2] = (u8)found;
        }
    }
    return 1;
}

/* the colours that are not in the table yet, each of them only once in all tiles (a 1 in the table: somebody has it in a list) */
static int unknown(u32 *list, int count, const u8 *made, u32 *table) {
    int i;
    for (i = 0; i < COUNT * 4; i += 4) {
        const u32 color = made[i + 2] | made[i + 1] << 8 | made[i] << 16;
        if (!table[color] && !InterlockedCompareExchange((volatile LONG *)&table[color], 1, 0)) list[count++] = color;
    }
    return count;
}

static void put_together(void *what, int number, Room *room) {
    Job *job = (Job *)what + number;
    const __m256i full = _mm256_set1_epi32((int)0xFF000000);
    int from, i, there = 0, colors = 0, ops = job->count;
    job->state = 0;
    for (from = 0; from < TILE * TILE; from += COUNT) {
        u8 *now = room->stack[0];
        int depth = 0, k, some[DEPTH + 1];              /* some: is there anything in it yet? */
        some[0] = job->under != NULL;
        if (some[0]) memcpy(now, job->under + from * 4, COUNT * 4);
        for (k = 0; k < ops; k++) {
            const Op *op = job->ops + k;
            const u8 *light, *src;
            switch (op->code) {
            case PUSH:
                now = room->stack[++depth], some[depth] = 0;
                break;
            case MARK:
                some[depth + 1] = some[depth];
                if (some[depth]) memcpy(room->stack[depth + 1], now, COUNT * 4);
                now = room->stack[++depth];
                break;
            case POP:
                depth--;
                if (some[depth + 1] && (some[depth] || !(op->flags & KEEP))) {
                    if (!some[depth]) memset(room->stack[depth], 0, COUNT * 4);
                    if (!some[depth] && op->opacity >= 256) memcpy(room->stack[depth], now, COUNT * 4);
                    else blend(room->stack[depth], now, COUNT, op->mode, op->opacity, op->flags & KEEP, op->table, room);
                    some[depth] = 1;
                }
                now = room->stack[depth];
                break;
            case WEIGH:
                if (!some[depth]) break;
                light = shown(op, from, room);
                if (!light && !op->value) some[depth] = 0;
                else if (light || op->value < 255) weigh(now, now, light, op->value, COUNT);
                break;
            case LAYER:
                src = op->src + from * 4;
                if (!some[depth] && op->flags & KEEP) break;
                light = shown(op, from, room);
                if (!light && !op->value) break;
                if (light || op->value < 255) {
                    u8 *own = room->stack[DEPTH];
                    weigh(own, src, light, op->value, COUNT);
                    src = own;
                }
                if (!some[depth]) {
                    if (op->opacity >= 256) { memcpy(now, src, COUNT * 4), some[depth] = 1; break; }
                    memset(now, 0, COUNT * 4), some[depth] = 1;
                }
                blend(now, src, COUNT, op->mode, op->opacity, op->flags & KEEP, op->table, room);
                break;
            case BETWEEN: {                             /* from what was there before the group to what is there now */
                u8 *old = room->stack[--depth];
                light = shown(op, from, room);
                if (some[depth] || some[depth + 1]) {
                    const __m256 half = _mm256_set1_ps(0.5f);
                    const __m256i none = _mm256_setzero_si256();
                    if (!some[depth]) memset(old, 0, COUNT * 4);
                    if (!some[depth + 1]) memset(now, 0, COUNT * 4);
                    for (i = 0; i < COUNT; i += 2) {
                        float v0 = (float)(light ? light[i] : op->value) * op->amount, v1 = (float)(light ? light[i + 1] : op->value) * op->amount;
                        __m256 by = _mm256_setr_ps(v0, v0, v0, v0, v1, v1, v1, v1);
                        __m256 a = _mm256_cvtepi32_ps(_mm256_cvtepu8_epi32(_mm_loadl_epi64((const __m128i *)(old + i * 4))));
                        __m256 b = _mm256_cvtepi32_ps(_mm256_cvtepu8_epi32(_mm_loadl_epi64((const __m128i *)(now + i * 4))));
                        __m256i v = _mm256_cvttps_epi32(_mm256_add_ps(_mm256_add_ps(a, _mm256_mul_ps(_mm256_sub_ps(b, a), by)), half));
                        v = _mm256_permute4x64_epi64(_mm256_packs_epi32(v, none), 0x08);
                        _mm_storel_epi64((__m128i *)(old + i * 4), _mm_packus_epi16(_mm256_castsi256_si128(v), _mm_setzero_si128()));
                    }
                    some[depth] = 1;
                }
                now = old;
                break;
            }
            case TABLE: case COLORS: {
                u8 *made = room->stack[DEPTH];
                if (!some[depth]) break;
                if (!op->mask && !op->value) break;
                straight(made, now, COUNT);
                if (job->state == 3 || !looked_up(made, op)) {          /* (from here on it only looks for those that are missing) */
                    if (job->state != 3) job->state = 3, job->at = k, ops = k + 1;
                    straight(made, now, COUNT);
                    colors = unknown((u32 *)job->out, colors, made, (u32 *)op->table);
                    break;
                }
                light = shown(op, from, room);
                if (op->mode == OVER && op->opacity >= 256 && !light && op->value == 255) premultiplied(now, made, COUNT);
                else {
                    for (i = 0; i < COUNT; i += 8) STORE(made + i * 4, _mm256_or_si256(LOAD(made + i * 4), full));
                    if (light || op->value < 255) weigh(made, made, light, op->value, COUNT);
                    blend(now, made, COUNT, op->mode, op->opacity, 1, op->table && op->src ? op->src : NULL, room);
                }
                break;
            }
            }
        }
        if (job->state == 3) continue;
        if (some[0]) memcpy(job->out + from * 4, now, COUNT * 4), there = 1;
        else memset(job->out + from * 4, 0, COUNT * 4);
    }
    if (job->state == 3) { job->color = (u32)colors; return; }
    job->state = there ? 0 : 1;
    if (there) {
        const u32 *p = (const u32 *)job->out, first = p[0];
        if (p[TILE * TILE - 1] == first && p[TILE * 128 + 128] == first) {
            const __m256i same = _mm256_set1_epi32((int)first);
            for (i = 0; i < TILE * TILE; i += 8) if (_mm256_movemask_epi8(_mm256_cmpeq_epi32(LOAD(p + i), same)) != -1) return;
            job->state = 2, job->color = first;
        }
    }
}

API int fast_layers(Job *jobs, int count) { return spread(put_together, jobs, count); }

/* ------------------------------------------------------------------------------------------------- half the size */
typedef struct {
    u8 *out;
    const u8 *part[4];                      /* upper left, upper right, lower left, lower right */
    int32_t kind[4];                        /* 0 nothing, 1 one colour, 2 texels */
    u32 color[4];
    int32_t bytes, state;                   /* bytes: of a texel, 4 or 1; state: 0 texels, 1 nothing, 2 one colour */
    u32 all;
    int32_t unused;
} Half;

static __forceinline __m256i lower_mean(__m256i a, __m256i b) {
    return _mm256_sub_epi8(_mm256_avg_epu8(a, b), _mm256_and_si256(_mm256_xor_si256(a, b), _mm256_set1_epi8(1)));
}

static void half_row(u8 *to, const u8 *up, const u8 *down, int count) {     /* (rounded down the first time and up the second) */
    int x = 0, i;
    for (; x + 8 <= count; x += 8) {
        __m256 a = _mm256_castsi256_ps(lower_mean(LOAD(up + x * 8), LOAD(down + x * 8)));
        __m256 b = _mm256_castsi256_ps(lower_mean(LOAD(up + x * 8 + 32), LOAD(down + x * 8 + 32)));
        __m256i even = _mm256_castps_si256(_mm256_shuffle_ps(a, b, 0x88)), odd = _mm256_castps_si256(_mm256_shuffle_ps(a, b, 0xDD));
        STORE(to + x * 4, _mm256_permute4x64_epi64(_mm256_avg_epu8(even, odd), 0xD8));
    }
    for (; x < count; x++)
        for (i = 0; i < 4; i++) to[x * 4 + i] = (u8)((((up[x * 8 + i] + down[x * 8 + i]) >> 1) + ((up[x * 8 + 4 + i] + down[x * 8 + 4 + i]) >> 1) + 1) >> 1);
}

static void halve(void *what, int number, Room *room) {
    Half *job = (Half *)what + number;
    int i, x, y;
    (void)room;
    for (i = 0; i < 4; i++) {
        const int bytes = job->bytes;
        u8 *to = job->out + ((i >> 1) * 128 * TILE + (i & 1) * 128) * bytes;
        const u8 *from = job->part[i];
        for (y = 0; y < 128; y++, to += TILE * bytes) {
            if (job->kind[i] == 0) memset(to, 0, 128 * bytes);
            else if (job->kind[i] == 1) {
                if (bytes == 1) memset(to, (int)job->color[i], 128);
                else for (x = 0; x < 128; x += 8) STORE(to + x * 4, _mm256_set1_epi32((int)job->color[i]));
            } else if (bytes == 4) {
                const u8 *up = from + y * 2 * TILE * 4, *down = up + TILE * 4;
                half_row(to, up, down, 128);
            } else {
                const u8 *up = from + y * 2 * TILE, *down = up + TILE;
                const __m256i ones = _mm256_set1_epi8(1);
                for (x = 0; x < 128; x += 16) {
                    __m256i sum = ADD(_mm256_maddubs_epi16(LOAD(up + x * 2), ones), _mm256_maddubs_epi16(LOAD(down + x * 2), ones));
                    sum = _mm256_srli_epi16(ADD(sum, SAME(2)), 2);
                    _mm_storeu_si128((__m128i *)(to + x), _mm256_castsi256_si128(_mm256_permute4x64_epi64(_mm256_packus_epi16(sum, sum), 0xD8)));
                }
            }
        }
    }
    {
        const int size = TILE * TILE * job->bytes;
        const u8 *p = job->out;
        const u32 first = job->bytes == 4 ? *(const u32 *)p : p[0] * 0x01010101u;
        const __m256i same = _mm256_set1_epi32((int)first);
        job->state = 0;
        for (i = 0; i < size; i += 32) if (_mm256_movemask_epi8(_mm256_cmpeq_epi8(LOAD(p + i), same)) != -1) return;
        job->state = first ? 2 : 1, job->all = job->bytes == 4 ? first : p[0];
    }
}

API int fast_halve(Half *jobs, int count) { return spread(halve, jobs, count); }

typedef struct {
    u8 *out;                                /* rows without a gap */
    const u8 *in;
    int64_t stride;
    int32_t w, h;                           /* of ``out`` */
} Shrink;

#define LOT 32

static void shrink_rows(void *what, int number, Room *room) {
    const Shrink *s = (const Shrink *)what;
    int y = number * LOT, end = y + LOT < s->h ? y + LOT : s->h;
    (void)room;
    for (; y < end; y++) half_row(s->out + (size_t)y * s->w * 4, s->in + y * 2 * s->stride, s->in + (y * 2 + 1) * s->stride, s->w);
}

typedef struct {
    const u32 *colors;                      /* 0xBBGGRR, each of them once */
    u32 *table;                             /* what becomes of every colour, 0xFFBBGGRR */
    int64_t count;
    int32_t colorize, spare;
    float keep, more;                       /* the lightness: times this, plus this */
    float hue, saturation, strong;          /* (a sixth of the circle is 1; ``strong``: divide by it instead, when it is not 0) */
} Hues;

/* the rest of a division by 6, as numpy has it, for numbers from -12 to 12 */
static __m256 rest_of_6(__m256 v) {
    const __m256 six = _mm256_set1_ps(6), none = _mm256_setzero_ps();
    v = _mm256_sub_ps(v, _mm256_and_ps(_mm256_cmp_ps(v, six, _CMP_GE_OQ), six));
    v = _mm256_add_ps(v, _mm256_and_ps(_mm256_cmp_ps(v, _mm256_set1_ps(-6), _CMP_LE_OQ), six));
    return _mm256_add_ps(v, _mm256_and_ps(_mm256_cmp_ps(v, none, _CMP_LT_OQ), six));
}

#define MANY 8192
#define REAL(v) _mm256_set1_ps(v)

static void hue_part(void *what, int number, Room *room) {      /* (the same steps as filters._hue_saturation) */
    const Hues *h = (const Hues *)what;
    const u32 *from = h->colors + (int64_t)number * MANY;
    const int count = (int)(h->count - (int64_t)number * MANY < MANY ? h->count - (int64_t)number * MANY : MANY);
    const __m256 one = REAL(1), none = _mm256_setzero_ps(), half = REAL(0.5f), sign = REAL(-0.0f), two = REAL(2);
    const __m256i byte = _mm256_set1_epi32(255);
    int x, i;
    (void)room;
    for (x = 0; x < count; x += 8) {
        u32 some[8], made[8];
        __m256i c, out = _mm256_set1_epi32((int)0xFF000000);
        __m256 rgb[3], high, low, light, hue, much, strength, base;
        const int here = count - x < 8 ? count - x : 8;
        for (i = 0; i < 8; i++) some[i] = from[x + (i < here ? i : 0)];
        c = LOAD(some);
        for (i = 0; i < 3; i++) {
            rgb[i] = _mm256_div_ps(_mm256_cvtepi32_ps(_mm256_and_si256(_mm256_srl_epi32(c, _mm_cvtsi32_si128(i * 8)), byte)), REAL(255));
            if (!h->colorize) rgb[i] = _mm256_add_ps(_mm256_mul_ps(rgb[i], REAL(h->keep)), REAL(h->more));
        }
        high = _mm256_max_ps(_mm256_max_ps(rgb[0], rgb[1]), rgb[2]), low = _mm256_min_ps(_mm256_min_ps(rgb[0], rgb[1]), rgb[2]);
        light = _mm256_div_ps(_mm256_add_ps(high, low), two);
        if (h->colorize) {
            light = _mm256_add_ps(_mm256_mul_ps(light, REAL(h->keep)), REAL(h->more));
            hue = REAL(h->hue), much = REAL(h->saturation);
        } else {
            const __m256 size = _mm256_sub_ps(high, low), safe = _mm256_blendv_ps(one, size, _mm256_cmp_ps(size, none, _CMP_GT_OQ));
            const __m256 red = _mm256_div_ps(_mm256_sub_ps(rgb[1], rgb[2]), safe);
            const __m256 green = _mm256_add_ps(_mm256_div_ps(_mm256_sub_ps(rgb[2], rgb[0]), safe), two);
            const __m256 blue = _mm256_add_ps(_mm256_div_ps(_mm256_sub_ps(rgb[0], rgb[1]), safe), REAL(4));
            hue = _mm256_blendv_ps(blue, green, _mm256_cmp_ps(high, rgb[1], _CMP_EQ_OQ));
            hue = _mm256_blendv_ps(hue, red, _mm256_cmp_ps(high, rgb[0], _CMP_EQ_OQ));
            hue = rest_of_6(_mm256_add_ps(hue, REAL(h->hue)));
            much = _mm256_sub_ps(one, _mm256_andnot_ps(sign, _mm256_sub_ps(_mm256_mul_ps(two, light), one)));
            much = _mm256_div_ps(size, _mm256_max_ps(much, REAL(1e-6f)));
            much = h->strong != 0 ? _mm256_div_ps(much, REAL(h->strong)) : _mm256_mul_ps(much, REAL(h->saturation));
            much = _mm256_min_ps(much, one);
        }
        strength = _mm256_mul_ps(_mm256_sub_ps(one, _mm256_andnot_ps(sign, _mm256_sub_ps(_mm256_mul_ps(two, light), one))), much);
        base = _mm256_sub_ps(light, _mm256_div_ps(strength, two));
        for (i = 0; i < 3; i++) {
            __m256 v = _mm256_sub_ps(rest_of_6(_mm256_add_ps(hue, REAL(i == 0 ? 0.0f : i == 1 ? 4.0f : 2.0f))), REAL(3));
            v = _mm256_min_ps(_mm256_max_ps(_mm256_sub_ps(_mm256_andnot_ps(sign, v), one), none), one);
            v = _mm256_add_ps(_mm256_mul_ps(_mm256_add_ps(base, _mm256_mul_ps(strength, v)), REAL(255)), half);
            v = _mm256_min_ps(_mm256_max_ps(v, none), REAL(255));
            out = _mm256_or_si256(out, _mm256_sll_epi32(_mm256_cvttps_epi32(v), _mm_cvtsi32_si128(i * 8)));
        }
        STORE(made, out);
        for (i = 0; i < here; i++) h->table[some[i]] = made[i];
    }
}

API int fast_hues(Hues *all) { return spread(hue_part, all, (int)((all->count + MANY - 1) / MANY)); }

API int fast_shrink(Shrink *all) { return spread(shrink_rows, all, (all->h + LOT - 1) / LOT); }

/* ------------------------------------------------------------------------------------------------- what of a tile is not empty */
typedef struct {
    const u8 *texels;
    int32_t bytes, left, top, right, bottom, unused;    /* right <= left: nothing */
} Box;

static void find_box(void *what, int number, Room *room) {
    Box *box = (Box *)what + number;
    const __m256i alpha = box->bytes == 4 ? _mm256_set1_epi32((int)0xFF000000) : _mm256_set1_epi8(-1);
    const int wide = TILE * box->bytes;
    int x, y, top = -1, bottom = -1, left = TILE, right = -1;
    __m256i columns[32];
    (void)room;
    memset(columns, 0, sizeof columns);
    for (y = 0; y < TILE; y++) {
        const u8 *row = box->texels + y * wide;
        __m256i any = _mm256_setzero_si256();
        for (x = 0; x < wide; x += 32) {
            __m256i v = _mm256_and_si256(LOAD(row + x), alpha);
            any = _mm256_or_si256(any, v), columns[x / 32] = _mm256_or_si256(columns[x / 32], v);
        }
        if (!_mm256_testz_si256(any, any)) { if (top < 0) top = y; bottom = y; }
    }
    for (x = 0; x < wide; x++) if (((const u8 *)columns)[x]) { if (left == TILE) left = x / box->bytes; right = x / box->bytes; }
    box->left = left, box->top = top, box->right = right + 1, box->bottom = bottom + 1;
}

API int fast_boxes(Box *boxes, int count) { return spread(find_box, boxes, count); }

/* ------------------------------------------------------------------------------------------------- the dabs of a brush */
typedef struct {
    const u8 *dab;                          /* its texel that lies on (x, y) */
    int64_t stride;
    int32_t x, y, w, h;                     /* where on the tile */
    int32_t opacity, unused;
} Dab;

typedef struct {
    u8 *tile;
    const Dab *dabs;
    int32_t count, unused;
} Dabs;

static void put_dabs(void *what, int number, Room *room) {
    Dabs *job = (Dabs *)what + number;
    int k, y;
    (void)room;
    for (k = 0; k < job->count; k++) {
        const Dab *dab = job->dabs + k;
        const int part = dab->opacity * 255 >> 8, most_ = dab->w & ~7;
        if (dab->opacity <= 0) continue;
        for (y = 0; y < dab->h; y++) {
            u8 *to = job->tile + ((dab->y + y) * TILE + dab->x) * 4;
            const u8 *from = dab->dab + y * dab->stride;
            if (most_) over(to, from, most_, part);
            if (most_ < dab->w) {
                u8 a[32] = {0}, b[32] = {0};
                const int rest = (dab->w - most_) * 4;
                memcpy(a, to + most_ * 4, rest), memcpy(b, from + most_ * 4, rest);
                over(a, b, 8, part);
                memcpy(to + most_ * 4, a, rest);
            }
        }
    }
}

API int fast_dabs(Dabs *jobs, int count) { return spread(put_dabs, jobs, count); }

/* ------------------------------------------------------------------------------------------------- moved, turned and distorted */
typedef struct {
    u8 *out;                                /* a tile */
    const u8 *const *tiles;                 /* those of the picture it is taken from, row by row; NULL: nothing */
    double m[9];                            /* from the middle of a texel of the tile to where that is in the picture: (x, y, 1) by its rows */
    int32_t across, down;                   /* so many tiles, */
    int32_t left, top;                      /* the first of them has this number */
    int32_t bytes, smooth, state, unused;   /* state: 0 texels, 1 nothing */
} Warp;

static __forceinline const u8 *texel(const Warp *w, int x, int y) {
    const int tx = (x >> 8) - w->left, ty = (y >> 8) - w->top;
    const u8 *tile = (unsigned)tx < (unsigned)w->across && (unsigned)ty < (unsigned)w->down ? w->tiles[ty * w->across + tx] : NULL;
    return tile ? tile + ((y & 255) * TILE + (x & 255)) * w->bytes : NULL;
}

static void warp(void *what, int number, Room *room) {
    static const u8 nothing[4] = {0, 0, 0, 0};
    Warp *w = (Warp *)what + number;
    const double *m = w->m;
    const int flat = m[6] == 0 && m[7] == 0 && m[8] == 1, bytes = w->bytes;
    /* (whole numbers with 32 bits behind the point, as long as they are not huge) */
    const int whole_ = flat && fabs(m[0]) < 4096 && fabs(m[1]) < 4096 && fabs(m[3]) < 4096 && fabs(m[4]) < 4096 && fabs(m[2]) < 1e6 && fabs(m[5]) < 1e6;
    const double point = 4294967296.0;
    const int64_t right_u = (int64_t)(m[0] * point), right_v = (int64_t)(m[3] * point);
    int x, y, any = 0;
    (void)room;
    for (y = 0; y < TILE; y++) {
        u8 *to = w->out + y * TILE * bytes;
        const double px = m[1] * (y + 0.5) + m[2], py = m[4] * (y + 0.5) + m[5], pw = m[7] * (y + 0.5) + m[8];
        int64_t line_u = 0, line_v = 0;
        if (whole_) line_u = (int64_t)floor((m[0] * 0.5 + px) * point + 0.5), line_v = (int64_t)floor((m[3] * 0.5 + py) * point + 0.5);
        for (x = 0; x < TILE; x++, to += bytes, line_u += right_u, line_v += right_v) {
            int64_t u = line_u, v = line_v;
            int ix, iy, fx, fy;
            const u8 *a, *b, *c, *d;
            if (!whole_) {
                double fu = m[0] * (x + 0.5) + px, fv = m[3] * (x + 0.5) + py;
                const double by = m[6] * (x + 0.5) + pw;
                if (by < 1e-9) { memset(to, 0, bytes); continue; }              /* (beyond the horizon) */
                fu /= by, fv /= by;
                if (!(fu > -1e6 && fu < 1e6 && fv > -1e6 && fv < 1e6)) { memset(to, 0, bytes); continue; }
                u = (int64_t)floor(fu * point), v = (int64_t)floor(fv * point);
            }
            if (!w->smooth) {
                a = texel(w, (int)(u >> 32), (int)(v >> 32));
                if (a) { memcpy(to, a, bytes); any |= bytes == 4 ? *(const u32 *)a != 0 : *a; } else memset(to, 0, bytes);
                continue;
            }
            u += ((int64_t)1 << 23) - ((int64_t)1 << 31), v += ((int64_t)1 << 23) - ((int64_t)1 << 31);       /* (half a texel, and rounded to 1/256) */
            ix = (int)(u >> 32), fx = (int)(u >> 24) & 255, iy = (int)(v >> 32), fy = (int)(v >> 24) & 255;
            a = texel(w, ix, iy);
            if (a && (ix & 255) < 255 && (iy & 255) < 255) b = a + bytes, c = a + TILE * bytes, d = c + bytes;
            else {
                b = texel(w, ix + 1, iy), c = texel(w, ix, iy + 1), d = texel(w, ix + 1, iy + 1);
                if (!a && !b && !c && !d) { memset(to, 0, bytes); continue; }
                if (!a) a = nothing;
                if (!b) b = nothing;
                if (!c) c = nothing;
                if (!d) d = nothing;
            }
            if (bytes == 1) {
                const int sum = (a[0] * (256 - fx) + b[0] * fx) * (256 - fy) + (c[0] * (256 - fx) + d[0] * fx) * fy;
                to[0] = (u8)((sum + 32768) >> 16), any |= to[0];
            } else {
                const __m128i up = _mm_cvtepu8_epi16(_mm_unpacklo_epi32(_mm_cvtsi32_si128(*(const int *)a), _mm_cvtsi32_si128(*(const int *)b)));
                const __m128i low = _mm_cvtepu8_epi16(_mm_unpacklo_epi32(_mm_cvtsi32_si128(*(const int *)c), _mm_cvtsi32_si128(*(const int *)d)));
                __m128i rows = _mm_add_epi16(_mm_mullo_epi16(up, _mm_set1_epi16((short)(256 - fy))), _mm_mullo_epi16(low, _mm_set1_epi16((short)fy)));
                rows = _mm_srli_epi16(rows, 1);         /* (15 bits, so that they are not taken for negative) */
                rows = _mm_madd_epi16(_mm_unpacklo_epi16(rows, _mm_srli_si128(rows, 8)), _mm_set1_epi32((256 - fx) | fx << 16));
                rows = _mm_srli_epi32(_mm_add_epi32(rows, _mm_set1_epi32(1 << 14)), 15);
                rows = _mm_packs_epi32(rows, rows);
                *(int *)to = _mm_cvtsi128_si32(_mm_packus_epi16(rows, rows)), any |= *(int *)to != 0;
            }
        }
    }
    w->state = !any;
}

API int fast_warp(Warp *jobs, int count) { return spread(warp, jobs, count); }

/* ------------------------------------------------------------------------------------------------- on the screen */
typedef struct {
    const u8 *view;                         /* what is seen: texels of one size */
    u8 *screen;
    int64_t view_stride, screen_stride;
    int32_t view_w, view_h, left, top, right, bottom;           /* the part of the screen that is drawn */
    double x, y, step, step_down;           /* where in the view the left upper corner of the screen's first pixel is; view texels a pixel */
    double box_left, box_top, box_right, box_bottom;            /* where the picture is on the screen */
    double check;                           /* the side of a square of the checkerboard; 0: there is none */
    u32 light, dark, backdrop;
    int32_t smooth, ground, picture;        /* ground: draw what is under it; picture: draw it */
    int32_t difference, part, unused;       /* difference: that blend mode; part: its opacity (255: all of it) */
} Show;

typedef struct { int first, count; int16_t weight[14]; } Taken;

typedef struct {
    Show *show;
    Taken *across, *down;
    int from, to;                           /* the columns with something of the picture */
} Shown;

/* which texels a pixel shows, and how much of each (256 together) */
static void taken(Taken *out, double at, double step, int size, int smooth) {
    double low = at, high = at + step, sum = 0;
    int i, left = 256, big = 0;
    if (!smooth) {
        i = (int)floor(at + step * 0.5);
        out->first = i < 0 ? 0 : i >= size ? size - 1 : i, out->count = 1, out->weight[0] = 256;
        return;
    }
    if (step < 1) low = at + step * 0.5 - 0.5, high = low + 1;          /* (larger than it is: between two texels) */
    if (low < 0) low = 0;
    if (high > size) high = size;
    if (high - low < 1e-6) {
        i = (int)floor(at + step * 0.5);
        out->first = i < 0 ? 0 : i >= size ? size - 1 : i, out->count = 1, out->weight[0] = 256;
        return;
    }
    out->first = (int)floor(low), out->count = (int)ceil(high) - out->first;
    if (out->count > 14) out->count = 14;
    sum = high - low;
    for (i = 0; i < out->count; i++) {
        double a = out->first + i, part = (high < a + 1 ? high : a + 1) - (low > a ? low : a);
        int w = (int)floor(part / sum * 256 + 0.5);
        out->weight[i] = (int16_t)w, left -= w;
        if (w > out->weight[big]) big = i;
    }
    out->weight[big] = (int16_t)(out->weight[big] + left);
}

static __forceinline u32 part_of(u32 c, u32 by) {       /* a colour, that much of it */
    u32 rb = (c & 0xFF00FF) * by, ag = (c >> 8 & 0xFF00FF) * by;
    rb = (rb + (rb >> 8 & 0xFF00FF) + 0x800080) >> 8 & 0xFF00FF, ag = (ag + (ag >> 8 & 0xFF00FF) + 0x800080) & 0xFF00FF00;
    return rb | ag;
}

static __forceinline u32 on_screen(u32 d, u32 c, int difference, int part) {
    if (difference) {
        const int sa = (int)(c >> 24);
        u32 out = 0xFF000000u;
        int i;
        for (i = 0; i < 24; i += 8) {
            const int s = (int)(c >> i & 255), b = (int)(d >> i & 255), low = s * 255 < b * sa ? s * 255 : b * sa;
            int v = s + b - div255(2 * low);
            if (part < 255) v = div255(v * part + b * (255 - part));
            out |= (u32)v << i;
        }
        return out;
    }
    if (part < 255) c = part_of(c, (u32)part);
    return 0xFF000000u | (c + (part_of(d, 255 - (c >> 24)) & 0xFFFFFF));
}

#define BLOCK 24

static void show_rows(void *what, int number, Room *room) {
    const Shown *all = (const Shown *)what;
    const Show *s = all->show;
    int y = s->top + number * BLOCK, x, end = y + BLOCK < s->bottom ? y + BLOCK : s->bottom;
    for (; y < end; y++) {
        u32 *to = (u32 *)(s->screen + y * s->screen_stride);
        const int inside = y + 0.5 >= s->box_top && y + 0.5 < s->box_bottom;
        if (s->ground) {
            const int row = s->check > 0 ? (int)floor((y + 0.5 - s->box_top) / s->check) : 0;
            if (!inside || all->from >= all->to) for (x = s->left; x < s->right; x++) to[x] = s->backdrop;
            else {
                for (x = s->left; x < all->from; x++) to[x] = s->backdrop;
                for (x = all->to; x < s->right; x++) to[x] = s->backdrop;
                if (s->check <= 0) for (x = all->from; x < all->to; x++) to[x] = s->dark;
                else for (x = all->from; x < all->to;) {
                    const int column = (int)floor((x + 0.5 - s->box_left) / s->check);
                    const u32 color = (row + column) & 1 ? s->dark : s->light;
                    int stop = (int)ceil(s->box_left + (column + 1) * s->check - 0.5);
                    if (stop <= x) stop = x + 1;
                    if (stop > all->to) stop = all->to;
                    while (x < stop) to[x++] = color;
                }
            }
        }
        if (!s->picture || !inside || all->from >= all->to) continue;
        {
            const Taken *down = all->down + (y - s->top), *across = all->across - s->left;
            const int one = down->count == 1, plain = !s->difference && s->part == 255;
            const int low = across[all->from].first, high = across[all->to - 1].first + across[all->to - 1].count;
            const u8 *row = s->view + down->first * s->view_stride;
            u16 *line = room->line;
            int k;
            if (one && !s->smooth) {
                for (x = all->from; x < all->to; x++) {
                    const u32 c = ((const u32 *)row)[across[x].first], a = c >> 24;
                    if (a == 255 && plain) to[x] = c;
                    else if (c) to[x] = on_screen(to[x], c, s->difference, s->part);
                }
                continue;
            }
            /* first the rows together, then the columns (15 bits for every colour) */
            for (x = low; x < high; x += 4) {
                __m256i sum = _mm256_setzero_si256();
                for (k = 0; k < down->count; k++)
                    sum = ADD(sum, MUL(_mm256_cvtepu8_epi16(_mm_loadu_si128((const __m128i *)(row + k * s->view_stride + x * 4))), SAME(down->weight[k])));
                STORE(line + (x - low) * 4, _mm256_srli_epi16(sum, 1));
            }
            for (x = all->from; x < all->to; x++) {
                const Taken *t = across + x;
                const u16 *p = line + (t->first - low) * 4;
                __m128i sum = _mm_set1_epi32(1 << 14), c;
                u32 made;
                for (k = 0; k + 1 < t->count; k += 2, p += 8) {
                    const __m128i two = _mm_loadu_si128((const __m128i *)p);
                    sum = _mm_add_epi32(sum, _mm_madd_epi16(_mm_unpacklo_epi16(two, _mm_srli_si128(two, 8)), _mm_set1_epi32((u16)t->weight[k] | t->weight[k + 1] << 16)));
                }
                if (k < t->count) sum = _mm_add_epi32(sum, _mm_madd_epi16(_mm_cvtepu16_epi32(_mm_loadl_epi64((const __m128i *)p)), _mm_set1_epi32(t->weight[k])));
                c = _mm_srli_epi32(sum, 15);
                c = _mm_packus_epi16(_mm_packs_epi32(c, c), c);
                made = (u32)_mm_cvtsi128_si32(c);
                if (made >> 24 == 255 && plain) to[x] = made;
                else if (made) to[x] = on_screen(to[x], made, s->difference, s->part);
            }
        }
    }
}

API int fast_show(Show *show) {
    const int w = show->right - show->left, h = show->bottom - show->top;
    Shown all;
    int i, done;
    if (w <= 0 || h <= 0) return 1;
    if (show->view_w > 16384) return 0;
    all.show = show, all.across = (Taken *)malloc(sizeof(Taken) * (size_t)(w + h)), all.down = all.across + w;
    if (!all.across) return 0;
    for (i = 0; i < w; i++) taken(all.across + i, show->x + (show->left + i) * show->step, show->step, show->view_w, show->smooth);
    for (i = 0; i < h; i++) taken(all.down + i, show->y + (show->top + i) * show->step_down, show->step_down, show->view_h, show->smooth);
    all.from = (int)ceil(show->box_left - 0.5), all.to = (int)ceil(show->box_right - 0.5);
    if (all.from < show->left) all.from = show->left;
    if (all.to > show->right) all.to = show->right;
    if (all.to < all.from) all.to = all.from;
    done = spread(show_rows, &all, (h + BLOCK - 1) / BLOCK);
    free(all.across);
    return done;
}

void blocks_start(void);                 /* (blocks.c) */

API int fast_version(void) {
    int i;
    for (i = 0; i < 256; i++) roots[i] = (int)sqrt((double)(i * 255));
    blocks_start();
    return 5;
}
