# P2 check: trying to break the contract for `mbedtls_base64_decode`

## Verdict

I found **no semantic weakness**. On every input, the contract fixes the verdict (`Ok n` or `Err`), `n`, and the first `n`
bytes of `dst`, and the reference model matches the original's accepted language and output. The only freedom an
implementation has is the gap CONTRACT.md already lists under "Not covered": **the contents of `dst` past `n` after
`Ok`, and all of `dst` after `Err`.** I did not write a proved implementation to show that gap (see "What I did not do").

## What I tried

### 1. Room in the contract itself
`Decodes src dst (Ok n)` requires `n <= len dst` and `decode src = some (take n dst)`. `Decodes src dst (Err _)` requires
that every reference output be longer than `dst`. So:
- An `Ok` result is wrong whenever the input is invalid or the output doesn't fit. Its `n` and prefix are forced.
- An `Err` result is wrong whenever the input is valid and fits.
- `proofs/Contract.antt: determined` proves this. Trivial behaviors (always `Err`, always `Ok 0`, decoding only part
  of the input, bytes in the wrong order) are each refuted there.

This means any implementation that proves has to compute `Ref.decode` exactly. No trivial or partial implementation
can get through, so any real weakness would have to come from a mismatch between `Ref.antt` and the C code.

### 2. Comparing Ref.antt with `library/base64.c:128-254`, line by line
| C behavior | Ref | Same? |
|---|---|---|
| A run of spaces, then end of input (`i == slen`, break) | `line_ends_after_spaces [] = true` | yes |
| A run of spaces, then CRLF or LF (`continue` before the `spaces_present` check) | `line_ends_after_spaces`, LF or CR+`starts_with_lf` | yes |
| A run of spaces, then anything else: INVALID | `none` | yes |
| `\r\n`: `continue` skips the CR, then the next iteration skips the LF | CR dropped if `starts_with_lf`, then LF dropped | yes |
| A lone CR: falls through to `dec_value('\r') < 0`, INVALID | `none` | yes |
| `" \r x"`, `"\r \n"`, `"\r\r\n"` | all `none` | yes |
| A byte > 127, or any non-alphabet byte: INVALID | `quanta` accepts only `is_digit`/`=` | yes |
| `dec_value`: A-Z 0-25, a-z 26-51, 0-9 52-61, `+` 62, `/` 63 | `value` (the default 63 is only reached for `/`) | yes |
| A digit after `=`: INVALID; more than 2 `=`: INVALID; `n % 4 != 0`: INVALID | `=` only as `xyz=` / `xy==` in the last group (`is_empty rest`) | yes. With `n%4==0` and `equals<=2`, the digit count is 0, 3 or 2 mod 4, the same as Ref's last-group shapes |
| `(n-equals)%4==1` check | can't fire once `n%4==0`, `equals<=2` | yes |
| `=`, CR or LF between the two `=` or inside a group | `strip` runs first, so position doesn't matter | yes |
| The second pass skips ` `, `\r`, `\n` anywhere and stops at `=` | it runs only on validated input, so it's the same as decoding the stripped string | yes |
| Bytes: `BYTE_2/1/0(x)`; 3 digits use `x<<6`, 2 digits use `x<<12` (low bits dropped) | `byte1 = 4a + b/16`, `byte2 = 16(b%16) + c/4`, `byte3 = 64(c%4) + d` | yes, with the `uint32_t` wrap affecting only bits above 24 |
| `olen = (n/4)*3 - equals`, Ok iff `dlen >= olen` (exact fit Ok) | the `Err` branch requires `len dst < len out` | yes |
| Empty or all-whitespace input: Ok(0) at any capacity | `strip` gives `[]`, `quanta` gives `some []` | yes |
| Huge inputs: `size_t` counters | ℕ, so no overflow in the spec. Overflow is the implementation's own proof obligation | no gap |

I also looked for size limits, usize boundaries and aliasing. Rust slices can't alias and can't be NULL, so the
NULL-`dst` sizing mode and the `olen` out-parameter are outside the interface, as CONTRACT.md says.

## The one gap (already disclosed)
The `ensures` mentions only `dst.new`. An implementation that decodes correctly but then **fills the rest of `dst`
with zeros**, or overwrites all of `dst` on `Err`, would prove. The original never does either.
- Input on which they differ: `src = "QQ=="` (`[81,81,61,61]`), `dst = [0xAA, 0xAA]` beforehand.
  - Original: returns 0, `*olen = 1`, `dst = [0x41, 0xAA]`. Byte 1 is untouched (P1 p01/p02/p08).
  - Clobbering port: `Ok(1)`, `dst = [0x41, 0x00]`. `Decodes [81,81,61,61] [65,0] (Ok 1)` holds, because
    `1 <= 2` and `decode` gives `some [65] = some (take 1 [65,0])`.
- On `Err`, for example `src = "QQ=!"` with any `dst`: the original writes nothing, and a port can overwrite it.

Closing this needs a change to the `ensures` (for example `drop n dst.new ≡ drop n dst.old` on `Ok`, and
`dst.new ≡ dst.old` on `Err`). That change is for the human to approve.

## What I did not do
I did not write a proved `b64_port` that demonstrates the gap. The contract forces an exact `Ref.decode`, so a
demonstration would mean a fully verified base64 decoder, including the look-ahead `strip` semantics, with one extra
loop that zero-fills `dst[n..]`. That's the P3 port's work plus a trivial write loop, and it wouldn't show anything
the argument above doesn't. `b64_port/src/lib.rt` and `b64_port/proofs/` are left as they were (the hex worked
example from the template). They don't build against this reference, which has no `hex_from`.
