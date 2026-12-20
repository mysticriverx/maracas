+++
id = "b64-q-non-canonical-padding-bits-accepted"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk non-canonical-padding-bits-accepted: In a final quantum that ends in padding, nonzero unused low bits are accepted and silently dropped, so several encodings decode to the same bytes."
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


RFC 4648 section 3.5 allows a decoder to accept these, and RFC 1521 does not mention them. The reference model can say this plainly by taking only the high bits of the last quantum.

Evidence: probes/p04_noncanonical.c: 'QR==' and 'QX==' -> OK out=41 (same as canonical 'QQ=='); 'QUJ=' and 'QUL=' -> OK out=4142 (same as 'QUI=').
