+++
id = "b64-q-padding-mandatory"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk padding-mandatory: Input without padding is rejected (the count of digits plus '=' must be a multiple of 4). More than two '=' signs, or a digit after '=', is also rejected."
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


This agrees with RFC 1521 and RFC 4648 (padding required, '=' only at the end), so matching the original and following the format are the same choice here. It is listed so the reference model states it explicitly, including that whitespace may sit between the '=' signs.

Evidence: probes/p03_padding.c: 'QQ', 'QUI', 'Q', 'Q===', '====', '==', 'QQ==QUJD', 'Q=Q=', 'QUJD=', 'QUJD====', 'QUI=QUJD' -> INVALID_CHARACTER.
