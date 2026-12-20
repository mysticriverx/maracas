+++
id = "lz4-q-int-sized-arguments"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Quirk int-sized-arguments: compressedSize and dstCapacity are int: a negative value (or, from a size_t caller, any value above INT_MAX) gets -1, while the port takes usize slices with no such limit."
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


The format has no size limit (doc:47-50, 172-200), and the driver's records can't carry inputs of 2 GiB or more in practice. A clamped capacity is still a valid upper bound, so the shim keeps the template's meaning and no divergence can actually be reached.

Evidence: probes/p01_basic.c: 'negative cap -> -1', 'negative len -> -1', 'NULL src -> -1'. The shim in diff.toml clamps cap to INT_MAX and reports len > INT_MAX as -1. probes/shim_check.py builds and runs that shim, and every case comes out as expected.
