+++
id = "inih-p0-0"
phase = "P0"
kind = "proceed"
blocking = true
human_only = true
question = "P0: ini_parse is NO-GO for a Rattle port (score 0). Proceed, narrow the scope, or stop?"
options = [{ key = "proceed", label = "port ini_parse with the None template" }, { key = "narrow", label = "port a narrower function instead (note: symbol=NAME [template=T])" }, { key = "stop", label = "stop here" }]
recommendation = "stop"
evidence = [".maracas/port/inih/assess.md"]
cost_so_far = 0
status = "answered"
opened_at = "2026-12-20T14:30:18Z"
answer = "stop"
note = "human 2026-12-20: \"Go with all recommendations\""
answered_at = "2026-12-20T15:10:54Z"
answered_by = "human"
+++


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

Data disclosure: from P1 on, the target's source and the files of this repository that are not excluded by .maracasignore or .gitignore are sent to the model provider of your Claude login. A secret scan (gitleaks) runs on them first and stops the port on any finding.
