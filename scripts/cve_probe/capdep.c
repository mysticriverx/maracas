/* Probe for the M1 spec: does LZ4_decompress_safe's accept/reject depend on dstCapacity beyond "the output fits",
 * and what does it do with offset 0? Prints one line per (case, capacity). Run by scripts/capdep_probe.sh.
 *
 * Case A (doc rule 2 and 3 broken, input roomy): token 0xE0 + 14 literals, offset 8, match length 4,
 *   then token 0x20 + 2 literals. Output 20 bytes. Reading lz4.c v1.11.1: the safe loop's shortcut
 *   (op <= oend-32, lz4.c:2432) skips the end-of-block checks, so the prediction is reject below 32, accept from 32.
 * Case B (offset 0, otherwise conforming): token 0x40 "abcd", offset 0, match length 4, then token 0x80 + 8 literals.
 *   Output 16 bytes if accepted. The doc calls offset 0 invalid; lz4.c:2168 zero-fills.
 * Case C (conforming control): token 0x40 "abcd", offset 4, match length 4, then token 0x80 + 8 literals.
 *   Output 16 bytes. Expected: accept iff capacity >= 16. */
#include <stdio.h>
#include <string.h>
#include "lz4.h"

static void run(const char *name, const unsigned char *blk, int n, const int *caps, int ncaps) {
  for (int i = 0; i < ncaps; i++) {
    unsigned char dst[512];
    memset(dst, 0xAA, sizeof dst);  /* so stale bytes would show as aa */
    int r = LZ4_decompress_safe((const char *)blk, (char *)dst, n, caps[i]);
    printf("%s cap=%d ret=%d", name, caps[i], r);
    if (r > 0) { printf(" out="); for (int j = 0; j < r; j++) printf("%02x", dst[j]); }
    printf("\n");
  }
}

int main(void) {
  unsigned char a[64]; int na = 0;
  a[na++] = 0xE0; for (int i = 0; i < 14; i++) a[na++] = (unsigned char)('a' + i);
  a[na++] = 8; a[na++] = 0; a[na++] = 0x20; a[na++] = 'x'; a[na++] = 'y';
  int capsA[] = {19, 20, 21, 25, 26, 30, 31, 32, 33, 40, 63, 64, 65, 100, 400};
  run("A", a, na, capsA, sizeof capsA / sizeof *capsA);

  unsigned char b[64]; int nb = 0;
  b[nb++] = 0x40; memcpy(b + nb, "abcd", 4); nb += 4; b[nb++] = 0; b[nb++] = 0;
  b[nb++] = 0x80; memcpy(b + nb, "STUVWXYZ", 8); nb += 8;
  int capsB[] = {15, 16, 17, 31, 32, 48, 63, 64, 65, 80, 100, 400};
  run("B", b, nb, capsB, sizeof capsB / sizeof *capsB);

  unsigned char c[64]; memcpy(c, b, nb); c[5] = 4;
  run("C", c, nb, capsB, sizeof capsB / sizeof *capsB);
  return 0;
}
