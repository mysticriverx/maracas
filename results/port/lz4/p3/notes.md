# P3: implement and prove `LZ4_decompress_safe` as `lz4_port::decode`

## What the port does (`lz4_port/src/lib.rt`)

A plain port that follows the reference model (`spec/format/specs/Ref.antt`) one sequence at a time. It keeps the
original's checks against the capacity as early `Err`s and leaves out its fast paths and wild copies.

- `decode(src, dst)`: one loop over sequences, with the state `i` (input position), `op` (output length) and
  `last: Option<usize>` (where the last match starts). Each round reads the token, the literal count
  (`read_len`, limit `cap - op`), checks that the literals are there, copies them (`copy_literals`), then:
  - the input ends: `Ok(op)`, after the end-of-block rules when there was a match (`lit >= 5`, `start + 12 <= op`,
    written without overflow as `op >= 12 && start <= op - 12`);
  - one byte is left: `Err`;
  - otherwise the 2-byte offset, the match length (`read_len`, limit `cap - op`), `1 <= offset <= op`,
    `ml + 4 <= cap - op`, and the match (`copy_match`, one byte at a time, so it may overlap).
  The loop ends with `Err` when the input ends where a token is due.
- `read_len(src, i, n, limit)`: the reference's `read_length`. `None` if a byte is missing or the length is
  more than `limit`; it checks `b > limit - sum` before adding, so it can't overflow.
- `copy_literals`, `copy_match`: byte loops with contracts on `take (op + count) dst.new`.

No allocation, no recursion, no unsafe, no new dependencies. Signature of `decode` unchanged.

## Proofs

- `proofs/Invariants.antt`: the four loops. Main loop: `decode src ≡ sequences (suc (length (drop i src))) last
  (take op dst) (drop i src)`, plus bounds and lengths. Its measure is `length src - i`.
- `proofs/Steps.antt`: lemmas about the reference that cite no goal:
  - the rounds (copied from `spec/format/proofs/Rounds.antt`, whose lemmas are not `pub`), and `advance`: after a
    sequence that is not the last, `suc (length rest)` rounds are again enough;
  - `Floor`/`floor-seq`/`seq-grows`: the output only grows, so a step that has to give more than `cap` bytes makes
    every valid result too long (this is what the capacity `Err`s rest on);
  - each part of a sequence at a position of the input (`step-lits`, `at-end`, `at-one`, `at-two`, `match-ok`,
    `match-bad`, `finish-ok`, `finish-bad`, `lits-short`), and the loop steps of the helpers.
- `proofs/Lib.antt`: the default tactic (`auto`) and one answer per goal it leaves (4 in `read_len`, 3 in the copy
  loops, 10 in `decode`).
- `proofs/Hex.antt`: the template's worked example, which cited the template's reference. Deleting it did not survive the
  copy-back (only listed files are copied, none removed), so the build failed with "no `mod` line names this file".
  It is now a tiny placeholder module (one `refl` lemma) named by `mod Hex` in `Lib.antt`. Nothing imports it; it can
  be deleted by hand together with the `mod Hex` line.

## Status

- `bazel build //spec/api //driver` **exits 0** (a cold build, then a cached one after the bug checks below).
- The last attempt failed at the gate with `rejected: recursion: read_length → read_length`. The Rattle function wasn't
  recursive: it had the same name as the reference function `reference.read_length` that its `ensures` cites, so the
  gate counted it as calling itself. The fix was to rename the Rattle function to `read_len`, along with its generated
  names in the proofs (`read_len-given`, `read_len-returns-…`, `read_len-loop-j-preserved`, `known.read_len-read…`).
  Nothing else changed. Avoid giving a Rattle function the same name as a spec function it cites.
- Latest round: the build failed only because `Hex.antt` came back (see above). Fixed by keeping it as a placeholder
  module with `mod Hex` in the `Lib.antt` header. `bazel build //spec/api //driver` exits 0 again (138 s run).
- Planted-bug checks, both undone:
  - `lit >= 5` changed to `lit >= 4`: refused, but only because a fact's name changed (`if-lit-ge5`), so this proves
    little.
  - `start <= op2 - 12` changed to `start <= op2 - 11` (same names): refused by `omega` in the proof of `decode`.
    The contract does catch this real off-by-one in the end-of-block rule.

## Left for later

- Speed (a later phase): the copies go one byte at a time and check bounds through proofs only. The original's fast
  paths (wild 8/16-byte copies, the shortcut for short sequences) are not ported.
- More planted-bug checks (offset bounds, the capacity checks) would build more trust in the contract.
