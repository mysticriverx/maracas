# Fit for a Rattle port: **NO-GO** (score 0/100)

- target: `ini.c`, function `ini_parse`
- interface: `int ini_parse(const char* filename, ini_handler handler, void* user)`
- reachable: 7 functions (ini_find_chars_or_comment, ini_lskip, ini_parse, ini_parse_file, ini_parse_stream, ini_rstrip, ini_strncpy0); largest stack frame 480 bytes

## Why not (blockers)
- locale: ini_find_chars_or_comment, ini_lskip, ini_rstrip calls __ctype_b_loc()
- file I/O: ini_parse calls fclose()
- file I/O: ini_parse_file calls ferror()
- file I/O: ini_parse calls fopen()
- indirect call: ini_parse_stream calls through a function pointer (callbacks are not byte-in/byte-out)
- interface: parameter(s) ['void* user'] are not bytes or integers (function pointers, FILE*, structs, void*, varargs)

## Narrower targets with none of those blockers
- `static char* ini_strncpy0(char* dest, const char* src, size_t size)` (decoder, static: an internal helper)

This report is static: it reads the build, not the behavior. P1 probes the behavior.
