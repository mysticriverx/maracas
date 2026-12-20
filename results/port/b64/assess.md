# Fit for a Rattle port: **GO** (score 100/100)

- target: `base64.c`, function `mbedtls_base64_decode`
- interface: `int mbedtls_base64_decode(unsigned char *dst, size_t dlen, size_t *olen, const unsigned char *src, size_t slen)`
- contract template: **decoder** (byte input, byte output with a capacity: Ok(n) iff valid and fits, output = reference(input))
- reachable: 4 functions (mbedtls_base64_decode, mbedtls_ct_base64_dec_value, mbedtls_ct_compiler_opaque, mbedtls_ct_uchar_in_range_if); largest stack frame 104 bytes

This report is static: it reads the build, not the behavior. P1 probes the behavior.
