/* One shard of the differential fuzz: lz4rt (through the proved driver, fuzz/driver) vs. C lz4 LZ4_decompress_safe.
 *
 *   fuzz SHARD SEED COUNT DRIVER WORKDIR CORPUS_LIST [LZ4FILES_LIST]
 *
 * Makes COUNT inputs (plus, if LZ4FILES_LIST is given, every file in it raw and compressed at 4 settings), in chunks.
 * For each input it picks capacities from C's result at a large capacity: large, exact n, n-1, and sometimes a random one.
 * It writes a chunk as a batch for `driver batch`, runs the driver, then compares every record with C at that capacity,
 * byte for byte (SPEC.md §4, one-sided):
 *   driver Ok(n)  → C must return n with the same bytes, else DIFF (spec_ok_c_differs).
 *   driver Err    → C error agrees. C success is c_only, labelled by an untrusted mirror of the spec:
 *                   end_rules / offset0 / end_rules+offset0 if a relaxed mirror gives C's bytes, else other (a DIFF).
 * Prints one JSON line of counts. Writes each DIFF and each c_only "other" to WORKDIR/diffs-SHARD.txt as hex.
 * Kinds: corpus (C-compressed slices of the corpus), random (bytes), synth (generated sequences, edge cases on purpose),
 * mutated (C blocks with structure-aware edits), lz4files.
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "lz4.h"
#include "lz4hc.h"

typedef unsigned char u8;
static uint64_t S[4];
static uint64_t rotl(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }
static uint64_t rnd(void) { /* xoshiro256** */
  uint64_t r = rotl(S[1] * 5, 7) * 9, t = S[1] << 17;
  S[2] ^= S[0]; S[3] ^= S[1]; S[1] ^= S[2]; S[0] ^= S[3]; S[2] ^= t; S[3] = rotl(S[3], 45);
  return r;
}
static void seed(uint64_t x) {
  for (int i = 0; i < 4; i++) { x += 0x9e3779b97f4a7c15ULL; uint64_t z = x;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL; z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL; S[i] = z ^ (z >> 31); }
}
static uint64_t below(uint64_t n) { return n ? rnd() % n : 0; }
static size_t loglen(size_t max) { /* log-uniform-ish in [0, max] */
  int bits = 0; while (((size_t)1 << bits) < max) bits++;
  size_t v = below(((size_t)1 << below(bits + 1)) + 1);
  return v > max ? max : v;
}

/* ---------- inputs ---------- */
typedef struct { const u8 *p; size_t n; } Buf;
static Buf corpus[64]; static int ncorpus;
static Buf files[4096]; static int nfiles;

static Buf map_file(const char *path) {
  int fd = open(path, O_RDONLY); if (fd < 0) { perror(path); exit(2); }
  struct stat st; fstat(fd, &st); Buf b = { NULL, (size_t)st.st_size };
  if (b.n) { b.p = mmap(NULL, b.n, PROT_READ, MAP_PRIVATE, fd, 0); if (b.p == MAP_FAILED) { perror("mmap"); exit(2); } }
  close(fd); return b;
}
static int load_list(const char *list, Buf *out, int max) {
  FILE *f = fopen(list, "r"); if (!f) { perror(list); exit(2); }
  char line[4096]; int n = 0;
  while (n < max && fgets(line, sizeof line, f)) { line[strcspn(line, "\n")] = 0; if (*line) out[n++] = map_file(line); }
  fclose(f); return n;
}

#define MAXIN (1 << 22)
static u8 blk[LZ4_COMPRESSBOUND(MAXIN) + 64];

static int compress_with(int how, const u8 *src, int n, u8 *dst, int cap) {
  switch (how) {
    case 0: return LZ4_compress_default((const char *)src, (char *)dst, n, cap);
    case 1: return LZ4_compress_fast((const char *)src, (char *)dst, n, cap, 1 + (int)below(64));
    default: return LZ4_compress_HC((const char *)src, (char *)dst, n, cap, 1 + (int)below(12));
  }
}
static const u8 *slice(size_t *n, size_t max) {
  const Buf *b = &corpus[below(ncorpus)];
  size_t len = loglen(max < b->n ? max : b->n);
  *n = len; return b->p + below(b->n - len + 1);
}
/* corpus: one C-compressed slice of up to 64 KiB (sometimes up to 4 MiB). */
static int gen_corpus(u8 *out, long *orig) {
  size_t n; const u8 *p = slice(&n, below(16) ? 65536 : MAXIN);
  *orig = (long)n;
  return compress_with((int)below(3), p, (int)n, out, (int)sizeof blk);
}
static int gen_random(u8 *out) {
  size_t n = loglen(4096);
  for (size_t i = 0; i < n; i++) out[i] = (u8)rnd();
  return (int)n;
}
/* synth: well-formed-ish sequences with edge values: overlapping offsets, 255 runs, offset 0/too far, bad endings. */
static int put_len(u8 *out, int at, size_t extra) {
  while (extra >= 255) { out[at++] = 255; extra -= 255; }
  out[at++] = (u8)extra; return at;
}
static size_t edgy(size_t typical) {
  switch (below(8)) { case 0: return below(4); case 1: return 14 + below(3); case 2: return 15 + 255 * below(3) + below(3);
    case 3: return 270 + below(600); default: return below(typical + 1); }
}
static int gen_synth(u8 *out, int cap) {
  int at = 0; size_t olen = 0; int seqs = 1 + (int)loglen(64);
  for (int s = 0; s < seqs && at < cap - 2048; s++) {
    int last = s == seqs - 1;
    size_t lit = edgy(last ? 12 : 8); if (lit > 1500) lit = 1500;
    size_t ml = edgy(18); if (ml > 3000) ml = 3000;
    out[at++] = (u8)((lit < 15 ? lit : 15) << 4 | (last ? 0 : (ml < 15 ? ml : 15)));
    if (lit >= 15) at = put_len(out, at, lit - 15);
    for (size_t i = 0; i < lit; i++) out[at++] = (u8)(below(4) ? 'a' + below(3) : rnd());
    olen += lit;
    if (last) break;
    size_t off;
    switch (below(10)) { case 0: off = 0; break; case 1: off = olen + 1 + below(3); break; case 2: off = 1 + below(4); break;
      default: off = olen ? 1 + below(olen < 65535 ? olen : 65535) : 1; }
    out[at++] = (u8)off; out[at++] = (u8)(off >> 8);
    if (ml >= 15) at = put_len(out, at, ml - 15);
    olen += ml + 4;
  }
  if (!below(6) && at > 0) at -= (int)below(at < 4 ? at + 1 : 4); /* sometimes cut the end */
  return at;
}
/* positions of structure in a block, found by a lenient walk */
typedef struct { int pos; char what; } Mark; /* t token, x length byte, o offset */
static int marks(const u8 *b, int n, Mark *m, int max) {
  int i = 0, k = 0;
  while (i < n && k < max - 4) {
    int tok = b[i]; m[k++] = (Mark){ i++, 't' };
    long lit = tok >> 4;
    if (lit == 15) for (;;) { if (i >= n || k >= max - 4) return k; m[k++] = (Mark){ i, 'x' }; int v = b[i++]; lit += v; if (v != 255) break; }
    i += (int)lit;
    if (i >= n) break;
    m[k++] = (Mark){ i, 'o' }; i += 2;
    if ((tok & 15) == 15) for (;;) { if (i >= n || k >= max - 4) return k; m[k++] = (Mark){ i, 'x' }; if (b[i++] != 255) break; }
  }
  return k;
}
static int mutate(u8 *b, int n, int cap) {
  static Mark m[8192];
  int ops = 1 + (int)below(3);
  for (int o = 0; o < ops; o++) {
    int k = marks(b, n, m, 8192);
    switch (below(9)) {
      case 0: if (n) b[below(n)] ^= (u8)(1 << below(8)); break;
      case 1: if (n) b[below(n)] = (u8)rnd(); break;
      case 2: n = (int)below(n + 1); break;
      case 3: { int add = 1 + (int)below(16); if (n + add < cap) { for (int i = 0; i < add; i++) b[n + i] = (u8)rnd(); n += add; } } break;
      case 4: case 5: case 6: {
        if (!k) break;
        Mark w = m[below(k)];
        static const char want[] = "txo"; char c = want[below(3)];
        for (int t = 0; t < 8 && w.what != c; t++) w = m[below(k)];
        if (w.what == 't') b[w.pos] = below(2) ? (u8)((b[w.pos] & 15) | (below(16) << 4)) : (u8)((b[w.pos] & 0xF0) | below(16));
        else if (w.what == 'x') { static const u8 v[] = { 0, 1, 254, 255 }; b[w.pos] = below(2) ? v[below(4)] : (u8)rnd(); }
        else if (w.pos + 1 < n) { int off; switch (below(5)) { case 0: off = 0; break; case 1: off = 1; break; case 2: off = 65535; break;
            default: off = (int)(b[w.pos] | b[w.pos + 1] << 8) + (int)below(5) - 2; }
          b[w.pos] = (u8)off; b[w.pos + 1] = (u8)(off >> 8); }
      } break;
      case 7: if (n && below(2)) { int p = (int)below(n); memmove(b + p, b + p + 1, n - p - 1); n--; }
              else if (n + 1 < cap) { int p = (int)below(n + 1); memmove(b + p + 1, b + p, n - p); b[p] = (u8)rnd(); n++; } break;
      case 8: if (n > 1) { int a = (int)below(n), len = (int)below(n - a) + 1; if (n + len < cap) { memmove(b + n, b + a, len); n += len; } } break;
    }
  }
  return n;
}
static int gen_mutated(u8 *out, long *orig) {
  size_t n; const u8 *p = slice(&n, below(8) ? 4096 : 65536);
  *orig = (long)n;
  int r = compress_with((int)below(3), p, (int)n, out, (int)sizeof blk - 64);
  return mutate(out, r, (int)sizeof blk - 64);
}

/* ---------- mirror (untrusted; labels c_only records only) ---------- */
static u8 mir[(1 << 24) + 65536];
static long mirror(const u8 *b, long n, int end_rules, int offset0_zero) { /* output length, or -1 */
  long o = 0, i = 0, last = -1;
  if (n == 0) return -1;
  for (;;) {
    if (i >= n) return -1;
    int tok = b[i++];
    long lit = tok >> 4;
    if (lit == 15) for (;;) { if (i >= n) return -1; lit += b[i]; if (b[i++] != 255) break; }
    if (i + lit > n || o + lit > (1 << 24)) return -1;
    memcpy(mir + o, b + i, lit); o += lit; i += lit;
    if (i == n) {
      if (end_rules) {
        if (last < 0 && o == 0 && tok != 0) return -1;
        if (last >= 0 && (lit < 5 || last + 12 > o)) return -1;
      }
      return o;
    }
    if (i + 2 > n) return -1;
    long off = b[i] | b[i + 1] << 8; i += 2;
    long ml = tok & 15;
    if (ml == 15) for (;;) { if (i >= n) return -1; ml += b[i]; if (b[i++] != 255) break; }
    if (off > o || (off == 0 && !offset0_zero)) return -1;
    if (o + ml + 4 > (1 << 24)) return -1;
    last = o;
    for (long k = 0; k < ml + 4; k++, o++) mir[o] = off ? mir[o - off] : 0;
  }
}
static const char *classify(const u8 *b, long n, const u8 *c_out, long c_n) {
  if (mirror(b, n, 1, 0) >= 0) return "other"; /* spec accepts by the mirror: an Err here is only a size refusal */
  static const struct { int e, z; const char *name; } v[] = { { 0, 0, "end_rules" }, { 1, 1, "offset0" }, { 0, 1, "end_rules+offset0" } };
  for (int k = 0; k < 3; k++) { long m = mirror(b, n, v[k].e, v[k].z); if (m == c_n && !memcmp(mir, c_out, c_n)) return v[k].name; }
  return "other";
}

/* ---------- batches ---------- */
typedef struct { long off, len, cap; int kind; } Rec;
static u8 *batch; static size_t bsize, bcap;
static Rec *recs; static long nrec, rcap;
static void bput(const void *p, size_t n) {
  if (bsize + n > bcap) { bcap = (bsize + n) * 2; batch = realloc(batch, bcap); }
  memcpy(batch + bsize, p, n); bsize += n;
}
static void add(int kind, const u8 *src, long len, long cap) {
  if (nrec == rcap) { rcap = rcap ? rcap * 2 : 1 << 16; recs = realloc(recs, rcap * sizeof *recs); }
  uint32_t h[2] = { (uint32_t)cap, (uint32_t)len };
  bput(h, 8); recs[nrec++] = (Rec){ (long)bsize, len, cap, kind }; bput(src, len);
}
static u8 cbuf[(1 << 22) + 2 * 65536 + 65536];
static void add_input(int kind, const u8 *src, long len, long orig) {
  long big = orig >= 0 ? orig + 65536 : 4 * len + 1024;
  if (big > (long)sizeof cbuf) big = sizeof cbuf;
  int r = LZ4_decompress_safe((const char *)src, (char *)cbuf, (int)len, (int)big);
  add(kind, src, len, big);
  if (r >= 0) { add(kind, src, len, r); if (r > 0) add(kind, src, len, r - 1); }
  if (!below(4)) add(kind, src, len, (long)below(big + 1));
}

static const char *KIND[] = { "corpus", "random", "synth", "mutated", "lz4files" };
static long inputs[5], records[5], agree_ok[5], agree_err[5], diffs, c_only_end, c_only_off0, c_only_both, c_only_other;
static FILE *dlog;
static void hexout(FILE *f, const u8 *p, long n) { for (long i = 0; i < n; i++) fprintf(f, "%02x", p[i]); }

static void run_chunk(const char *driver, const char *work, int shard) {
  char in[4096], out[4096], cmd[12288];
  snprintf(in, sizeof in, "%s/batch-%d.in", work, shard); snprintf(out, sizeof out, "%s/batch-%d.out", work, shard);
  FILE *f = fopen(in, "wb"); fwrite(batch, 1, bsize, f); fclose(f);
  snprintf(cmd, sizeof cmd, "'%s' batch '%s' '%s'", driver, in, out);
  if (system(cmd) != 0) { fprintf(stderr, "driver failed on %s\n", in); exit(3); }
  Buf o = map_file(out); size_t at = 0;
  for (long k = 0; k < nrec; k++) {
    Rec *r = &recs[k]; const u8 *src = batch + r->off;
    if (at + 8 > o.n) { fprintf(stderr, "short driver output\n"); exit(3); }
    uint32_t ok, n; memcpy(&ok, o.p + at, 4); memcpy(&n, o.p + at + 4, 4); at += 8;
    const u8 *d = o.p + at; if (ok) at += n;
    int c = LZ4_decompress_safe((const char *)src, (char *)cbuf, (int)r->len, (int)r->cap);
    records[r->kind]++;
    if (ok) {
      if (c == (int)n && !memcmp(cbuf, d, n)) { agree_ok[r->kind]++; continue; }
      diffs++; fprintf(dlog, "DIFF spec_ok_c_differs kind=%s cap=%ld rattle_n=%u c_ret=%d src=", KIND[r->kind], r->cap, n, c);
      hexout(dlog, src, r->len); fputc('\n', dlog);
    } else if (c < 0) agree_err[r->kind]++;
    else {
      const char *cl = classify(src, r->len, cbuf, c);
      if (!strcmp(cl, "end_rules")) c_only_end++; else if (!strcmp(cl, "offset0")) c_only_off0++;
      else if (!strcmp(cl, "end_rules+offset0")) c_only_both++;
      else { c_only_other++; fprintf(dlog, "DIFF c_only_other kind=%s cap=%ld c_ret=%d src=", KIND[r->kind], r->cap, c);
        hexout(dlog, src, r->len); fputc('\n', dlog); }
    }
  }
  munmap((void *)o.p, o.n); unlink(in); unlink(out);
  bsize = 0; nrec = 0;
}

int main(int argc, char **argv) {
  if (argc < 7) { fprintf(stderr, "usage: fuzz SHARD SEED COUNT DRIVER WORKDIR CORPUS_LIST [LZ4FILES_LIST]\n"); return 2; }
  int shard = atoi(argv[1]); uint64_t sd = strtoull(argv[2], 0, 10); long count = atol(argv[3]);
  const char *driver = argv[4], *work = argv[5];
  seed(sd * 1000003ULL + (uint64_t)shard);
  ncorpus = load_list(argv[6], corpus, 64);
  if (argc > 7) nfiles = load_list(argv[7], files, 4096);
  char dpath[4096]; snprintf(dpath, sizeof dpath, "%s/diffs-%d.txt", work, shard); dlog = fopen(dpath, "w");
  struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
  const size_t CHUNK = 64 << 20;
  for (int i = 0; i < nfiles; i++) {
    size_t n = files[i].n < MAXIN ? files[i].n : MAXIN;
    add_input(4, files[i].p, (long)n, -1); inputs[4]++;
    for (int how = 0; how < 4; how++) {
      int r = how < 3 ? compress_with(how, files[i].p, (int)n, blk, sizeof blk)
                      : LZ4_compress_HC((const char *)files[i].p, (char *)blk, (int)n, sizeof blk, 12);
      add_input(4, blk, r, (long)n); inputs[4]++;
    }
    if (bsize > CHUNK) run_chunk(driver, work, shard);
  }
  for (long k = 0; k < count; k++) {
    long orig = -1; int len, kind;
    switch (k % 10) {
      case 0: case 1: kind = 0; len = gen_corpus(blk, &orig); break;
      case 2: case 3: kind = 1; len = gen_random(blk); break;
      case 4: case 5: kind = 2; len = gen_synth(blk, 1 << 16); break;
      default: kind = 3; len = gen_mutated(blk, &orig); break;
    }
    add_input(kind, blk, len, orig); inputs[kind]++;
    if (bsize > CHUNK) run_chunk(driver, work, shard);
  }
  if (nrec) run_chunk(driver, work, shard);
  clock_gettime(CLOCK_MONOTONIC, &t1);
  fclose(dlog);
  printf("{\"shard\": %d, \"seed\": %llu, \"seconds\": %.3f, \"diffs\": %ld, \"c_only\": {\"end_rules\": %ld, \"offset0\": %ld, "
         "\"end_rules+offset0\": %ld, \"other\": %ld}, \"kinds\": {", shard, (unsigned long long)sd,
         (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) / 1e9, diffs + c_only_other, c_only_end, c_only_off0, c_only_both, c_only_other);
  for (int k = 0; k < 5; k++)
    printf("%s\"%s\": {\"inputs\": %ld, \"records\": %ld, \"agree_ok\": %ld, \"agree_err\": %ld}", k ? ", " : "", KIND[k], inputs[k], records[k], agree_ok[k], agree_err[k]);
  printf("}}\n");
  return 0;
}
