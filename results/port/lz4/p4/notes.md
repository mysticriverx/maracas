# P4 triage: lz4 (LZ4_decompress_safe)

## Input
The diff run `diff-p4-0.json` had 2,000,000 random inputs and 2,554,376 records. There were 5,259 undeclared
divergences, all of kind `orig_reject_port_accept`, and none of the other kinds. All 20 recorded examples are a
one-byte block at cap 0 whose byte is one of 01, 03, 04, 05, 07, 0a, 0b, 0c.

## Probe (scratch, in /tmp/p4, not copied back)
- `bazel build //driver` exited 0 (proved). `bazel-bin/driver/driver` is byte-identical to `.maracas/port/lz4/build/driver`.
- I wrote a cshim with the same `call`, `ok` and `n` as `[diff.original]` in maracas.toml, in the driver's batch format
  (dst filled with 0xAA), and compiled `lib/lz4.c` with -O2 -std=c99.
- Inputs: all 256 single bytes at cap 0, 1 and 2, the empty input at cap 0 and 1, and 300,000 random short blocks
  (1-64 bytes, half with the token's high nibble forced; caps 0-1000).
- Result: 384 divergences. Every one is `orig_reject_port_accept` with cap 0, len 1, src 01..0f, and the port
  returning Ok with empty output. 00 at cap 0 agrees (both return Ok 0), and every single byte at cap >= 1 agrees.
  There are no other shapes.

## Verdict: one class, `intended`
- Original: the `outputSize == 0` early return (lib/lz4.c:2254-2259) accepts only `*ip == 0`, so it returns -1
  for 01..0f.
- Contract: Ref.antt `after_literals _ _ _ _ [] = stop (finish ...)` never reads the low nibble of the last token,
  so these bytes decode to the empty output, which fits a 0-byte buffer. `Contract.antt: nibble_at_zero_capacity`
  explicitly refuses Err.
- Decision: `lz4-q-empty-block-nibble-at-zero-capacity`, answered follow-format by a human on 2026-12-20. This is
  exactly the divergence that decision declares ("the one known case where the port returns Ok and the original
  returns Err").
- The adapter is fine: its mapping (r >= 0 means ok) is right, and r = -1 here is a real rejection. The driver is
  fine too, so this is not a port bug.

## classify.py
- Inputs: IN in the batch record format (`cap len src`) and ORIG in the batch output format (`ok n out`).
- Output: it writes a JSON list of class lists.
- Rule: it labels `empty-block-nibble-at-zero-capacity` when cap == 0, len == 1, 0x01 <= src[0] <= 0x0f and the
  original rejected.
- Check: on the probe data it labeled exactly the 384 divergent records and nothing else.
- Input format is assumed: there was no doc in the copy for the exact formats `maracas diff` passes to the
  classifier. I assumed the batch formats above, so check that assumption when reviewing.

## Left
A human has to review classify.py and wire it into `maracas diff` as the declaration for this decision. Then
re-run the diff and expect `undeclared == 0`.
