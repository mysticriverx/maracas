/* A wrong "driver" for fuzz/selftest.sh: C lz4 with the last output byte flipped (when n > 0).
 * The harness must report DIFFs against it; if it doesn't, its zero means nothing. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "lz4.h"
int main(int argc, char **argv) {
  FILE *f = fopen(argv[2], "rb"), *g = fopen(argv[3], "wb"); uint32_t h[2];
  static char src[1 << 24], dst[1 << 24];
  while (fread(h, 4, 2, f) == 2) {
    fread(src, 1, h[1], f);
    int r = LZ4_decompress_safe(src, dst, (int)h[1], (int)h[0]);
    uint32_t o[2] = { r >= 0, r >= 0 ? (uint32_t)r : 0 };
    if (r > 0) dst[r - 1] ^= 1;
    fwrite(o, 4, 2, g); if (r > 0) fwrite(dst, 1, r, g);
  }
  fclose(g); return 0;
}
