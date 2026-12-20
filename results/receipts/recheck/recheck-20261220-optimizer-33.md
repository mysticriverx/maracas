# Maracas receipt `recheck-20261220-optimizer-33`: **ACCEPT**

- candidate: `recheck/cand` @ `9c8ecd3ecdf655272d08e062c94fc3ede5f16a2f`; base `3ad6a6e21f025e84fba3b960a21864eb86ec9027`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof 139.835 s; evidence 2002280 inputs, 0 diffs; bench 4146.3 (Δ 375.97 % vs. previous)

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ✅ | 0.0 | 2 changed: lz4rt/proofs/Lib.antt, lz4rt/src/lib.rt |
| policy | ✅ | 0.0 | 7 fns, no recursion; lz4rt deps ['//spec/format:lz4format'] allowed |
| proof | ✅ | 140.1 | exit 0, driver.verdict present, no axioms report; bazel 139.835 s |
| fuzz | ✅ | 7.1 | {"fixed": {"seed": 20261219, "pass": "diffs = 0 (diffs == 0)", "inputs": 1001140, "records": 1947985, "diffs": 0, "c_only": {"end_rules": 9940, "offset0": 35695, "end_rules+offset0": 594, "other": 0}, "wall_seconds": 2.978}, "fresh": {"seed": 60430158, "pass": "diffs = 0 (diffs == 0)", "inputs": 1001140, "records": 1947340, "diffs": 0, "c_only": {"end_rules": 9715, "offset0": 35574, "end_rules+offset0": 532, "other": 0}, "wall_seconds": 2.876}} |
| bench | ✅ | 7.9 | {"mbps": 4146.3, "lz4rt_mbps": 4146.3, "c_mbps": 4194.0, "lz4rt_vs_c": 0.9886, "rounds": 3, "prev": {"file": "results/bench_v0.json", "lz4rt_vs_c": 0.2077}, "delta_pct": 375.97} |
