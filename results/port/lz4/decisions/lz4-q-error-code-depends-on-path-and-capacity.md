+++
id = "lz4-q-error-code-depends-on-path-and-capacity"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk error-code-depends-on-path-and-capacity: The negative return code for one input changes with the capacity and the decode path (-1 malformed, -2 too small, -3 bad offset), and -2 is also returned for inputs that are invalid no matter the capacity."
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


The decoder template returns Result<usize, ()>, and its contract only distinguishes Ok n from Err. lz4.h:202-207 documents the codes only as hints ('Any negative value is an error'), so diff.toml maps every r < 0 to an error.

Evidence: probes/p03_cap_dependent.c: 'short-tail match cap=8..15 -> r=-2', 'cap=16..24 -> r=-1' (the same malformed block). probes/p04_offset.c: 'offset9 > 8 bytes written -> r=-3' at cap=100 but 'r=-2' at cap=10. probes/p02_ignored_nibble.c: '[00 00] cap=8 (trailing junk) -> r=-2'.
