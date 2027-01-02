/* The same work as in fast.c for pictures with 16 bits a channel. Part of fast64.dll; core/skin_maker/fast/wide.py calls it.

   Texels are premultiplied BGRA, four numbers of 16 bits each (0 to 65535). In between they are floats from 0 to 1, two texels in
   a register, so nothing is rounded before it is stored. "Fine" texels, as the filters have them, are floats from 0 to 255. */
#include "shared.h"

#define BAND (COUNT / 2)                /* texels that are taken through all layers at once: as many bytes as in fast.c */
#define FULL 65535.0f

/* the modes that fast.c looks up in a table */
enum { LINEAR_BURN = 64, VIVID, LINEAR_LIGHT, PIN, HARD_MIX, SUBTRACT, DIVIDE, GRAIN_EXTRACT, GRAIN_MERGE, REFLECT, GLOW, NEGATION, XOR };

typedef __m256 V;

#define F(v) _mm256_set1_ps(v)
#define ADD(a, b) _mm256_add_ps(a, b)
#define SUB(a, b) _mm256_sub_ps(a, b)
#define MUL(a, b) _mm256_mul_ps(a, b)
#define DIV(a, b) _mm256_div_ps(a, b)
#define LEAST(a, b) _mm256_min_ps(a, b)
#define MOST(a, b) _mm256_max_ps(a, b)
#define PICK(no, yes, when) _mm256_blendv_ps(no, yes, when)
#define BELOW(a, b) _mm256_cmp_ps(a, b, _CMP_LT_OQ)
#define UPTO(a, b) _mm256_cmp_ps(a, b, _CMP_LE_OQ)
#define ALPHA(v) _mm256_shuffle_ps(v, v, 0xFF)
#define WITH_ALPHA(c, a) _mm256_blend_ps(c, a, 0x88)

static __forceinline V load(const u16 *p) {             /* two texels, 0 to 1 */
    return MUL(_mm256_cvtepi32_ps(_mm256_cvtepu16_epi32(_mm_loadu_si128((const __m128i *)p))), F(1.0f / FULL));
}

static __forceinline void store(u16 *p, V v) {
    __m256i whole = _mm256_cvtps_epi32(MUL(v, F(FULL)));
    whole = _mm256_permute4x64_epi64(_mm256_packus_epi32(whole, whole), 0x08);
    _mm_storeu_si128((__m128i *)p, _mm256_castsi256_si128(whole));
}

static __forceinline V two(const u16 *light) {          /* two numbers, each for all of a texel */
    const float a = light[0] * (1.0f / FULL), b = light[1] * (1.0f / FULL);
    return _mm256_setr_ps(a, a, a, a, b, b, b, b);
}

static __forceinline V clipped(V v) { return LEAST(MOST(v, _mm256_setzero_ps()), F(1)); }

/* the colours as if they covered everything (the alpha means nothing) */
static __forceinline V plain(V v) { return DIV(v, MOST(ALPHA(v), F(1e-6f))); }

/* ------------------------------------------------------------------------------------------------- blend modes */
static __forceinline V luma(V v) {                      /* the same number in all of a texel */
    V x = MUL(v, _mm256_setr_ps(0.11f, 0.59f, 0.3f, 0, 0.11f, 0.59f, 0.3f, 0));
    x = ADD(x, _mm256_permute_ps(x, 0xB1));
    return ADD(x, _mm256_permute_ps(x, 0x4E));
}

static __forceinline V low_of(V v) {
    return LEAST(LEAST(_mm256_permute_ps(v, 0x00), _mm256_permute_ps(v, 0x55)), _mm256_permute_ps(v, 0xAA));
}

static __forceinline V high_of(V v) {
    return MOST(MOST(_mm256_permute_ps(v, 0x00), _mm256_permute_ps(v, 0x55)), _mm256_permute_ps(v, 0xAA));
}

static __forceinline V saturated(V p, V like) {
    const V low = low_of(p);
    return MUL(SUB(p, low), DIV(SUB(high_of(like), low_of(like)), MOST(SUB(high_of(p), low), F(4e-7f))));
}

static __forceinline V lit(V p, V light) {
    const V tiny = F(4e-7f);
    V more = SUB(light, luma(p)), by;
    by = LEAST(DIV(light, MOST(SUB(SUB(light, low_of(p)), more), tiny)), DIV(SUB(F(1), light), MOST(SUB(ADD(high_of(p), more), light), tiny)));
    by = LEAST(by, F(1));
    return ADD(MUL(ADD(p, SUB(more, light)), by), light);
}

static __forceinline V burnt(V b, V s) { return SUB(F(1), LEAST(F(1), DIV(SUB(F(1), b), MOST(s, F(1e-6f))))); }
static __forceinline V dodged(V b, V s) { return LEAST(F(1), DIV(b, MOST(SUB(F(1), s), F(1e-6f)))); }

/* the colour a mode makes of two that both cover everything (blend.py has them in words) */
static __forceinline V made_of(int mode, V b, V s) {
    const V one = F(1), half = F(0.5f), twice = ADD(s, s);
    switch (mode) {
    case LINEAR_BURN: return SUB(ADD(b, s), one);
    case VIVID: {
        V v = PICK(dodged(b, SUB(twice, one)), burnt(b, twice), UPTO(s, half));
        return PICK(PICK(v, _mm256_setzero_ps(), UPTO(s, _mm256_setzero_ps())), one, UPTO(one, s));
    }
    case LINEAR_LIGHT: return SUB(ADD(b, twice), one);
    case PIN: return PICK(MOST(b, SUB(twice, one)), LEAST(b, twice), UPTO(s, half));
    case HARD_MIX: return _mm256_and_ps(one, BELOW(PICK(F(1.0001f), F(0.9999f), BELOW(half, b)), ADD(b, s)));
    case SUBTRACT: return SUB(b, s);
    case DIVIDE: return DIV(b, MOST(s, F(1e-6f)));
    case GRAIN_EXTRACT: return ADD(SUB(b, s), F(128.0f / 255.0f));
    case GRAIN_MERGE: return SUB(ADD(b, s), F(128.0f / 255.0f));
    case REFLECT: return DIV(MUL(b, b), MOST(SUB(one, s), F(1e-6f)));
    case GLOW: return DIV(MUL(s, s), MOST(SUB(one, b), F(1e-6f)));
    case NEGATION: return SUB(one, _mm256_andnot_ps(F(-0.0f), SUB(SUB(one, b), s)));
    case XOR: {
        const __m256i x = _mm256_cvtps_epi32(MUL(b, F(FULL))), y = _mm256_cvtps_epi32(MUL(s, F(FULL)));
        return MUL(_mm256_cvtepi32_ps(_mm256_xor_si256(x, y)), F(1.0f / FULL));
    }
    case HUE: return lit(saturated(s, b), luma(b));
    case SATURATION: return lit(saturated(b, s), luma(b));
    case COLOR: return lit(s, luma(b));
    case LUMINOSITY: return lit(b, luma(s));
    case DARKER: return PICK(s, b, BELOW(luma(b), luma(s)));
    default: return PICK(b, s, BELOW(luma(b), luma(s)));                /* LIGHTER */
    }
}

/* what comes out where ``s`` lies on ``d`` */
static __forceinline V on(int mode, V d, V s) {
    const V one = F(1), da = ALPHA(d), sa = ALPHA(s);
    const V rest = ADD(MUL(s, SUB(one, da)), MUL(d, SUB(one, sa))), alpha = SUB(ADD(sa, da), MUL(sa, da));
    V out;
    switch (mode) {
    case OVER: return ADD(s, MUL(d, SUB(one, sa)));
    case PLUS: return LEAST(one, ADD(s, d));
    case ERASE: return MUL(d, SUB(one, sa));
    case DARKEN: out = ADD(LEAST(MUL(s, da), MUL(d, sa)), rest); break;
    case LIGHTEN: out = ADD(MOST(MUL(s, da), MUL(d, sa)), rest); break;
    case MULTIPLY: out = ADD(MUL(s, d), rest); break;
    case SCREEN: out = SUB(ADD(s, d), MUL(s, d)); break;
    case OVERLAY: case HARD: {
        const V dark = MUL(ADD(s, s), d), bright = SUB(MUL(sa, da), MUL(MUL(F(2), SUB(da, d)), SUB(sa, s)));
        out = ADD(PICK(bright, dark, mode == OVERLAY ? BELOW(ADD(d, d), da) : BELOW(ADD(s, s), sa)), rest);
        break;
    }
    case DIFFERENCE: out = SUB(ADD(s, d), MUL(F(2), LEAST(MUL(s, da), MUL(d, sa)))); break;
    case EXCLUSION: out = SUB(ADD(s, d), MUL(F(2), MUL(s, d))); break;
    case BURN: {
        const V both = ADD(MUL(s, da), MUL(d, sa)), all = MUL(sa, da);
        V v = DIV(MUL(sa, SUB(both, all)), MOST(s, F(1e-9f)));
        v = PICK(v, MUL(d, sa), UPTO(s, _mm256_setzero_ps()));
        out = ADD(PICK(v, _mm256_setzero_ps(), BELOW(both, SUB(all, F(1e-7f)))), rest);
        out = LEAST(out, alpha);
        break;
    }
    case DODGE: {
        const V both = ADD(MUL(s, da), MUL(d, sa)), all = MUL(sa, da);
        V v = DIV(MUL(d, sa), MOST(SUB(one, DIV(s, MOST(sa, F(1e-9f)))), F(1e-9f)));
        v = PICK(v, _mm256_setzero_ps(), UPTO(sa, s));
        out = ADD(PICK(v, all, BELOW(ADD(all, F(1e-7f)), both)), rest);
        out = LEAST(out, alpha);
        break;
    }
    case SOFT: {
        const V twice = ADD(s, s), of = DIV(d, MOST(da, F(1e-9f))), more = MUL(da, SUB(twice, sa));
        const V dark = MUL(d, ADD(sa, MUL(SUB(twice, sa), SUB(one, of))));
        const V steep = MUL(ADD(MUL(SUB(MUL(F(16), of), F(12)), of), F(3)), of), flat = SUB(_mm256_sqrt_ps(of), of);
        const V bright = ADD(MUL(d, sa), MUL(more, PICK(flat, steep, UPTO(MUL(F(4), d), da))));
        out = ADD(PICK(bright, dark, BELOW(twice, sa)), rest);
        break;
    }
    default:
        out = ADD(MUL(MUL(sa, da), clipped(made_of(mode, plain(d), plain(s)))), rest);
    }
    return WITH_ALPHA(out, alpha);
}

/* ``keep``: only where something is already. ``part``: the opacity, 0 to 1. ``n`` is even. */
static __forceinline void blend_as(int mode, u16 *dst, const u16 *src, int n, float part, int keep) {
    const V by = F(part);
    int i;
    for (i = 0; i < n; i += 2, dst += 4 * 2, src += 4 * 2) {
        const __m128i raw = _mm_loadu_si128((const __m128i *)src);
        V d, s, out;
        if (_mm_testz_si128(raw, raw)) continue;
        d = load(dst), s = load(src);
        if (keep) {
            const V da = ALPHA(d);
            if (mode == OVER) {
                s = MUL(s, by);
                out = ADD(MUL(s, da), MUL(d, SUB(F(1), ALPHA(s))));
            } else {                                    /* (what is there counts as full colours) */
                const V whole = WITH_ALPHA(plain(d), F(1));
                out = on(mode, whole, s);
                out = MUL(ADD(whole, MUL(SUB(out, whole), by)), da);
            }
            store(dst, WITH_ALPHA(out, da));
            continue;
        }
        if (mode == OVER || mode == ERASE) out = on(mode, d, MUL(s, by));
        else {
            out = on(mode, d, s);
            if (part < 1) out = ADD(d, MUL(SUB(out, d), by));
        }
        store(dst, out);
    }
}

static void blend(u16 *dst, const u16 *src, int n, int mode, float part, int keep) {
    if (part <= 0) return;
#define ONE(m) case m: blend_as(m, dst, src, n, part, keep); break;
    switch (mode) {
    ONE(OVER) ONE(DARKEN) ONE(MULTIPLY) ONE(BURN) ONE(LIGHTEN) ONE(SCREEN) ONE(DODGE) ONE(PLUS) ONE(OVERLAY) ONE(SOFT) ONE(HARD)
    ONE(DIFFERENCE) ONE(EXCLUSION) ONE(ERASE) ONE(HUE) ONE(SATURATION) ONE(COLOR) ONE(LUMINOSITY) ONE(DARKER) ONE(LIGHTER)
    ONE(LINEAR_BURN) ONE(VIVID) ONE(LINEAR_LIGHT) ONE(PIN) ONE(HARD_MIX) ONE(SUBTRACT) ONE(DIVIDE) ONE(GRAIN_EXTRACT) ONE(GRAIN_MERGE)
    ONE(REFLECT) ONE(GLOW) ONE(NEGATION) ONE(XOR)
    }
#undef ONE
}

/* a picture on another, on the thread that calls it; the strides count bytes */
API void wide_blend(u8 *dst, int64_t dst_stride, const u8 *src, int64_t src_stride, int w, int h, int mode, float part, int keep) {
    const int even = w & ~1;
    int y;
    for (y = 0; y < h; y++, dst += dst_stride, src += src_stride) {
        blend((u16 *)dst, (const u16 *)src, even, mode, part, keep);
        if (even < w) {
            u16 a[8] = {0}, b[8] = {0};
            memcpy(a, dst + even * 8, 8), memcpy(b, src + even * 8, 8);
            blend(a, b, 2, mode, part, keep);
            memcpy(dst + even * 8, a, 8);
        }
    }
}

/* ------------------------------------------------------------------------------------------------- masks */
/* as much of the texels as the light says (NULL: ``value``, 0 to 1) */
static void weigh(u16 *out, const u16 *in, const u16 *light, float value, int n) {
    const V by = F(value);
    int i;
    for (i = 0; i < n; i += 2) store(out + i * 4, MUL(load(in + i * 4), light ? two(light + i) : by));
}

/* the texels only where a mask is (its alpha, when it has four numbers a texel), or (``outside``) where it is not; the strides count bytes */
API void wide_masked(u8 *dst, int64_t dst_stride, const u8 *mask, int64_t mask_stride, int channels, int w, int h, float part, int outside) {
    int x, y;
    for (y = 0; y < h; y++, dst += dst_stride, mask += mask_stride) {
        u16 *to = (u16 *)dst;
        const u16 *m = (const u16 *)mask + channels - 1;
        for (x = 0; x < w; x++, to += 4, m += channels) {
            const float light = *m * (1.0f / FULL) * part, by = outside ? 1 - light : light + 1 - part;
            const __m128i raw = _mm_loadl_epi64((const __m128i *)to);
            const __m128i made = _mm_cvtps_epi32(_mm_mul_ps(_mm_cvtepi32_ps(_mm_cvtepu16_epi32(raw)), _mm_set1_ps(by)));
            _mm_storel_epi64((__m128i *)to, _mm_packus_epi32(made, made));
        }
    }
}

/* how light a mask is; ``outside``: where nothing is on it, 0 to 1 */
static void lights(u16 *out, const u16 *mask, float outside, int n) {
    int i;
    for (i = 0; i < n; i++, mask += 4) {
        const float v = (mask[0] * 29.0f + mask[1] * 150.0f + mask[2] * 77.0f) * (1.0f / 256.0f) + (FULL - mask[3]) * outside + 0.5f;
        out[i] = (u16)(v > FULL ? FULL : v);
    }
}

/* the light of an op's mask for a band; NULL: ``value`` everywhere */
static const u16 *shown(const Op *op, int from, u16 *room) {
    if (!op->mask) return NULL;
    if (op->flags & BYTES) return (const u16 *)op->mask + from;
    lights(room, (const u16 *)op->mask + from * 4, op->value / FULL, BAND);
    return room;
}

/* ------------------------------------------------------------------------------------------------- the layers of a tile */
typedef struct {
    u16 *out;
    const u16 *under;
    const Op *ops;                          /* (``amount`` is the opacity here, 0 to 1, and ``value`` goes to 65535) */
    int32_t count, state;                   /* state: 0 texels, 1 nothing, 2 one colour */
    uint64_t color;
} Job;

static void put_together(void *what, int number, Room *room) {
    Job *job = (Job *)what + number;
    u16 *stack[DEPTH + 1], *spare = (u16 *)room->a, *room_light = (u16 *)room->light;
    int from, i, there = 0;
    for (i = 0; i <= DEPTH; i++) stack[i] = (u16 *)room->stack[i];
    for (from = 0; from < TILE * TILE; from += BAND) {
        u16 *now = stack[0];
        int depth = 0, k, some[DEPTH + 1];              /* some: is there anything in it yet? */
        some[0] = job->under != NULL;
        if (some[0]) memcpy(now, job->under + from * 4, BAND * 8);
        for (k = 0; k < job->count; k++) {
            const Op *op = job->ops + k;
            const u16 *light, *src;
            const float value = op->value / FULL;
            switch (op->code) {
            case PUSH:
                now = stack[++depth], some[depth] = 0;
                break;
            case MARK:
                some[depth + 1] = some[depth];
                if (some[depth]) memcpy(stack[depth + 1], now, BAND * 8);
                now = stack[++depth];
                break;
            case POP:
                depth--;
                if (some[depth + 1] && (some[depth] || !(op->flags & KEEP))) {
                    if (!some[depth]) memset(stack[depth], 0, BAND * 8);
                    if (!some[depth] && op->amount >= 1) memcpy(stack[depth], now, BAND * 8);
                    else blend(stack[depth], now, BAND, op->mode, op->amount, op->flags & KEEP);
                    some[depth] = 1;
                }
                now = stack[depth];
                break;
            case WEIGH:
                if (!some[depth]) break;
                light = shown(op, from, room_light);
                if (!light && !op->value) some[depth] = 0;
                else if (light || value < 1) weigh(now, now, light, value, BAND);
                break;
            case LAYER:
                src = (const u16 *)op->src + from * 4;
                if (!some[depth] && op->flags & KEEP) break;
                light = shown(op, from, room_light);
                if (!light && !op->value) break;
                if (light || value < 1) weigh(spare, src, light, value, BAND), src = spare;
                if (!some[depth]) {
                    if (op->amount >= 1) { memcpy(now, src, BAND * 8), some[depth] = 1; break; }
                    memset(now, 0, BAND * 8), some[depth] = 1;
                }
                blend(now, src, BAND, op->mode, op->amount, op->flags & KEEP);
                break;
            case BETWEEN: {                             /* from what was there before the group to what is there now */
                u16 *old = stack[--depth];
                light = shown(op, from, room_light);
                if (some[depth] || some[depth + 1]) {
                    if (!some[depth]) memset(old, 0, BAND * 8);
                    if (!some[depth + 1]) memset(now, 0, BAND * 8);
                    for (i = 0; i < BAND; i += 2) {
                        const V a = load(old + i * 4), by = MUL(light ? two(light + i) : F(value), F(op->amount));
                        store(old + i * 4, ADD(a, MUL(SUB(load(now + i * 4), a), by)));
                    }
                    some[depth] = 1;
                }
                now = old;
                break;
            }
            case TABLE: {                               /* (65536 values for red, then green, then blue) */
                const u16 *r = (const u16 *)op->table, *g = r + 65536, *b = g + 65536;
                if (!some[depth] || !op->mask && !op->value) break;
                light = shown(op, from, room_light);
                for (i = 0; i < BAND * 4; i += 4) {
                    const u32 alpha = now[i + 3];
                    u16 *to = spare + i;
                    if (!alpha) { *(uint64_t *)to = 0; continue; }
                    if (alpha == 65535) to[0] = b[now[i]], to[1] = g[now[i + 1]], to[2] = r[now[i + 2]];
                    else {
                        const float by = FULL / alpha;
                        const int x = (int)(now[i] * by + 0.5f), y = (int)(now[i + 1] * by + 0.5f), z = (int)(now[i + 2] * by + 0.5f);
                        to[0] = b[x > 65535 ? 65535 : x], to[1] = g[y > 65535 ? 65535 : y], to[2] = r[z > 65535 ? 65535 : z];
                    }
                    to[3] = 65535;
                }
                if (light || value < 1) weigh(spare, spare, light, value, BAND);
                blend(now, spare, BAND, op->mode, op->amount, 1);
                break;
            }
            }
        }
        if (some[0]) memcpy(job->out + from * 4, now, BAND * 8), there = 1;
        else memset(job->out + from * 4, 0, BAND * 8);
    }
    job->state = there ? 0 : 1;
    if (there) {
        const uint64_t *p = (const uint64_t *)job->out, first = p[0];
        if (p[TILE * TILE - 1] == first && p[TILE * 128 + 128] == first) {
            for (i = 0; i < TILE * TILE; i++) if (p[i] != first) return;
            job->state = 2, job->color = first;
        }
    }
}

API int wide_layers(Job *jobs, int count) { return spread(put_together, jobs, count); }

/* ------------------------------------------------------------------------------------------------- half the size */
typedef struct {
    u16 *out;
    const u16 *part[4];                     /* upper left, upper right, lower left, lower right */
    uint64_t color[4], all;
    int32_t kind[4];                        /* 0 nothing, 1 one colour, 2 texels */
    int32_t channels, state;                /* channels: 4 or 1; state: 0 texels, 1 nothing, 2 one colour */
} Half;

static void halve(void *what, int number, Room *room) {
    Half *job = (Half *)what + number;
    const int n = job->channels;
    int i, x, y, c;
    (void)room;
    for (i = 0; i < 4; i++) {
        u16 *to = job->out + ((i >> 1) * 128 * TILE + (i & 1) * 128) * n;
        for (y = 0; y < 128; y++, to += TILE * n) {
            if (job->kind[i] == 0) memset(to, 0, 128 * n * 2);
            else if (job->kind[i] == 1) {
                if (n == 1) for (x = 0; x < 128; x++) to[x] = (u16)job->color[i];
                else for (x = 0; x < 128; x++) ((uint64_t *)to)[x] = job->color[i];
            } else {
                const u16 *up = job->part[i] + y * 2 * TILE * n, *down = up + TILE * n;
                if (n == 1) for (x = 0; x < 128; x++) to[x] = (u16)((up[2 * x] + up[2 * x + 1] + down[2 * x] + down[2 * x + 1] + 2u) >> 2);
                else for (x = 0; x < 128; x++)
                    for (c = 0; c < 4; c++) to[4 * x + c] = (u16)((up[8 * x + c] + up[8 * x + 4 + c] + down[8 * x + c] + down[8 * x + 4 + c] + 2u) >> 2);
            }
        }
    }
    job->state = 0;
    if (n == 1) {
        const u16 first = job->out[0];
        for (i = 0; i < TILE * TILE; i++) if (job->out[i] != first) return;
        job->state = first ? 2 : 1, job->all = first;
    } else {
        const uint64_t *p = (const uint64_t *)job->out, first = p[0];
        for (i = 0; i < TILE * TILE; i++) if (p[i] != first) return;
        job->state = first ? 2 : 1, job->all = first;
    }
}

API int wide_halve(Half *jobs, int count) { return spread(halve, jobs, count); }

/* ------------------------------------------------------------------------------------------------- the dabs of a brush */
typedef struct {
    const u8 *dab;                          /* its texel that lies on (x, y) */
    int64_t stride;                         /* bytes */
    int32_t x, y, w, h;                     /* where on the tile */
    float opacity;
    int32_t unused;
} Dab;

typedef struct {
    u16 *tile;
    const Dab *dabs;
    int32_t count, unused;
} Dabs;

static void put_dabs(void *what, int number, Room *room) {
    Dabs *job = (Dabs *)what + number;
    int k;
    (void)room;
    for (k = 0; k < job->count; k++) {
        const Dab *dab = job->dabs + k;
        if (dab->opacity > 0)
            wide_blend((u8 *)(job->tile + (dab->y * TILE + dab->x) * 4), TILE * 8, dab->dab, dab->stride, dab->w, dab->h, OVER, dab->opacity, 0);
    }
}

API int wide_dabs(Dabs *jobs, int count) { return spread(put_dabs, jobs, count); }

/* ------------------------------------------------------------------------------------------------- moved, turned and distorted */
typedef struct {
    u16 *out;                               /* a tile */
    const u16 *const *tiles;                /* those of the picture it is taken from, row by row; NULL: nothing */
    double m[9];                            /* from the middle of a texel of the tile to where that is in the picture: (x, y, 1) by its rows */
    int32_t across, down;                   /* so many tiles, */
    int32_t left, top;                      /* the first of them has this number */
    int32_t channels, smooth, state, unused;                    /* state: 0 texels, 1 nothing */
} Warp;

static __forceinline const u16 *texel(const Warp *w, int x, int y) {
    const int tx = (x >> 8) - w->left, ty = (y >> 8) - w->top;
    const u16 *tile = (unsigned)tx < (unsigned)w->across && (unsigned)ty < (unsigned)w->down ? w->tiles[ty * w->across + tx] : NULL;
    return tile ? tile + ((y & 255) * TILE + (x & 255)) * w->channels : NULL;
}

static __forceinline __m128 floats(const u16 *p) { return _mm_cvtepi32_ps(_mm_cvtepu16_epi32(_mm_loadl_epi64((const __m128i *)p))); }

static void warp(void *what, int number, Room *room) {
    static const u16 nothing[4] = {0, 0, 0, 0};
    Warp *w = (Warp *)what + number;
    const double *m = w->m;
    const int flat = m[6] == 0 && m[7] == 0 && m[8] == 1, n = w->channels;
    int x, y, any = 0;
    (void)room;
    for (y = 0; y < TILE; y++) {
        u16 *to = w->out + y * TILE * n;
        const double px = m[1] * (y + 0.5) + m[2], py = m[4] * (y + 0.5) + m[5], pw = m[7] * (y + 0.5) + m[8];
        for (x = 0; x < TILE; x++, to += n) {
            double u = m[0] * (x + 0.5) + px, v = m[3] * (x + 0.5) + py;
            const u16 *a, *b, *c, *d;
            float fx, fy;
            int ix, iy;
            memset(to, 0, n * 2);
            if (!flat) {
                const double by = m[6] * (x + 0.5) + pw;
                if (by < 1e-9) continue;                /* (beyond the horizon) */
                u /= by, v /= by;
            }
            if (!(u > -1e6 && u < 1e6 && v > -1e6 && v < 1e6)) continue;
            if (!w->smooth) {
                a = texel(w, (int)floor(u + 1e-9), (int)floor(v + 1e-9));
                if (a) { memcpy(to, a, n * 2); any |= n == 4 ? *(const uint64_t *)a != 0 : *a != 0; }
                continue;
            }
            /* (a millionth of a texel away from its middle is its middle: what is only moved stays as it is) */
            u = floor((u - 0.5) * 65536 + 0.5) / 65536, v = floor((v - 0.5) * 65536 + 0.5) / 65536;
            ix = (int)floor(u), iy = (int)floor(v), fx = (float)(u - ix), fy = (float)(v - iy);
            a = texel(w, ix, iy);
            if (a && (ix & 255) < 255 && (iy & 255) < 255) b = a + n, c = a + TILE * n, d = c + n;
            else {
                b = texel(w, ix + 1, iy), c = texel(w, ix, iy + 1), d = texel(w, ix + 1, iy + 1);
                if (!a && !b && !c && !d) continue;
                if (!a) a = nothing;
                if (!b) b = nothing;
                if (!c) c = nothing;
                if (!d) d = nothing;
            }
            if (n == 1) {
                const float up = a[0] + (b[0] - (float)a[0]) * fx, low = c[0] + (d[0] - (float)c[0]) * fx;
                to[0] = (u16)(up + (low - up) * fy + 0.5f), any |= to[0];
            } else {
                const __m128 way = _mm_set1_ps(fx), fa = floats(a), fc = floats(c);
                const __m128 up = _mm_add_ps(fa, _mm_mul_ps(_mm_sub_ps(floats(b), fa), way));
                const __m128 low = _mm_add_ps(fc, _mm_mul_ps(_mm_sub_ps(floats(d), fc), way));
                const __m128i made = _mm_cvtps_epi32(_mm_add_ps(up, _mm_mul_ps(_mm_sub_ps(low, up), _mm_set1_ps(fy))));
                _mm_storel_epi64((__m128i *)to, _mm_packus_epi32(made, made)), any |= *(const uint64_t *)to != 0;
            }
        }
    }
    w->state = !any;
}

API int wide_warp(Warp *jobs, int count) { return spread(warp, jobs, count); }

/* ------------------------------------------------------------------------------------------------- from one kind to another */
/* 8 bits for the screen (and back they are times 257) */
API void wide_bytes(u8 *out, const u16 *in, int64_t count) {
    const __m256i by = _mm256_set1_epi32(255), half = _mm256_set1_epi32(32895);
    int64_t i = 0;
    for (; i + 16 <= count; i += 16) {
        __m256i a = _mm256_cvtepu16_epi32(_mm_loadu_si128((const __m128i *)(in + i))), b = _mm256_cvtepu16_epi32(_mm_loadu_si128((const __m128i *)(in + i + 8)));
        a = _mm256_srli_epi32(_mm256_add_epi32(_mm256_mullo_epi32(a, by), half), 16), b = _mm256_srli_epi32(_mm256_add_epi32(_mm256_mullo_epi32(b, by), half), 16);
        a = _mm256_permute4x64_epi64(_mm256_packus_epi32(a, b), 0xD8);
        _mm_storeu_si128((__m128i *)(out + i), _mm_packus_epi16(_mm256_castsi256_si128(a), _mm256_extracti128_si256(a, 1)));
    }
    for (; i < count; i++) out[i] = (u8)((in[i] * 255u + 32895u) >> 16);
}

/* premultiplied BGRA of 16 bits -> straight RGBA, floats from 0 to 255; and back */
API void wide_straight(float *out, const u16 *in, int64_t count) {
    int64_t i;
    for (i = 0; i < count; i++, in += 4, out += 4) {
        const float a = in[3];
        if (in[3]) {
            const __m128 by = _mm_setr_ps(255.0f / a, 255.0f / a, 255.0f / a, 255.0f / FULL);
            _mm_storeu_ps(out, _mm_min_ps(_mm_mul_ps(_mm_shuffle_ps(floats(in), floats(in), 0xC6), by), _mm_set1_ps(255)));
        } else _mm_storeu_ps(out, _mm_setzero_ps());
    }
}

API void wide_premultiplied(u16 *out, const float *in, int64_t count) {
    const __m128 none = _mm_setzero_ps(), top = _mm_set1_ps(255);
    int64_t i;
    for (i = 0; i < count; i++, in += 4, out += 4) {
        const __m128 v = _mm_min_ps(_mm_max_ps(_mm_loadu_ps(in), none), top), a = _mm_shuffle_ps(v, v, 0xFF);
        __m128 made = _mm_mul_ps(v, _mm_blend_ps(_mm_mul_ps(a, _mm_set1_ps(257.0f / 255.0f)), _mm_set1_ps(257), 8));
        __m128i whole;
        made = _mm_shuffle_ps(made, made, 0xC6);
        whole = _mm_cvtps_epi32(made);
        _mm_storel_epi64((__m128i *)out, _mm_packus_epi32(whole, whole));
    }
}

/* ------------------------------------------------------------------------------------------------- for the filters: fine texels */
/* ``count`` places in a picture of ``width`` texels a row whose first one is at left, top (see fast_places) */
API void fine_places(float *out, const float *x, const float *y, int64_t count, const float *texels, int width, int left, int top, int smooth) {
    int64_t i;
    for (i = 0; i < count; i++, out += 4) {
        const float x0 = floorf(x[i]), y0 = floorf(y[i]);
        const float *p = texels + (((int64_t)y0 - top) * width + (int64_t)x0 - left) * 4;
        const __m128 a = _mm_loadu_ps(p);
        if (!smooth) _mm_storeu_ps(out, a);
        else {
            const __m128 fx = _mm_set1_ps(x[i] - x0), c = _mm_loadu_ps(p + (int64_t)width * 4);
            const __m128 up = _mm_add_ps(a, _mm_mul_ps(_mm_sub_ps(_mm_loadu_ps(p + 4), a), fx));
            const __m128 low = _mm_add_ps(c, _mm_mul_ps(_mm_sub_ps(_mm_loadu_ps(p + (int64_t)width * 4 + 4), c), fx));
            _mm_storeu_ps(out, _mm_add_ps(up, _mm_mul_ps(_mm_sub_ps(low, up), _mm_set1_ps(y[i] - y0))));
        }
    }
}

/* The mean of a window of 2 * radius + 1 texels (with parts of the two at its ends), along lines of 4 or 1 numbers a texel; the last
   texel goes on outside. ``step``: from one texel of a line to the next, in floats. */
static void box_line(float *to, const float *from, int n, int64_t step, int channels, double radius, double *sums) {
    const int whole = (int)radius;
    const double ww = 1.0 / (radius * 2 + 1), fw = (1 - (whole * 2 + 1) * ww) / 2;
    int i, c;
#define AT(k) from[((k) < 0 ? 0 : (k) >= n ? n - 1 : (k)) * step + c]
    for (c = 0; c < channels; c++) {
        double sum = 0;
        for (i = -whole; i <= whole; i++) sum += AT(i);
        sums[c] = sum;
    }
    for (i = 0; i < n; i++)
        for (c = 0; c < channels; c++) {
            to[i * channels + c] = (float)(sums[c] * ww + ((double)AT(i - whole - 1) + AT(i + whole + 1)) * fw);
            sums[c] += (double)AT(i + whole + 1) - AT(i - whole);
        }
#undef AT
}

/* ``passes`` such means one after the other, first along the rows and then the columns: 3 are nearly a Gaussian blur (as Pillow has it) */
API int fine_blur(float *texels, int width, int height, int channels, double radius, int passes) {
    const int longest = width > height ? width : height;
    float *a = malloc(sizeof(float) * (size_t)longest * channels), *b = malloc(sizeof(float) * (size_t)longest * channels);
    double sums[4];
    int way, line, pass, i, c;
    if (!a || !b) { free(a), free(b); return 0; }
    for (way = 0; way < 2; way++) {
        const int n = way ? height : width, lines = way ? width : height;
        const int64_t step = way ? (int64_t)width * channels : channels, next = way ? channels : (int64_t)width * channels;
        for (line = 0; line < lines; line++) {
            float *own = texels + line * next, *from = a, *to = b, *swap;
            for (i = 0; i < n; i++) for (c = 0; c < channels; c++) from[i * channels + c] = own[i * step + c];
            for (pass = 0; pass < passes; pass++) box_line(to, from, n, channels, channels, radius, sums), swap = from, from = to, to = swap;
            for (i = 0; i < n; i++) for (c = 0; c < channels; c++) own[i * step + c] = from[i * channels + c];
        }
    }
    free(a), free(b);
    return 1;
}
