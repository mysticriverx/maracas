/* Line-oriented C lz4 helper for scripts/spec_vs_c.py. Built against a pinned lz4 (see that script).
 *   lz4tool compress LEVEL   stdin: one hex input per line ("-" = empty)  stdout: hex block
 *                            LEVEL 0 = LZ4_compress_default, else LZ4_compress_HC at that level
 *   lz4tool decode           stdin: "HEXBLOCK CAP"                         stdout: "RET HEXOUT" (HEXOUT "-" if RET <= 0)
 * Decoding uses LZ4_decompress_safe into a buffer of exactly CAP bytes on the heap (ASan sees any overrun). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lz4.h"
#include "lz4hc.h"

static int unhex(const char *s, unsigned char *out) {
  if (s[0] == '-' && s[1] == 0) return 0;
  int n = 0;
  for (; s[0] && s[1]; s += 2) { unsigned v; sscanf(s, "%2x", &v); out[n++] = (unsigned char)v; }
  return n;
}
static void hex(const unsigned char *p, int n) {
  if (n <= 0) { fputs("-", stdout); return; }
  for (int i = 0; i < n; i++) printf("%02x", p[i]);
}

int main(int argc, char **argv) {
  static char line[1 << 22], tok[1 << 22];
  static unsigned char in[1 << 21], out[1 << 21];
  if (argc >= 3 && !strcmp(argv[1], "compress")) {
    int level = atoi(argv[2]);
    while (fgets(line, sizeof line, stdin)) {
      line[strcspn(line, "\r\n")] = 0;
      int n = unhex(line, in);
      int r = level == 0 ? LZ4_compress_default((char *)in, (char *)out, n, sizeof out)
                         : LZ4_compress_HC((char *)in, (char *)out, n, sizeof out, level);
      hex(out, r); putchar('\n');
    }
    return 0;
  }
  if (argc >= 2 && !strcmp(argv[1], "decode")) {
    while (fgets(line, sizeof line, stdin)) {
      int cap;
      if (sscanf(line, "%s %d", tok, &cap) != 2) return 2;
      int n = unhex(tok, in);
      unsigned char *src = malloc(n ? n : 1), *dst = malloc(cap ? cap : 1);
      memcpy(src, in, n);
      int r = LZ4_decompress_safe((char *)src, (char *)dst, n, cap);
      printf("%d ", r); hex(dst, r); putchar('\n');
      free(src); free(dst);
    }
    return 0;
  }
  fprintf(stderr, "usage: lz4tool compress LEVEL | decode\n");
  return 2;
}
