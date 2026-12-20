+++
id = "lz4-q-offset-zero-zero-fill"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk offset-zero-zero-fill: Offset 0, which the format calls invalid, is accepted, and the match bytes are written as zeros (unless a capacity check rejects the block first)."
options = [{ key = "match-original", label = "the contract matches the original" }, { key = "follow-format", label = "the contract follows the documented format; declare the divergence" }, { key = "reject", label = "the contract rejects these inputs" }]
recommendation = "follow-format"
evidence = [".maracas/port/lz4/p1/quirks.json", ".maracas/port/lz4/p1/characterize.md"]
cost_so_far = 1.466
status = "answered"
opened_at = "2026-12-20T15:21:22Z"
answer = "follow-format"
note = "human 2026-12-20: \"Go with all recommendations\""
answered_at = "2026-12-20T15:21:22Z"
answered_by = "human"
+++


doc/lz4_Block_format.md:84-85 says offset 0 'denotes an invalid (corrupted) block'. The zero fill (doc:221-228, lib/lz4.c:2166-2172) is a defensive fallback, not a format rule. match-original is possible (decode offset 0 as zeros, which is consistent on every path the fuzz probe hit), but it would put a corruption-masking rule into the reviewed spec.

Evidence: probes/p04_offset.c: 'offset0 len4 cap=100 -> r=17 out=3132333435363738000000006162636465', 'offset0 len39 cap=exact(52) -> r=52 out=3132333435363738 followed by 39 zero bytes'. No ASan/UBSan report. In p06, 12314 Ok results on strict-invalid inputs because of offset 0, and the zero-fill model matched every one of them (class D = 0).
