+++
id = "b64-q-error-code-by-path"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk error-code-by-path: Invalid input returns INVALID_CHARACTER (-0x2C) even when the capacity is also too small, because validation comes first. A valid but too-long output returns BUFFER_TOO_SMALL (-0x2A). The contract maps both to Err."
options = [{ key = "match-original", label = "the contract matches the original" }, { key = "follow-format", label = "the contract follows the documented format; declare the divergence" }, { key = "reject", label = "the contract rejects these inputs" }]
recommendation = "match-original"
evidence = [".maracas/port/b64/p1/quirks.json", ".maracas/port/b64/p1/characterize.md"]
cost_so_far = 0.8238
status = "answered"
opened_at = "2026-12-20T15:18:18Z"
answer = "match-original"
note = "human 2026-12-20: \"Go with all recommendations\""
answered_at = "2026-12-20T15:18:18Z"
answered_by = "human"
+++


The decoder template's Err(()) does not tell the two reasons apart, and Ok holds exactly when the input is valid and olen <= cap, which is what the original does (exact fit is Ok).

Evidence: probes/p02_capacity.c: 'QUJ!' cap=0 -> INVALID_CHARACTER; 'QUJDRA==' cap=3 -> BUFFER_TOO_SMALL olen=4; cap=4 -> OK. probes/p07_olen.c: 'QUJDQUJD!' cap=8 -> INVALID_CHARACTER.
