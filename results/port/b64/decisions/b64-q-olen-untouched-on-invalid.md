+++
id = "b64-q-olen-untouched-on-invalid"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk olen-untouched-on-invalid: On INVALID_CHARACTER, *olen is left unchanged, although base64.h lines 59-60 say it is always updated. On BUFFER_TOO_SMALL it is set to the required length."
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


The port's interface returns Result<usize, ()> and has no out-parameter on error, so this cannot be seen through the contract. It is recorded only as a documentation-versus-code mismatch in the original.

Evidence: probes/p07_olen.c and probes/p03_padding.c: olen preset to 0xDEAD prints 'olen=UNCHANGED' for every INVALID_CHARACTER case; 'QUJDQUJD' cap=2 -> BUFFER_TOO_SMALL olen=6.
