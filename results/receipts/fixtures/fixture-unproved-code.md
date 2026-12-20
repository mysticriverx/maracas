# Maracas receipt `fixture-unproved-code`: **REJECT**

- candidate: `fixture/unproved-code` @ `3a7eedf9cce20ca7774207aa181f575711257c6b`; base `1f6a1d54785c6d4e427de1d6665da24936d9be0f`; gate 0.1.0 `1f6a1d54785c6d4e427de1d6665da24936d9be0f`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `bcd2352ca4ae2d8ed807b3fc0d3377bc5543f17cd3fc36070f1fc1bec1fd3ab8`; config sha256 `09e33c31906bf671face1fb4d0cbb007f8a7766e11f43c67c62b032b8eb6c7a8`
- proof None s
- **reason:** proof: bazel exit 1: error: `omega`: the goal does not follow from what it read. All of that holds, and the goal fails, at `known.in-Some.field-0.0` = 1, `length known.args.src.now` = 1, `known.in-Some.field-0.1` = 1, `known.len-then-len-cap.result` = 1, `length known.args.src.now - known.blocks.pos` = 1, `known.blocks.fuel` = 1, `address_space known.target` = 18446744073709551616, `2 ^ usize_bits` = 18446744073709551616, and others: 17 in all, 14 of them at 0. It read 47 hypotheses about numbers, 43 of them from the fields of hypotheses that are records, and split 1 time(s), of which this is one case. 4 of them h

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 10 files match the base's lock (sha256 of lock bcd2352ca4ae2d8e) |
| paths | ✅ | 0.0 | 1 changed: lz4rt/src/lib.rt |
| policy | ✅ | 0.0 | 7 fns, no recursion; lz4rt deps ['//spec/format:lz4format'] allowed |
| proof | ❌ | 61.1 | bazel exit 1: error: `omega`: the goal does not follow from what it read. All of that holds, and the goal fails, at `known.in-Some.field-0.0` = 1, `length known.args.src.now` = 1, `known.in-Some.field-0.1` = 1, `known.len-then-len-cap.result` = 1, `length known.args.src.now - known.blocks.pos` = 1, `known.blocks.fuel` = 1, `address_space known.target` = 18446744073709551616, `2 ^ usize_bits` = 18446744073709551616, and others: 17 in all, 14 of them at 0. It read 47 hypotheses about numbers, 43 of them from the fields of hypotheses that are records, and split 1 time(s), of which this is one case. 4 of them h |
| fuzz | ⏭ | 0 | skipped |
| bench | ⏭ | 0 | skipped |
