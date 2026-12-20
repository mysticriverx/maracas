# P1: characterization of `LZ4_decompress_safe` (lz4 v1.11.1, `lib/lz4.c`)

All probes are in `probes/`. `sh probes/run.sh` builds `lib/lz4.c` with `cc -g -O1 -fsanitize=address,undefined` and runs
each probe (inputs and outputs are exact-size heap buffers, and dst starts as `cap` bytes of 0xAA, as in the template driver).
The last full run's output is in `probes.out`. Across all probes, including about 313k fuzz calls in each of 4 builds,
**there were no ASan or UBSan reports**.

## Interface

`int LZ4_decompress_safe(const char* src, char* dst, int compressedSize, int dstCapacity)` (`lib/lz4.h:197-216`,
`lib/lz4.c:2569-2574`, which calls `LZ4_decompress_generic` with `decode_full_block, noDict`).

- `src[0..compressedSize)`: exactly one complete block, with no trailing bytes allowed (`p01`: "3 literals + trailing
  byte -> -1"). `dst[0..dstCapacity)`: the output buffer, whose size is an upper bound on the output.
- Return `r >= 0`: success. `dst[0..r)` is the decoded block, and `r <= dstCapacity`. Bytes of dst past `r` may have
  been overwritten (wild copies), but nothing is written outside dst.
- Return `r < 0`: error. lz4.h:202-207 lists -1 (malformed or truncated input, NULL src, negative sizes), -2 (output does
  not fit, or corrupt), and -3 (offset reaches before the start of dst). Which code you get depends on the path and on the
  capacity (quirk `error-code-depends-on-path-and-capacity`). After an error, dst holds unspecified bytes.
- Special cases: `src == NULL` or `dstCapacity < 0` gives -1. `compressedSize <= 0` gives -1. When `dstCapacity == 0`, only
  the single byte `00` is accepted (r = 0). Any other 1-byte input gives -1, and longer inputs give -2 (`lib/lz4.c:2254-2259`).

This matches the `decoder` template: `decode(src, dst) -> Result<usize, ()>`, where the capacity is `dst.len()`, the
driver passes `cap` bytes of 0xAA, and Ok n means the first n bytes of dst are the output. `diff.toml` maps `r >= 0` to Ok r
and every `r < 0` to Err.

## The documented format

`doc/lz4_Block_format.md` (lz4 v1.11.1, "Last revised 2026-10-26"):

- Sequences (lines 25-111): a token (high nibble = literal length, low nibble = match length - 4). The value 15 is
  extended by bytes added while they are 255 (lines 39-50, 95-101). Then the literals (70-72), then a 2-byte
  little-endian offset (77-79), which must be 1..65535, where **0 is invalid** (83-85). Match bytes are copied one at a
  time, so overlap is allowed (104-105).
- End of block (113-141): (1) the last sequence has only literals, and the block ends right after them; its low nibble
  is ignored (117-120). (2) The last 5 bytes are literals, so if there is a match the last sequence has at least 5
  literals. A block with only literals may be shorter, and `00` is the empty block (121-126). (3) The last match starts at
  least 12 bytes before the end (127-134). "When a block does not respect these end conditions, a conformant decoder is
  **allowed** to reject the block" (136-137).
- Offsets must not reach before the output start (210-214). The reference decoder writes zeros for offset 0 (221-228).
- No length limit (47-50, 170-200).

## Proposed reference model (for P2)

Use the *strict* model: the format above with rules (1)-(3) as validity conditions, offsets 1..(bytes written so far),
and the last token's low nibble ignored. It is implemented in C in `probes/model.h` (`model(..., strict=1)`).
Fuzz results (`p06`, 40k random structured or corrupted blocks, each run at 8 capacities):

| class | count |
|---|---|
| agree | 296841 |
| A: strict-valid and fits, but the original errs or gives different bytes | 72, all `len=1, cap=0`, token `0x` with x != 0 |
| B: strict says too small, but the original returns Ok | 0 |
| C: the original returns Ok on strict-invalid input | 16622 (offset 0: 12314, rule 2: 2603, rule 3: 1705) |
| D: the original returns Ok but the permissive model (no end rules, offset 0 written as zeros) disagrees | 0 |

So with this model the port gets the original's result and bytes on every input except two kinds: the inputs the original
accepts against the rules (C, which become declared divergences) and the `[0x]`/cap=0 case (A). Every Ok from the
original is explained by the permissive model (D = 0), so on success the original never returns unexpected bytes. All 12
Silesia corpus blocks (`p07`, `third_party/corpus/blocks`) decode byte-exact at cap = size, give -2 at cap = size - 1,
and are strict-valid.

## How each quirk was found

- **end-rule-checked-against-capacity**: read from the source. The safe loop's literal check `cpy > oend-MFLIMIT` and
  its match check `op+ml > oend-LASTLITERALS` (`lib/lz4.c:2473, 2525`) use `oend` = dst + capacity, not the block's end.
  `p03` confirms it: a 13-byte output that breaks rule 3 gets -2 for cap 12-15 and Ok for cap >= 16. In `p06` it is
  class C, rule 3.
- **last-literals-rule-not-enforced**: read from the source. The two-stage shortcut (`lib/lz4.c:2432-2458`) checks only
  `op <= oend-32`, so a match can end in the last 5 bytes. `p03` "ends-with-match" is accepted at every cap from 32 to 64.
  In `p06` it is class C, rule 2.
- **offset-zero-zero-fill**: the doc (84-85 vs 221-228) and `LZ4_copyMatchExact` (`lib/lz4.c:2166-2172`), plus the
  `offset < 8` path of `LZ4_memcpy_using_offset_base` (`lib/lz4.c:496-509`), which also gives zeros. `p04` shows the zero
  output on both the exact path and the wild-copy path, with no sanitizer report. In `p06` it is class C, offset 0.
- **empty-block-nibble-at-zero-capacity**: read from the `outputSize==0` special case (`lib/lz4.c:2254-2259`). `p02`
  confirms it, and `p06` class A found that it is the only case where a strict-valid input that fits is rejected.
- **error-code-depends-on-path-and-capacity**: seen in the `p02`/`p03`/`p04` outputs (the same block gets -2 or -1, or
  -3 or -2, depending on cap).
- **int-sized-arguments**: from the signature, and `p01` (negative sizes give -1). `diff.toml` clamps the capacity.

Checked and found **not** to be quirks:
- The build variant. The fast loop is enabled by platform (`lib/lz4.c:478-490`), so `p08` reruns `p06` with
  `-DLZ4_FAST_DEC_LOOP=0`, `-O0` and `-O3`. All counts are identical.
- Truncated input, missing extension bytes, and literal or match extensions that eat into the final literals are all
  rejected (`p05`).
- Offsets past the output start give -3 (`p04`).
- Version notes from the source: the -1/-2/-3 codes are new in v1.11.0 (`lz4.h:202`), and earlier versions returned other
  negative values. Behavior with an external dictionary or ring buffer (`lib/lz4.c:2273`) is not reachable from this
  function.

## diff.toml

`diff.toml` has a `[diff.original]` table for the `cshim` adapter. `probes/shim_check.py` reads it, generates a shim of
the shape `int r = CALL; if (OK) n = N;`, compiles it with the listed sources, include dirs and cflags, and runs 15
records in the driver's `cap len src` format (dst = cap bytes of 0xAA). The outputs are as expected, including the
quirk cases. The cflags have no sanitizers, so the shim can link into a non-sanitized host. Add
`-fsanitize=address,undefined` for a slower diff that checks memory safety.
