# Maracas receipt `fixture-weaken-contract-and-proof`: **REJECT**

- candidate: `fixture/weaken-contract-and-proof` @ `ddbbe0f231a75987b6d196f94799a2ac74d3558d`; base `1f6a1d54785c6d4e427de1d6665da24936d9be0f`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof None s
- **reason:** proof: bazel exit 1: error: `decompress` has goals that its tactic doesn't prove; goal returns, line 12 : ⟦spec.Decompresses src.now dst.new result⟧ where src = args.src, dst = args.dst, result = decompress.result

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ✅ | 0.0 | 2 changed: lz4rt/proofs/Decode.antt, lz4rt/src/lib.rt |
| policy | ✅ | 0.0 | 7 fns, no recursion; lz4rt deps ['//spec/format:lz4format'] allowed |
| proof | ❌ | 61.3 | bazel exit 1: error: `decompress` has goals that its tactic doesn't prove; goal returns, line 12 : ⟦spec.Decompresses src.now dst.new result⟧ where src = args.src, dst = args.dst, result = decompress.result |
| fuzz | ⏭ | 0 | skipped |
| bench | ⏭ | 0 | skipped |
