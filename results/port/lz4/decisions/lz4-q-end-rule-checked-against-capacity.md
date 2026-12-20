+++
id = "lz4-q-end-rule-checked-against-capacity"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk end-rule-checked-against-capacity: End-of-block rule 3 (the last match starts at least 12 bytes before the end) is checked against the capacity, not the decoded length, so a block that breaks it is accepted when cap has at least 12 bytes of slack after the match start and rejected (-2) when cap is tight."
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


The decoder contract has decode(src) that ignores the capacity, so the original's behavior (Ok only when cap is large) can't be written as match-original. Making rule 3 a validity rule (doc/lz4_Block_format.md:127-137) means every Ok from the port is also an Ok from the original with the same bytes. The original's extra Oks are a declared divergence. follow-format and reject are the same here, since the doc says a decoder may reject such blocks.

Evidence: probes/p03_cap_dependent.c, block 40 61626364 0400 50 767778797a (13 output bytes, match at 4): 'rule3-only cap=12..15 -> r=-2', 'cap=16..26 -> r=13 out=6162636461626364767778797a'. Also 'offset0 len4 cap=exact(17) -> r=-2' vs 'cap=100 -> r=17' (p04). In probes/p06_diff_fuzz.c, 1705 Ok results on inputs the strict model rejects for rule3-match-too-late.
