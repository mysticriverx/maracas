# P3 notes: `b64_port::decode`

## What the port does
One pass that follows the reference model (spec/format/specs/Ref.antt), not the original's two passes.
`decode` reads the input one group of four characters at a time. Between characters, `skip` drops the allowed
whitespace and returns the next position, or `Err` where the original rejects (a lone CR, or a space inside a line).
The allowed whitespace is LF, CR LF, and a run of spaces that `spaces` checks is followed by the end, LF or CR LF.
`kind` sorts a group into one of four cases: 4 digits, 3 digits + `=`, 2 digits + `==`, or invalid. `byte1..3`
produce the bytes, through `value`, which is the original's `mbedtls_ct_base64_dec_value` (63 for non-digits, as Ref
has it). A padded group may be followed only by allowed whitespace: one more `skip` must reach the end. Capacity is
checked before each write (`cap - len < 3`, `< 2`, `< 1`), so a buffer that is too small gives `Err`, like the
original's BUFFER_TOO_SMALL. There is no allocation and no recursion.

Speed notes for later: each run of spaces is scanned once. Each group costs four `skip` calls.

## Proof layout (b64_port/proofs)
- `Invariants.antt`: the loop invariants.
  - `decode`: `decode src ≡ after (take len dst) (strip [] (drop i src))`, plus bounds.
  - `skip`: `strip k` agrees at `i` and at `j`, for every `k`.
  - `spaces`: `strip k` at `j` ≡ `cond (line_ends_after_spaces at e) (strip k at e) none`.
- `Strip.antt`:
  - `prefix` and `after`.
  - `strip-app` and `strip-nil`: bytes already kept only stand in front.
  - Facts about `strip` and `line_ends_after_spaces` at a position of the input.
  - `SpacesOk`, `none-some`.
- `Groups.antt`:
  - `SkipOk` and `step`.
  - `full-after`, `bad-after`, `tail-after`: one group through `quanta`.
  - `quanta-grows` and `after-grows`: the output only grows. The capacity `Err`s use this.
  - `take-set`, `take-set2`, `take-set3`.
- `Spaces.antt`, `Skip.antt`, `Decode.antt`: answers to the goals that the default tactic (`auto`) leaves.

## Status
- `bazel run //b64_port:b64_port.dev` reports no open goal and no error.
  - Whole-crate runs covered `kind`, `is_digit`, `value` and `byte*`.
  - Last runs: `--only spaces`, `--only skip`, `--only decode`, each after its answers were written.
- **Not done: the verdict build `bazel build //spec/api //driver` has not finished.** The host disk ran out of space
  (`No space left on device`, about 4 MB free of 193 GB, used outside this workspace) while it was checking
  `@rattle//library/std`, before it reached this crate. Run it again once there is disk space. If it reports a goal,
  it is most likely a measure (`loop-*-smaller`) or a goal that the `.dev` trials passed by default and the full
  check sees differently.
