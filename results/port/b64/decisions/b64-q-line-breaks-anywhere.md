+++
id = "b64-q-line-breaks-anywhere"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk line-breaks-anywhere: LF and CRLF are skipped anywhere, including inside a 4-digit quantum, between digits and '=', and between two '=' signs. A lone CR (not followed by LF) is an error."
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


RFC 1521 puts line breaks only between 76-character lines, but a drop-in port must accept the same PEM-style inputs as the original. The rule is simple to state in the reference model as 'drop CRLF and LF first'.

Evidence: probes/p05_whitespace.c: 'QU\nJD', 'QU\r\nJD' -> OK 414243; 'QQ=\n=' and 'QQ\n==' -> OK 41; '\n\r\n\n' -> OK n=0; 'QU\rJD', 'QUJD\r', 'QUJD\r\r\n', 'QUJD\n\r' -> INVALID_CHARACTER.
