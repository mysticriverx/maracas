+++
id = "b64-q-non-alphabet-chars-rejected"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk non-alphabet-chars-rejected: Any byte outside A-Z a-z 0-9 + / = and the allowed whitespace (LF, CRLF, spaces before a line end) is an error, though RFC 1521 section 5.2 (the format the file header cites) says such characters are to be ignored."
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


Callers (PEM parsing) depend on strict rejection, and ignoring junk would accept far more inputs than the code does today. The strict reading matches RFC 4648 section 3.3, which the code follows in practice.

Evidence: probes/p06_alphabet.c: exactly the 64 alphabet bytes are accepted as a first digit ('accepted count=64'); '-_==', 'QU\x00D', 'QU\xc3\x81' -> INVALID_CHARACTER; probes/p05_whitespace.c: 'QU\tJD' -> INVALID_CHARACTER.
