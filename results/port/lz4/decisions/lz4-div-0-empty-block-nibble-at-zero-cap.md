+++
id = "lz4-div-0-empty-block-nibble-at-zero-cap"
phase = "P4"
kind = "accept-divergence"
blocking = true
human_only = true
question = "Declare the divergence `empty-block-nibble-at-zero-cap` (orig_reject_port_accept) as intended (quirk lz4-q-empty-block-nibble-at-zero-capacity)?"
options = [{ key = "accept", label = "declare it in [diff.allow], with the classifier" }, { key = "stop", label = "stop" }]
recommendation = "accept"
evidence = [".maracas/port/lz4/p4/triage.json", ".maracas/port/lz4/p4/classify.py", ".maracas/port/lz4/diff-p4-0.json"]
cost_so_far = 10.324
status = "answered"
opened_at = "2026-12-20T16:43:02Z"
answer = "accept"
note = "human 2026-12-20: \"Go with all recommendations\"; classifier read by Claude: pure labelling, rule = cap 0, 1-byte token 01..0f, original rejected"
answered_at = "2026-12-20T16:49:13Z"
answered_by = "human"
+++


All 20 recorded counterexamples are one-byte blocks 01..0f at cap 0. The original returns -1 because the outputSize == 0 early return (lib/lz4.c:2254-2259) accepts only the byte 0x00. The port returns Ok(0), which the contract requires: Ref.antt after_literals with no input left finishes with the literals and ignores the token's low nibble, and Contract.antt nibble_at_zero_capacity refuses Err for [15] with an empty buffer. The human answered follow-format for this quirk, which declares this exact divergence. Re-run on the freshly built, proved //driver (byte-identical to the diff artifact) against a cshim built with the same call/ok/n: all 768 single-byte inputs at caps 0..2 plus 300000 random short inputs. That gave 384 divergences, every one of this shape (kind orig_reject_port_accept, cap 0, len 1, src 01..0f, port Ok with empty output), and nothing else. So the adapter and the driver are right, and this is not a spec gap.

Classifier to review: .maracas/port/lz4/p4/classify.py
