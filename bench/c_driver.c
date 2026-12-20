/* C side of the benchmark: same interface and output as `fuzz/driver bench` (see fuzz/driver/src/main.rt).
 *   c_driver REPS CAP FILE..   times REPS LZ4_decompress_safe calls per block file in this process; prints `nanos n` per call.
 *   c_driver compress IN OUT   writes IN as one block, LZ4_compress_default. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "lz4.h"
static char *slurp(const char *p, long *n) {
  FILE *f = fopen(p, "rb"); if (!f) { perror(p); exit(2); }
  fseek(f, 0, SEEK_END); *n = ftell(f); fseek(f, 0, SEEK_SET);
  char *b = malloc(*n + 1); if (fread(b, 1, *n, f) != (size_t)*n) exit(2); fclose(f); return b;
}
int main(int argc, char **argv) {
  if (argc == 4 && !strcmp(argv[1], "compress")) {
    long n; char *in = slurp(argv[2], &n); int cap = LZ4_compressBound((int)n); char *out = malloc(cap);
    int r = LZ4_compress_default(in, out, (int)n, cap); if (r <= 0) return 3;
    FILE *f = fopen(argv[3], "wb"); fwrite(out, 1, r, f); fclose(f); return 0;
  }
  int reps = atoi(argv[1]); long cap = atol(argv[2]); char *dst = calloc(cap, 1);
  for (int a = 3; a < argc; a++) {
    long n; char *src = slurp(argv[a], &n);
    for (int i = 0; i < reps; i++) {
      struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
      int r = LZ4_decompress_safe(src, dst, (int)n, (int)cap);
      clock_gettime(CLOCK_MONOTONIC, &t1);
      printf("%lld %d\n", (long long)(t1.tv_sec - t0.tv_sec) * 1000000000LL + (t1.tv_nsec - t0.tv_nsec), r);
    }
    free(src);
  }
  return 0;
}
