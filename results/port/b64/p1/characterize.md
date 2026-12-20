# P1: characterization of `mbedtls_base64_decode` (Mbed TLS v3.6.8, `library/base64.c`)

Everything below was observed by building `library/base64.c` with `cc -g -O1 -fsanitize=address,undefined
-fno-sanitize-recover=all` and running the probes in `probes/`. To rerun from the repo root:
`sh .maracas/port/b64/p1/probes/run.sh`. The saved output is in `probes/output.txt`. No sanitizer reports came up.

## Interface

`int mbedtls_base64_decode(unsigned char *dst, size_t dlen, size_t *olen, const unsigned char *src, size_t slen)`
(`include/mbedtls/base64.h:48-66`, `library/base64.c:128-254`).

- `src`/`slen`: the input bytes. They need no NUL terminator, and NUL bytes are rejected like any other non-alphabet byte.
- `dst`/`dlen`: the output buffer and its capacity. `dst` may be NULL (sizing mode).
- `olen`: out-parameter.
- Return values:
  - `0`: success. `*olen` = number of bytes written, and `olen <= dlen`. Bytes past `*olen` are never touched (checked in p01, p02, and the p08 sweep of 200k random cases).
  - `MBEDTLS_ERR_BASE64_INVALID_CHARACTER` (-0x2C): invalid input, from the first pass (lines 139-194). `*olen` is **not** written.
  - `MBEDTLS_ERR_BASE64_BUFFER_TOO_SMALL` (-0x2A): the input is valid but `dlen < *olen`, or `dst == NULL` with a nonempty output (line 219). `*olen` = the required length. Nothing is written to `dst`.
  - `MBEDTLS_ERR_ERROR_CORRUPTION_DETECTED` (line 250): a fault-injection check that cannot be reached in normal execution. It never showed up in the p08 sweep.
- Validation runs fully before any capacity check, so invalid input always reports INVALID even with `dlen = 0`.

Mapping onto the `decoder` template: `Ok(n)` iff `r == 0` (then `n = *olen <= cap`), `Err` otherwise. Exact fit is Ok. Empty
or whitespace-only input is `Ok(0)` at any capacity.

## Documented format

- The file header cites **RFC 1521** (`library/base64.c:2`, `include/mbedtls/base64.h:4`). Its §5.2 alphabet is
  `A-Z a-z 0-9 + /`, with `=` padding the final quantum and lines of at most 76 characters. RFC 1521 also says
  characters outside the alphabet "are to be ignored".
- `include/mbedtls/base64.h:49-63` adds only "a base64-formatted buffer", the return codes, and "*olen is always updated".
- The code comments give the actual rules: spaces at the end of the buffer are OK (line 148), a space inside a line is an
  error (line 162), bytes > 127 are rejected (167), at most two `=` (172), digits+`=` must be a multiple of 4 (192), and
  `olen = (n/4)*3 - equals` (208).

The accepted language, stated plainly (this is what the reference model should say):
1. Whitespace: `\r\n` and `\n` are skipped anywhere. A run of spaces is allowed only if a line end or the end of input
   follows it right away. Any other space, a lone `\r`, a tab, etc. is invalid.
2. What remains must be digits from the 64-character alphabet, then 0, 1 or 2 `=`, with a total count that is a multiple of 4.
   With padding, the last quantum has 2 digits (`==`) or 3 digits (`=`).
3. Output: each 4 digits give 3 bytes, big-endian 6-bit groups. A final 3-digit quantum gives 2 bytes and a 2-digit one gives 1 byte.
   The unused low bits are dropped, even if nonzero.

## How each quirk was found (details and evidence in `quirks.json`)

| id | found by |
|---|---|
| non-alphabet-chars-rejected | Compared RFC 1521 §5.2 ("ignored") with lines 167-180. p06 tries all 256 bytes as the first digit (exactly 64 accepted), plus `-_`, NUL, UTF-8, and tab (p05). |
| non-canonical-padding-bits-accepted | Read the second pass (lines 242-247): the low bits are shifted out with no check. p04 confirms `QR==`, `QUJ=`, etc. decode. |
| line-breaks-anywhere | First loop (lines 153-160) `continue`s on CRLF/LF without regard to quantum position. p05 shows LF inside a quantum and between `=` signs, and a lone CR rejected. |
| spaces-only-before-line-end | `spaces_present` logic (lines 140-165). p05 shows trailing spaces and spaces before LF/CRLF accepted, while leading spaces, spaces after LF, and spaces between `=` are rejected. |
| no-line-length-limit | No length check in the code. p05 long-line-100. |
| padding-mandatory | Lines 186-194. p03, 11 cases. |
| error-code-by-path | Order of the checks (validate, then size at line 219). p02 `invalid-and-cap-zero`, cap exact / short-by-1 / zero. |
| olen-untouched-on-invalid | Doc (base64.h:59-60) vs code: the early `return`s come before line 208. p03/p07 preset olen to a sentinel, and it stays `UNCHANGED`. |
| null-dst-sizing-mode | Line 219 and its comment. p02 `null-dst-*`. |

Other checks: p08 runs 200,000 random inputs over the alphabet, `=`, whitespace and `!`, with random capacities, under ASan/UBSan.
It found no out-of-bounds access, no UB, no write past `olen`, and no unexpected return code. It also round-trips 20,000 random
buffers through `mbedtls_base64_encode`. The accumulator `x` is `uint32_t` and its shifts wrap, which is defined behavior.
There is no version-conditional code in the decoder. The only `#if`s are `MBEDTLS_BASE64_C` and `MBEDTLS_SELF_TEST`, and both are enabled in
`include/mbedtls/mbedtls_config.h`.

## diff adapter

`diff.toml` calls `mbedtls_base64_decode(dst, cap, &olen, src, len)`, with ok `r == 0 && olen <= cap` and n `olen`. It was
checked by `probes/shim/check.py`, which builds a batch-protocol shim (`probes/shim/shim.c`, records `cap len src` →
`ok n out`) from the toml strings and runs 8 records (exact fit, too small, empty at cap 0, non-canonical, inner space,
LF inside a quantum, `QQ==` at cap 0, unpadded). All 8 results match the expected verdicts (see the end of `probes/output.txt`).
Assumption: the cshim adapter declares `olen` as a `size_t` lvalue, so the call passes `&olen`.
