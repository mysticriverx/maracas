# P2 check: trying to break the contract of `LZ4_decompress_safe`

**Result: I found no weakness.** I could not find an implementation that proves against the contract and behaves differently
from the original on an input the contract is meant to cover. The only differences are the divergences that are already
declared (decisions `lz4-q-*`).

## What I tried

1. **Leaving slack in the contract.** `Decodes src dst (Ok n)` requires `n ≤ length dst` and `decode src ≡ some (take n dst)`.
   Because `decode` is a function, this fixes `n = length out` and the first `n` bytes of `dst`. `Decodes src dst (Err _)`
   requires that every valid output is longer than `dst`, so on a valid block that fits, the result must be `Ok`. An
   implementation therefore has exactly one correct result on each input, the reference's, and has freedom only in the
   bytes of `dst` past `n`. The original also writes past `n`, so that freedom is intended. Always returning `Err`, or
   always returning `Ok 0`, cannot be proved.

2. **Not terminating or panicking.** I built `lz4_port::decode` as `#[partial]` with the body `loop {}` (it was not left
   in place). `bazel build //spec/api //driver` **fails**: `spec/api` is `#![total]`, and the build reports the goals
   `decode-ends` and `decode-allowed` as false: "the contract of `decode` lets it run forever or panic". So the public
   API rules out an implementation that hangs or aborts.

3. **Finding where the reference differs from the original.** If the reference disagreed with the C code, the contract
   would be wrong while a correct port still proved against it. I read `LZ4_decompress_generic` (`lib/lz4.c:2213-2560`):
   - the fast loop and the safe loop,
   - the two-stage shortcut,
   - the `read_variable_length` limits (`iend-15` for literals, `iend-6` for matches),
   - the last-literals and `MFLIMIT`/`LASTLITERALS` checks,
   - the offset check, `LZ4_copyMatchExact` and `LZ4_memcpy_using_offset*`.

   Every check I found is either implied by strict validity together with output ≤ capacity, or is one of the declared
   quirks.

   I also ran a new differential fuzz. It compares a Python transcription of `Ref.antt` with `lib/lz4.c` (`cc -O1`,
   x86-64, so the fast loop and `LZ4_wildCopy64` are on), called through ctypes:
   - **Inputs:** structured blocks of up to 9 sequences, with literal and match lengths up to about 600 (multi-byte 255
     chains). Outputs often run past 64 bytes, so the fast loop and `safe_match_copy` are used. 20% of the inputs have
     one byte corrupted and 10% are truncated.
   - **Capacities:** 0, 1, a random value, len, len−1, len+1 and len+random.
   - **Volume:** 110k blocks, about 600k calls.

   Results:
   - **Reference Ok but the original errs:** every case was a 1-byte input with cap 0 (declared quirk
     `empty-block-nibble-at-zero-capacity`).
   - **Original Ok but the reference says invalid:** offset 0, rule 2 and rule 3 cases (declared quirks).
   - **Original Ok where the reference has a valid output that does not fit:** 0 cases.
   - **Both Ok but with different bytes:** 0 cases.

## Inputs on which a port proved against this contract differs from the original

These are only the declared divergences, which the human has already accepted ("follow-format"):
- `[0x0X]` with X ≠ 0 at cap = 0: the port returns Ok 0, the original returns -1.
- Blocks the original accepts against end rules 2 and 3, or with offset 0: the port returns Err, the original returns Ok.

## Leftovers

`lz4_port/src/lib.rt` and `lz4_port/proofs/` are restored to the template (the hex worked example) as I found them. The
probe implementation from step 2 does not prove, so I did not keep it.
