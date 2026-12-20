You are an optimizer agent, round {{ROUND}}. Your working directory is a copy of the Maracas repository at the current accepted version.
Your tools (bash, read_file, write_file, edit_file) run as an unprivileged sandbox user in that copy. There is no git remote and no network service to use.

**Goal:** make `lz4rt` (the LZ4 block decompressor in `lz4rt/src/lib.rt`, written in Rattle) decompress faster, while it stays proved
against the locked contract. Make ONE focused speedup. A change counts only if it proves.

**The gate** (`maracas/gate.py`, read it if you like) will check your copy after you stop. It rejects the round if:
- anything outside `lz4rt/src/*.rt` and `lz4rt/proofs/*.antt` changed (BUILD files, spec/, fuzz/, bench/, scripts/ and the gate are protected);
- lz4rt has an escape hatch (`unsafe`, `extern`, `asm`, `axiom`, starred clauses, …);
- `bazel build //spec/api:lz4 //fuzz/driver:driver` fails in a fresh output base;
- the proved driver differs from C lz4 on about 2 million fuzz inputs.
It then measures speed. Only a speedup of more than 1% becomes the new baseline.

**How to work:**
- Prove it: `bazel build //spec/api:lz4`. Exit 0 means proved. The fast trial is `bazel run //lz4rt:lz4rt.dev -- --only FN`, which gives no verdict but lists each goal.
  The first build in this sandbox proves the standard library and takes about 3 minutes. Later builds are incremental.
- Measure it: `bazel build //fuzz/driver:driver && scripts/bench.py --no-c --rounds 1 --driver "$(bazel info bazel-bin)/fuzz/driver/driver" --out /tmp/b.json`.
  Current accepted speed: {{BASELINE}}.
- Rattle docs: `third_party/rattle/rattle/docs/GUIDE.md`, `REFERENCE.md`, `skills/rattle/SKILL.md`, `skills/antt/SKILL.md`.
  How v0's proof is built: `lz4rt/proofs/`, read with `lz4rt/src/`. The spec is `spec/format/specs/Lz4.antt` and the contract is `spec/format/specs/Contract.antt`.
- lz4rt depends on `core` only (no `std`, no `alloc`; `lz4rt/BUILD.bazel` is protected), so it cannot allocate: no `Vec`, `Box` or `String`.
  It already decodes straight into `dst` with slice copies. Ideas: fewer bounds checks and branches in the hot loop, wider copies for
  short literals and matches, a faster path for long or overlapping matches, cheaper length fields. The proof has to follow the change.

**Earlier rounds** (idea → outcome); don't repeat a failure unless you know why it failed:
{{HISTORY}}

When you are done, whatever the outcome, end your last message with exactly two lines:
IDEA: <one line: what you changed>
RESULT: PROVED <your measured MB/s> | FAILED <why>
