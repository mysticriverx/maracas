+++
id = "b64-contract-0"
phase = "P2"
kind = "contract-approval"
blocking = true
human_only = true
question = "Approve the contract for mbedtls_base64_decode (spec/, 322 lines)? On approval it is locked."
options = [{ key = "approve", label = "approve and lock" }, { key = "revise", label = "revise (note: what to change)" }, { key = "stop", label = "stop" }]
recommendation = "approve"
evidence = [".maracas/port/b64/p2/CONTRACT.md", "spec/api/proofs/Lib.antt", "spec/api/src/lib.rt", "spec/format/proofs/Contract.antt", "spec/format/proofs/Lib.antt", "spec/format/specs/Contract.antt", "spec/format/specs/Lib.antt", "spec/format/specs/Ref.antt", "spec/format/src/lib.rt"]
cost_so_far = 2.4059
status = "answered"
opened_at = "2026-12-20T15:32:56Z"
answer = "approve"
note = "human 2026-12-20: \"Go with all recommendations\"; contract read by Claude: template decoder shape, Ref cross-checked 200,512 inputs vs C"
answered_at = "2026-12-20T15:33:38Z"
answered_by = "human"
+++


# P2: the contract for porting `mbedtls_base64_decode`

Files: `spec/format/specs/Ref.antt` (reference model), `spec/format/specs/Contract.antt` (contract),
`spec/format/proofs/Contract.antt` (checks of the contract), `spec/api/src/lib.rt` (public function, doc comment only).
`bazel build //spec/format:reference` exits 0.

## What the contract promises

The port is `decode(src: &[u8], dst: &mut [u8]) -> Result<usize, ()>`. The capacity is `dst.len()`, the original's `dlen`.

- **`Ok(n)`** only if `src` is valid by the reference model, its decoded output has `n` bytes, `n <= dst.len()`, and
  the first `n` bytes of `dst` are that output. This is the original's return 0 with `*olen = n`. An exact fit is `Ok`.
- **`Err(())`** only if `src` is invalid, or valid with an output longer than `dst`. This covers both of the
  original's error codes. After `Err`, the contract says nothing about `dst`.

The contract keeps the template's `decoder` shape unchanged, because the original's verdict is exactly "valid and
fits" (see `error-code-by-path`).

## The reference model, in plain words

`decode src` works in two steps:

1. **`strip`** removes the whitespace the original allows and rejects the rest:
   - LF is dropped, wherever it is.
   - CR is dropped only if LF comes right after it. A lone CR is invalid.
   - A space is dropped only if the run of spaces it starts is followed by the end of input, LF, or CR LF.
     Any other space is invalid.
   - Every other byte is kept for step 2.
2. **`quanta`** reads what is left in groups of 4:
   - 4 digits give 3 bytes. Each digit carries 6 bits, high bits first.
   - 3 digits and `=` give 2 bytes, and only as the last group.
   - 2 digits and `==` give 1 byte, and only as the last group.
   - Anything else is invalid: a non-alphabet byte, a group of 1 to 3 left over, `=` before the last group, or 3 or 4 `=`.

   The digits are `A-Z` (0-25), `a-z` (26-51), `0-9` (52-61), `+` (62) and `/` (63).

The empty input, and input that is only allowed whitespace, decode to zero bytes.

**Cross-check (not part of the proof).** A line-by-line Python copy of `Ref.antt` was compared with the original C,
built from `library/base64.c`, on 200,512 inputs. These were random strings of up to 24 bytes drawn from digits,
`=`, LF, CR, space, `!`, tab, NUL, 0xC8 and `-`, plus every byte value before `QUJ` and inside `QU?=`. 10,215 inputs
were accepted, and there were 0 mismatches in verdict or output bytes. The script is not kept, since outputs are
limited to this folder.

## Quirk decisions and how the reference encodes them

All nine were decided **match-original** (human, 2026-12-20: "Go with all recommendations").

| Quirk | Encoding in `Ref.antt` | Checked by (`proofs/Contract.antt`) |
|---|---|---|
| non-alphabet-chars-rejected | `quanta` accepts only `is_digit` bytes and `=`. Everything else, including tab, NUL, `-`, `_` and bytes > 127, gives `none`. Nothing is skipped as RFC 1521 suggests. | `junk_skipped`, `tail_ignored` |
| non-canonical-padding-bits-accepted | `byte1` and `byte2` take only the high bits of the last digit they read (`value b / 16`, `value c / 4`). The low bits are never checked, so `QR==` and `QQ==` both give `A`. | `noncanonical_rejected` |
| line-breaks-anywhere | `strip` drops LF and CR LF before grouping, so they may sit inside a group, between a digit and `=`, or between two `=`. A CR without LF gives `none`. | `lf_in_group_rejected`, `crlf_in_padding_rejected`, `lone_cr_accepted` |
| spaces-only-before-line-end | `line_ends_after_spaces`: a space is allowed only if the spaces from it onward are followed by the end, LF, or CR LF. | `trailing_spaces_rejected`, `leading_space_accepted`, `space_after_lf_accepted`, `space_in_padding_accepted` |
| no-line-length-limit | Nothing counts line length. | none needed: there is no rule to break |
| padding-mandatory | `quanta` needs whole groups of 4. Padding is allowed only as `xyz=` or `xy==` in the last group. | `unpadded_accepted`, `digits_after_pad_accepted`, `three_pads_accepted` |
| error-code-by-path | Both codes are `Err`. `Err` is allowed exactly when the input is invalid or the output does not fit. | `truncated_ok`, `exact_fit_err` |
| olen-untouched-on-invalid | Cannot be seen: the port has no `olen` out-parameter, and `Err` carries nothing. | none |
| null-dst-sizing-mode | Cannot be reached: a slice is never NULL. With an empty `dst`, the port gives `Ok(0)` exactly when the output is empty, which is the same verdict as the original. | `always_err` (empty input with an empty buffer is `Ok`) |

Other checks in `proofs/Contract.antt`:

- `determined`: any two results that meet the contract for the same input and the same buffer length agree.
  They are the same `Ok n` with the same first `n` bytes, or both `Err`. So the contract leaves no choice.
- `always_err`, `exact_fit_err`: an implementation that always fails breaks the contract.
- `ok_zero`: an implementation that always returns `Ok(0)` breaks it.
- `first_group_only`, `tail_ignored`: an implementation that reads only part of the input breaks it.
- `bytes_reversed`: an implementation that puts the bytes of a group in the wrong order breaks it.

To confirm the refutations are really checked, one was weakened on purpose: `noncanonical_rejected` was given an empty
buffer, for which `Err` is correct. The build then failed. The file was restored afterwards.

## Not covered

- **`dst` beyond the output, and `dst` after `Err`.** The original never writes past `*olen`, and on any error it
  writes nothing to `dst`. The contract does not promise either, because the fixed `ensures` names only `dst.new`.
  A port could overwrite the rest of the buffer, or the whole buffer on `Err`, and still meet the contract. Covering
  this would need a change to the `ensures` (for example, relating `dst.old` and `dst.new`). That needs your approval.
- **Which error.** The difference between INVALID_CHARACTER and BUFFER_TOO_SMALL is lost. So is the required
  length that the original reports in `*olen` on BUFFER_TOO_SMALL. A caller cannot size a buffer through `Err`.
- **`olen` behavior, and NULL `dst` sizing mode.** These are outside the port's interface (see the quirks above).
- **MBEDTLS_ERR_ERROR_CORRUPTION_DETECTED.** This is the original's fault-injection check. It cannot be reached
  without a fault and has no counterpart.
- **Time, stack, memory, side channels.** The contract says nothing about running time. The original's digit lookup
  (`mbedtls_ct_base64_dec_value`) is written to be constant-time, which matters for decoding secret keys in PEM. The
  validation pass still branches on the input in any case. The port is not required to be constant-time, and nothing
  here proves it is.
- **Input size.** The contract holds for any slice length. Limits of `usize` arithmetic are the implementation's
  proof obligation in P3.
- **Behavior outside the interface**, such as panics on other targets and concurrent access to the buffers. The port
  is total by `#![total]`. Only `x86_64-linux` is targeted.


## Files (322 lines)
- `spec/api/proofs/Lib.antt`: 4
- `spec/api/src/lib.rt`: 17
- `spec/format/proofs/Contract.antt`: 147
- `spec/format/proofs/Lib.antt`: 2
- `spec/format/specs/Contract.antt`: 21
- `spec/format/specs/Lib.antt`: 3
- `spec/format/specs/Ref.antt`: 126
- `spec/format/src/lib.rt`: 2

## Decisions it encodes
- b64-q-non-alphabet-chars-rejected: Quirk non-alphabet-chars-rejected: Any byte outside A-Z a-z 0-9 + / = and the allowed whitespace (LF, CRLF, spaces before a line end) is an error, though RFC 1521 section 5.2 (the format the file header cites) says such characters are to be ignored. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-non-canonical-padding-bits-accepted: Quirk non-canonical-padding-bits-accepted: In a final quantum that ends in padding, nonzero unused low bits are accepted and silently dropped, so several encodings decode to the same bytes. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-line-breaks-anywhere: Quirk line-breaks-anywhere: LF and CRLF are skipped anywhere, including inside a 4-digit quantum, between digits and '=', and between two '=' signs. A lone CR (not followed by LF) is an error. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-spaces-only-before-line-end: Quirk spaces-only-before-line-end: A run of spaces is allowed only when a line end (LF or CRLF) or the end of input comes right after it. Leading spaces, spaces after a line break, and spaces between digits or '=' signs are errors, so the rule is asymmetric. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-no-line-length-limit: Quirk no-line-length-limit: Line length is not checked, although RFC 1521 limits encoded lines to 76 characters. A single 100-character line decodes. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-padding-mandatory: Quirk padding-mandatory: Input without padding is rejected (the count of digits plus '=' must be a multiple of 4). More than two '=' signs, or a digit after '=', is also rejected. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-error-code-by-path: Quirk error-code-by-path: Invalid input returns INVALID_CHARACTER (-0x2C) even when the capacity is also too small, because validation comes first. A valid but too-long output returns BUFFER_TOO_SMALL (-0x2A). The contract maps both to Err. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-olen-untouched-on-invalid: Quirk olen-untouched-on-invalid: On INVALID_CHARACTER, *olen is left unchanged, although base64.h lines 59-60 say it is always updated. On BUFFER_TOO_SMALL it is set to the required length. → **match-original** (human 2026-12-20: "Go with all recommendations")
- b64-q-null-dst-sizing-mode: Quirk null-dst-sizing-mode: With dst == NULL, the call returns BUFFER_TOO_SMALL and the required olen for any nonempty output, even if dlen is large, and returns 0 for empty output. → **match-original** (human 2026-12-20: "Go with all recommendations")

## Spec-weakness check
The agent wrote no implementation ($0.45). Its notes: .maracas/port/b64/p2/weakness.md

## Checks
- `bazel build //spec/format:reference` from cold: exit 0, no axioms report; bazel 167.935 s; policies: 3 fns, no recursion; b64_port deps ['//spec/format:reference'] allowed; 168.3 s

Limits: the proof covers the contract in spec/, nothing else. No bound on time or stack use; the Rattle front end, prover and compiler are trusted; `maracas diff` is evidence, not proof, and covers only the inputs it ran.
