+++
id = "b64-q-spaces-only-before-line-end"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk spaces-only-before-line-end: A run of spaces is allowed only when a line end (LF or CRLF) or the end of input comes right after it. Leading spaces, spaces after a line break, and spaces between digits or '=' signs are errors, so the rule is asymmetric."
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


No format document allows spaces at all, so any choice is a divergence from some text. Matching the code keeps behavior identical for callers, and the rule is a small, reviewable addition to the reference model.

Evidence: probes/p05_whitespace.c: 'QUJD   ', 'QUJD  \nQUJD', 'QU  \r\nJD', 'QQ==  ', '   ' -> OK; ' QUJD', 'QUJD\n  QUJD', 'QU JD', 'QQ= =' -> INVALID_CHARACTER.
