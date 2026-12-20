# Fit for a Rattle port: **GO** (score 100/100)

- target: `lz4.c`, function `LZ4_decompress_safe`
- interface: `LZ4_FORCE_O2 int LZ4_decompress_safe(const char* source, char* dest, int compressedSize, int maxDecompressedSize)`
- contract template: **decoder** (byte input, byte output with a capacity: Ok(n) iff valid and fits, output = reference(input))
- reachable: 6 functions (LZ4_copyMatchExact, LZ4_decompress_safe, LZ4_isLittleEndian, LZ4_read16, LZ4_readLE16, LZ4_write32); largest stack frame 896 bytes

This report is static: it reads the build, not the behavior. P1 probes the behavior.
