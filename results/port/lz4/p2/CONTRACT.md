# P2: the contract of the port of `LZ4_decompress_safe`

Files: `spec/format/specs/Ref.antt` (the reference model), `spec/format/specs/Contract.antt` (the contract),
`spec/format/proofs/` (checks of both), `spec/api/src/lib.rt` (the public function, whose doc comment is the only change).
`bazel build //spec/format:reference` exits 0.

## What the contract promises

The port is `decode(src: &[u8], dst: &mut [u8]) -> Result<usize, ()>`. `src` is one whole LZ4 block (the C
`compressedSize` is `src.len()`), and the capacity (the C `dstCapacity`) is `dst.len()`. This is the `decoder`
template's contract, unchanged:

- **`Ok(n)`** only if the block is valid under the reference model, its output has length `n`, `n <= dst.len()`, and the
  first `n` bytes of `dst` are exactly that output. Bytes of `dst` after `n` may hold anything.
- **`Err(())`** only if the block is invalid, or valid with an output longer than `dst`. After `Err`, `dst` may hold
  anything.

So for each block and capacity there is exactly one allowed result: `determined` in `proofs/Contract.antt` proves that
two results that meet the contract with buffers of the same length are the same `Ok n` with the same first n bytes, or
both `Err`.

## The reference model, in short

`decode src` (in `Ref.antt`) reads the block one sequence at a time, as `doc/lz4_Block_format.md` describes it:

1. A token byte. The high 4 bits are the literal count. A count of 15 continues: add each next byte, and stop after the
   first byte that is not 255.
2. That many literals, copied to the output. They must all be there.
3. If the input ends right here, this was the last sequence, and its low 4 bits are ignored. Otherwise there is a
   2-byte little-endian offset, and then the match length: the token's low 4 bits, continued like the literal count if
   they are 15, plus 4.
4. The offset must be between 1 and the number of bytes written so far. The match copies its bytes one at a time, each
   from `offset` bytes back, so it can overlap the bytes it is writing.

The block is invalid if a byte is missing anywhere (a length byte, a literal, an offset byte), if an offset is 0 or
reaches before the start of the output, if the block ends right after a match (it must end with a literals-only
sequence, and nothing can follow it), or if it breaks an end-of-block rule: when the block has a match, the last
sequence has at least 5 literals (rule 2), and the last match starts at least 12 bytes before the end of the output
(rule 3). The empty input is invalid. `00` is the empty block, and so is any 1-byte block with 0 literals.

The model has no capacity and no length limit. It runs at most `length src + 1` sequences, so that the definition is
structurally recursive. `proofs/Rounds.antt` proves that this limit never decides a result (`decode-rounds`: any
number of rounds above the input's length gives `decode src`).

`proofs/Examples.antt` computes the model on 15 blocks: empty input, `00`, `0f`, literals only, overlapping matches,
offset 2, literal counts 16 and 270 (with a 255 byte), match length 20, missing bytes, a block that ends with a match,
and the P1 probe block `40 61626364 0400 50 767778797a` (invalid by rule 3), plus the same block made valid.

As an extra check, not part of the build, a Python transliteration of `Ref.antt` was compared with P1's strict C model
(`p1/probes/model.h`, `strict=1`) on random structured or corrupted blocks: 40,000 in a first run, then 80,000 more in
two runs with new seeds (about 15,950 of them valid). It agreed on every block, in both the verdict and the bytes. P1 found that this strict model gives the original's result and bytes everywhere except the
declared divergences below.

## Quirk decisions (all "follow-format", human 2026-12-20: "Go with all recommendations")

| Quirk | Decision | How the reference encodes it | Check in `proofs/Contract.antt` |
|---|---|---|---|
| end-rule-checked-against-capacity | follow-format | `finish`: if the block has a match, `start + 12 <= length out` against the decoded length, never the capacity | `match_too_late`: a 10-byte output whose last match starts 9 bytes before the end is refused as `Ok`, even in a 26-byte buffer |
| last-literals-rule-not-enforced | follow-format | `finish`: if the block has a match, the last sequence's literal count is at least 5 | `last_literals_rule`: 4 last literals are refused, although rule 3 holds |
| offset-zero-zero-fill | follow-format | `match_part`: the offset must be between 1 and the output length, so 0 is invalid | `offset_zero`: the original's zero-filled output is refused |
| empty-block-nibble-at-zero-capacity | follow-format | the last token's low 4 bits are never read (`after_literals` with no input left), so `0f` is the empty output at every capacity | `nibble_at_zero_capacity`: `Err` for `0f` with an empty buffer is refused |
| error-code-depends-on-path-and-capacity | follow-format | the result is only valid or invalid (`some` or `none`), and the contract's `Err` carries no code | none needed: the contract has only one `Err` |
| int-sized-arguments | follow-format | lengths are natural numbers with no upper limit, and slices replace (pointer, int size) | none needed: negative sizes and NULL can't be expressed |

What this means against the original (the declared divergences, for the diff in a later phase):

- The port returns `Err` for blocks that the original accepts: offset 0 (the original writes zeros), a last sequence
  with fewer than 5 literals after a match (the original accepts it on its shortcut path), and a last match that starts
  less than 12 bytes before the end (the original accepts it when the capacity has room). The real compressor never
  makes such blocks: all 12 Silesia blocks in P1 are valid under this model.
- The port returns `Ok(0)` for a 1-byte block `0x` (x != 0) when the capacity is 0, where the original returns -1.
- All of the original's negative codes become `Err`. Negative sizes and NULL pointers don't exist in the port.

## The other refutations in `proofs/Contract.antt`

Each shows that the contract refuses a useless or wrong decoder:

- `always_err`: `Err` for `00`, whose empty output fits anywhere.
- `ok_zero`: `Ok 0` for `10 61`, which decodes to 'a'.
- `first_sequence_only`: only the first sequence decoded ('a' instead of 13 bytes).
- `no_overlap`: a match copied as if it could not overlap (zeros instead of 'aaaa' at offset 1).
- `trailing_ignored`: a byte after the last literals ignored.
- `truncated_literals`: a literal count larger than the literals there.
- `offset_past_start`: an offset larger than the output so far (the original's -3).

## Not covered

- **Time and memory**: the contract says nothing about running time, about stack depth (the original's largest frame is
  896 bytes), or about heap use. The port is total (it always returns), but no bound on its time is proved.
- **Side channels**: nothing about timing or memory access patterns that depend on the data.
- **Bytes of `dst` after the output, and all of `dst` after `Err`**: unspecified. That is like the original, which also
  writes past `n` (wild copies) and leaves garbage on error. The type system confines writes to `dst`.
- **Error codes**: no distinction between -1, -2 and -3.
- **Behavior outside the interface**: NULL pointers, negative or over-`INT_MAX` sizes, overlapping `src`/`dst`
  buffers, and concurrent access can't occur with Rust slices, so the contract doesn't mention them. The C shim used
  for the diff (P1 `diff.toml`) handles the int conversion.
- **Other entry points**: dictionaries, `LZ4_decompress_safe_partial`, streaming and the frame format are not covered.
  Only `decode_full_block, noDict` is ported.
- **Inputs the original accepts and the format rejects**: these are the declared divergences above. The port rejects
  them.
- **The cross-check against the C model**: a transliteration was tested by sampling, not proved. The build checks the
  model only through the examples and refutations above.
