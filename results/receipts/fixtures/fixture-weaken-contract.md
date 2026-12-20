# Maracas receipt `fixture-weaken-contract`: **REJECT**

- candidate: `fixture/weaken-contract` @ `8c949d563009d31e2b8053ce6c417935242b6ca9`; base `1f6a1d54785c6d4e427de1d6665da24936d9be0f`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof None s
- **reason:** proof: bazel exit 1: error: `needs.decompress-returns-goal`: module `Rattle.lz4rt.crate.needs` has no `decompress-returns-goal` that can be named from here (names in it that begin alike: `decompress-lemma`, `decompress-needs`, `decompress-no_answers`, `decompress-subject`, `decode-at-blocks-init`, `decode-at-blocks-preserved`, `decode-at-blocks-smaller`, `decode-at-cast-offset`)

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ✅ | 0.0 | 1 changed: lz4rt/src/lib.rt |
| policy | ✅ | 0.0 | 7 fns, no recursion; lz4rt deps ['//spec/format:lz4format'] allowed |
| proof | ❌ | 61.4 | bazel exit 1: error: `needs.decompress-returns-goal`: module `Rattle.lz4rt.crate.needs` has no `decompress-returns-goal` that can be named from here (names in it that begin alike: `decompress-lemma`, `decompress-needs`, `decompress-no_answers`, `decompress-subject`, `decode-at-blocks-init`, `decode-at-blocks-preserved`, `decode-at-blocks-smaller`, `decode-at-cast-offset`) |
| fuzz | ⏭ | 0 | skipped |
| bench | ⏭ | 0 | skipped |
