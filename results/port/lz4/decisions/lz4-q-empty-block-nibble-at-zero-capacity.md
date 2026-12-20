+++
id = "lz4-q-empty-block-nibble-at-zero-capacity"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk empty-block-nibble-at-zero-capacity: A one-byte block whose token has 0 literals and a nonzero low nibble (e.g. 0f), which the format says decodes to empty output, is rejected (-1) when cap = 0 and accepted (0) when cap >= 1, because the cap = 0 special case checks *ip == 0."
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


doc/lz4_Block_format.md:119-120 says decoders ignore the last token's low nibble, and the original does that for every cap > 0. The cap = 0 rejection is an artifact of the early return at lib/lz4.c:2254-2259, and no capacity-free model can reproduce it. Declare it as the one known case where the port returns Ok and the original returns Err.

Evidence: probes/p02_ignored_nibble.c: '[0f] cap=0 -> r=-1', '[0f] cap=1 -> r=0', '[00] cap=0 -> r=0'. In p06, all 72 class-A cases (a strict-valid input that fits, which the original rejects) are this one shape (len=1, cap=0); there are no others.
