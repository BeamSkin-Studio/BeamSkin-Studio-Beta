/* Can this processor do what fast.c needs? (Compiled without AVX2, see there.) */
#include <intrin.h>
#include <immintrin.h>

__declspec(dllexport) int fast_usable(void) {
    int is[4];
    __cpuid(is, 0);
    if (is[0] < 7) return 0;
    __cpuid(is, 1);
    if (!(is[2] & 1 << 27) || !(is[2] & 1 << 28) || (_xgetbv(0) & 6) != 6) return 0;       /* (the system keeps the wide registers) */
    __cpuidex(is, 7, 0);
    return is[1] >> 5 & 1;
}
