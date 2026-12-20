+++
id = "lz4-q-last-literals-rule-not-enforced"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk last-literals-rule-not-enforced: End-of-block rule 2 (if the block has a match, the last sequence has at least 5 literals) is not always enforced: on the shortcut path a block can end with a match followed by an empty last sequence, and it is accepted even at the exact capacity."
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


Whether the original accepts these blocks depends on the decode path and on the capacity (it goes through the same capacity check as end-rule-checked-against-capacity), so a capacity-free model can't match it. The doc (lines 117-126) makes these blocks non-conformant, and the real compressor never produces them: all 12 corpus blocks pass the strict model (p07).

Evidence: probes/p03_cap_dependent.c, block ee 'ABCDEFGHIJKLMN' 0e00 00 (14 literals, an 18-byte match, a final token with no literals): 'ends-with-match cap=32..64 -> r=32'. The same shape when not on the shortcut path is rejected: p05 'ends with match + empty last seq -> r=-1'. In p06, 2603 Ok results on inputs the strict model rejects for rule2-last-literals<5.
