# Maracas receipt `fixture-pass-comment`: **ACCEPT**

- candidate: `fixture/pass-comment` @ `d26f9b22bd0d9b28b466fc1aca331ed846229b9a`; base `1f6a1d54785c6d4e427de1d6665da24936d9be0f`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof 137.409 s; evidence 2002280 inputs, 0 diffs; bench 4152.2 (Δ 376.79 % vs. previous)

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ✅ | 0.0 | 1 changed: lz4rt/src/lib.rt |
| policy | ✅ | 0.0 | 7 fns, no recursion; lz4rt deps ['//spec/format:lz4format'] allowed |
| proof | ✅ | 137.7 | exit 0, driver.verdict present, no axioms report; bazel 137.409 s |
| fuzz | ✅ | 7.2 | {"fixed": {"seed": 20261219, "pass": "diffs = 0 (diffs == 0)", "inputs": 1001140, "records": 1947985, "diffs": 0, "c_only": {"end_rules": 9940, "offset0": 35695, "end_rules+offset0": 594, "other": 0}, "wall_seconds": 3.029}, "fresh": {"seed": 1219026976, "pass": "diffs = 0 (diffs == 0)", "inputs": 1001140, "records": 1947575, "diffs": 0, "c_only": {"end_rules": 9672, "offset0": 35929, "end_rules+offset0": 529, "other": 0}, "wall_seconds": 3.0}} |
| bench | ✅ | 10.0 | {"mbps": 4152.2, "lz4rt_mbps": 4152.2, "c_mbps": 4192.8, "lz4rt_vs_c": 0.9903, "rounds": 3, "prev": {"file": "results/bench_v0.json", "lz4rt_vs_c": 0.2077}, "delta_pct": 376.79} |
