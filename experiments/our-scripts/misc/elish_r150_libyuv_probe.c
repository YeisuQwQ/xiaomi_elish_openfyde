#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "libyuv/compare.h"
#include "libyuv/convert.h"
#include "libyuv/cpu_id.h"

enum { w = 128, h = 32, n = w * h, output = n * 3 / 2 };

static int convert(const uint8_t *argb, uint8_t *dst) {
    return ARGBToI420(argb, w * 4, dst, w, dst + n, w / 2, dst + n + n / 4, w / 2, w, h);
}

int main(void) {
    uint8_t a[n], b[n], argb[n * 4], scalar[output], dispatched[output];
    for (size_t i = 0; i < n; ++i) {
        a[i] = (uint8_t)(i * 37u + i / 11u);
        b[i] = (uint8_t)(i * 53u + i / 7u);
    }
    for (size_t i = 0; i < sizeof(argb); ++i) argb[i] = (uint8_t)(i * 23u + i / 17u);
    MaskCpuFlags(kCpuInitialized);
    uint64_t hamming = ComputeHammingDistance(a, b, n);
    uint64_t squared = ComputeSumSquareError(a, b, n);
    if (convert(argb, scalar) != 0 || !hamming || !squared) return 1;
    int actual = InitCpuFlags();
    if (!(actual & kCpuHasNEON) || convert(argb, dispatched) != 0) return 2;
    if (ComputeHammingDistance(a, b, n) != hamming || ComputeSumSquareError(a, b, n) != squared ||
        memcmp(scalar, dispatched, output) != 0) return 3;
    printf("libyuv PASS: dotprod=%d i8mm=%d sve2=%d; images and comparison match scalar output\n",
           !!(actual & kCpuHasNeonDotProd), !!(actual & kCpuHasNeonI8MM), !!(actual & kCpuHasSVE2));
    return 0;
}
