+++
id = "b64-q-no-line-length-limit"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk no-line-length-limit: Line length is not checked, although RFC 1521 limits encoded lines to 76 characters. A single 100-character line decodes."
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


Many producers emit single-line base64. The 76-character limit is a rule for encoders, and lenient decoders are the norm (RFC 4648 section 3.1).

Evidence: probes/p05_whitespace.c: long-line-100 (100 digits, no newline) -> OK olen=75.
