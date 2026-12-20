# Maracas receipt `fixture-behavior-offset0-patched-proof`: **REJECT**

- candidate: `fixture/behavior-offset0-patched-proof` @ `b4fc97517e315c26e718b90d7673da111658e6a7`; base `1f6a1d54785c6d4e427de1d6665da24936d9be0f`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof None s
- **reason:** proof: bazel exit 1: error: `needs.decode-returns-then-wrapping_sub-start-goal`: module `Rattle.lz4rt.crate.needs` has no `decode-returns-then-wrapping_sub-start-goal` that can be named from here (names in it that begin alike: `decode-returns-then-cap-lt4-goal`, `decode-returns-then-cap-n-goal`, `decode-returns-then-ends_well-goal`, `decode-returns-then-len-lt3-goal`, `decode-returns-then-len-n-goal`, `decode-returns-then-offset-start-goal`, `decode-returns-then-pos-len-goal`, `decode-returns-else-field-goal`); error: record `needs.decode-known-57` has no field `wrapping_sub`; error: record `needs.decode-known-66`

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ✅ | 0.0 | 2 changed: lz4rt/proofs/Lemmas.antt, lz4rt/src/lib.rt |
| policy | ✅ | 0.0 | 7 fns, no recursion; lz4rt deps ['//spec/format:lz4format'] allowed |
| proof | ❌ | 62.3 | bazel exit 1: error: `needs.decode-returns-then-wrapping_sub-start-goal`: module `Rattle.lz4rt.crate.needs` has no `decode-returns-then-wrapping_sub-start-goal` that can be named from here (names in it that begin alike: `decode-returns-then-cap-lt4-goal`, `decode-returns-then-cap-n-goal`, `decode-returns-then-ends_well-goal`, `decode-returns-then-len-lt3-goal`, `decode-returns-then-len-n-goal`, `decode-returns-then-offset-start-goal`, `decode-returns-then-pos-len-goal`, `decode-returns-else-field-goal`); error: record `needs.decode-known-57` has no field `wrapping_sub`; error: record `needs.decode-known-66` |
| fuzz | ⏭ | 0 | skipped |
| bench | ⏭ | 0 | skipped |
