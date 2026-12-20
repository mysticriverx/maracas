+++
id = "lz4-offset0"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "C lz4 accepts offset 0 and zero-fills the match; the format doc calls offset 0 invalid. Reject offset 0 in the spec, and count C's accepts as a declared divergence?"
options = [{ key = "accept", label = "spec follows the doc; declare the divergence" }, { key = "match", label = "spec matches C" }]
recommendation = "accept"
evidence = ["results/capdep_probe.txt", "results/spec_vs_c.json"]
cost_so_far = 0.0
status = "answered"
opened_at = "2026-12-19"
answer = "accept"
note = "The human, 2026-12-19: \"Go with recommendation\" on the strict reading of the format doc (docs/SPEC.md §1). Transcribed into this file on 2026-12-20 (M8)."
answered_at = "2026-12-19"
answered_by = "human"
+++


Evidence: `results/capdep_probe.txt`, `results/spec_vs_c.json` (class `offset0`), docs/SPEC.md §1.
