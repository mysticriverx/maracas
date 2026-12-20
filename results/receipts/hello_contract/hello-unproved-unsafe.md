# Maracas receipt `hello-unproved-unsafe`: **REJECT**

- candidate: `unproved-unsafe` @ `9d2ce944543574daacd8fc968070d4bb3b2c40a2`; base `3fa4e074e7bbfc1e9af8e5a85ab7de99038d5cd4`; gate 0.1.0 `3fa4e074e7bbfc1e9af8e5a85ab7de99038d5cd4`
- Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`
- spec lock sha256 `31d4c71ea5cde110770053ec37e2dc0baa9739d615aae38b386f024dd8d054ec`; config sha256 `7cb92a2d86d76da012f1ac6e3f2d9c172d0cff6b509193464d3bb8f7892b5a11`
- proof None s
- **reason:** paths: escape hatch `unsafe` in clamp/src/lib.rt:16

| check | pass | seconds | detail |
|---|---|---|---|
| spec_lock | ✅ | 0.0 | 3 files match the base's lock (sha256 of lock 31d4c71ea5cde110) |
| paths | ❌ | 0.0 | escape hatch `unsafe` in clamp/src/lib.rt:16 |
| policy | ⏭ | 0 | skipped |
| proof | ⏭ | 0 | skipped |
