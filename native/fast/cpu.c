/* Can this processor do what fast.c needs? (Compiled without AVX2, see there.) */
#include "system.h"
#ifdef _WIN32
#include <intrin.h>
#include <immintrin.h>
static void ask(int *is, int leaf) { __cpuidex(is, leaf, 0); }
static uint64_t kept_registers(void) { return _xgetbv(0); }
#else
#include <cpuid.h>
static void ask(int *is, int leaf) { __cpuid_count(leaf, 0, is[0], is[1], is[2], is[3]); }
static uint64_t kept_registers(void) {
    uint32_t low, high;
    __asm__("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
    return (uint64_t)high << 32 | low;
}
#endif

API int fast_usable(void) {
    int is[4];
    ask(is, 0);
    if (is[0] < 7) return 0;
    ask(is, 1);
    if (!(is[2] & 1 << 27) || !(is[2] & 1 << 28) || (kept_registers() & 6) != 6) return 0;      /* (the system keeps the wide registers) */
    ask(is, 7);
    return is[1] >> 5 & 1;
}
