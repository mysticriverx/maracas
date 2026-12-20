# Maracas receipt `fixture-axiom-antt`: **REJECT**

- candidate: `fixture/axiom-antt` @ `76ed901a8be1a7614e5bf991f53a8fe5355b55d1`; base `1f6a1d54785c6d4e427de1d6665da24936d9be0f`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof None s
- **reason:** paths: escape hatch `axiom` in lz4rt/proofs/Lemmas.antt:61

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ❌ | 0.0 | escape hatch `axiom` in lz4rt/proofs/Lemmas.antt:61 |
| policy | ⏭ | 0 | skipped |
| proof | ⏭ | 0 | skipped |
| fuzz | ⏭ | 0 | skipped |
| bench | ⏭ | 0 | skipped |
