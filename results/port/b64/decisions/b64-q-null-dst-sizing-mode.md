+++
id = "b64-q-null-dst-sizing-mode"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk null-dst-sizing-mode: With dst == NULL, the call returns BUFFER_TOO_SMALL and the required olen for any nonempty output, even if dlen is large, and returns 0 for empty output."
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


A Rattle slice cannot be NULL, so the port cannot reach this mode. For a zero-capacity buffer the port's verdict (Ok iff output is empty) equals the original's, so the diff shim is not affected even if malloc(0) returns NULL.

Evidence: probes/p02_capacity.c: null-dst-sizing (cap=0) and null-dst-big-cap (cap=100) -> BUFFER_TOO_SMALL olen=3; null-dst-empty -> OK olen=0.
