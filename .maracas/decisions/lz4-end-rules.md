+++
id = "lz4-end-rules"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "C lz4 accepts some blocks that break the format doc's end-of-block rules 2 and 3 when it has spare output room. Follow the doc's strict rules in the spec, and count those C-only accepts as a declared divergence?"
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


Evidence: `results/capdep_probe.txt`, `results/spec_vs_c.json` (class `end_rules`), docs/SPEC.md §1.
