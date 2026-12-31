/* What fast.c (8 bits a channel) and wide.c (16 bits) have in common. */
#ifndef BSS_SHARED
#define BSS_SHARED

#include <immintrin.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#include <windows.h>
#undef DIFFERENCE
#define API __declspec(dllexport)
#else
#error "Only made for Windows so far."
#endif

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

#define TILE 256
#define ROWS 16                         /* so many rows are taken through all layers at once: they stay in the processor's cache */
#define COUNT (TILE * ROWS)
#define DEPTH 12                        /* groups in groups */

/* ------------------------------------------------------------------------------------------------- threads */
typedef struct {
    u8 stack[DEPTH + 1][COUNT * 4];
    u8 a[COUNT * 4], b[COUNT * 4], c[COUNT * 4], light[COUNT];
    u16 line[4 * 16384 + 64];
} Room;

typedef void (*Work)(void *what, int number, Room *room);

/* work(what, 0 .. count - 1, ...) on all threads. While another caller has them, this one does it alone. */
int spread(Work work, void *what, int count);

/* blend modes */
enum { OVER, DARKEN, MULTIPLY, BURN, LIGHTEN, SCREEN, DODGE, PLUS, OVERLAY, SOFT, HARD, DIFFERENCE, EXCLUSION, ERASE, /* those of Qt */
       BY_TABLE = 32, HUE, SATURATION, COLOR, LUMINOSITY, DARKER, LIGHTER };

/* the steps for a tile */
enum { PUSH = 1, POP, LAYER, WEIGH, MARK, BETWEEN, TABLE, COLORS };
enum { KEEP = 1, BYTES = 2, ONE_COLOR = 4 };

typedef struct {
    int32_t code, mode, opacity, flags;     /* opacity: 0 to 256 */
    const u8 *src, *mask, *table;
    int32_t value;                          /* how much is shown, without a mask; with one: how light it is where nothing is on it */
    float amount;
    u32 color;
    int32_t unused;
} Op;

#endif
