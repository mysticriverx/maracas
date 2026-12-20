# `maracas.toml` reference

The gate reads `maracas.toml` from the **base** commit (`git show BASE:maracas.toml`), never from the change under
review. A pull request can't change which checks run, what counts as editable, or which commands run, because its
own copy of this file is never read. A change to `maracas.toml` itself is refused unless the file is in
`paths.editable`, which it should never be.

Unknown sections and keys are errors, so a typo can't silently turn a check off. Every command named here runs
without a shell. Its tokens are split once, then `{placeholders}` are filled in.

Two working examples: [`examples/hello-contract/maracas.toml`](../examples/hello-contract/maracas.toml) (the
smallest setup) and [`maracas.toml`](../maracas.toml) (the LZ4 experiment, with evidence and bench).

## `[gate]`
| key | type | meaning |
|---|---|---|
| `base` | string | Default base ref when `--base` isn't given (default `main`). The Action always passes the PR's base SHA. |
| `links` | list of paths | Paths linked from the gate's own checkout into each tree it builds, e.g. `third_party` holding the Rattle toolchain. A candidate that has one of these paths is refused. |
| `keep_artifacts` | path | Copy the proved artifact of each accepted commit to `PATH/<commit>`. |
| `name` | string | A label, for receipts. |

## `[spec]` (required)
| key | type | meaning |
|---|---|---|
| `paths` | globs | The human-owned contract and everything it depends on. |
| `lock` | path | The lock file: one `sha256  path` line per file under `paths`, sorted bytewise (the `sha256sum` format). Write it with `maracas lock`, in a commit a human reviews. |

The `spec_lock` check passes only if the candidate's lock equals the base's byte for byte, and every spec file
matches it. Adding, removing or changing a spec file fails, and so does rewriting the lock to match.

## `[paths]` (required)
| key | type | meaning |
|---|---|---|
| `editable` | globs | The only files a change may add, modify or delete. Everything else is protected. |
| `protected` | globs | Documentation only. Anything not editable is already protected. |

Globs: `*` and `?` stay within one path segment, and `**` spans segments. Changed files must be regular files
(mode 100644): no symlinks, executables or submodules. Names are limited to letters, digits, `_`, `.`, `-` and `/`.

## `[proof]` (required)
| key | type | meaning |
|---|---|---|
| `backend` | `"rattle"` or `"command"` | |
| `targets` | Bazel labels | rattle: the targets to build. Build your contract crate, which depends on the implementation. |
| `verdict` | path under bazel-bin | rattle: a verdict file that must exist after the build, e.g. for an executable target. |
| `axioms_absent` | paths under bazel-bin | rattle: extra `.verdict.axioms` reports that must not exist. Each target's own report is always checked. |
| `artifact` | path | A proved file handed to evidence and bench as `{artifact}`, under bazel-bin (rattle) or the tree (command). |
| `scan` | globs | Files scanned for escape hatches (default: `paths.editable`). |
| `run` | string | command: the prover command, run in the candidate's tree; exit 0 means proved. |
| `timeout_minutes` | number | Default 120. |
| `fresh_output_base` | bool | rattle: always true. `false` is an error, since a stale proof cache can fake a proof. |

**rattle** runs `bazel --ignore_all_rc_files --output_base=<fresh> build …` with network off in the sandbox. It
passes only on exit status 0, never on output files alone, because a failed build leaves earlier outputs in place.
It refuses these escape hatches in scanned files:

- In `.rt` files: `unsafe`, `extern`, `asm`, `requires *`, `ensures *`, `#![dialect`, `#[unconfined]`, `include!`,
  `#[path]`, `no_core`, `no_std`, `#[no_mangle]` and `std::process`.
- In `.antt` files: `axiom`, `postulate`, holes `{!` and `Prim.Axiom`.
- In BUILD files: `unproved`, `proved = False`, `axioms =`, `cc_deps`, `rust_deps`, `rattle_join`,
  `rattle_exports` and `checked = take`.

**command** knows nothing about your prover's escape hatches (Verus `assume`, Dafny `{:axiom}`, Lean `sorry`).
Add them as `[policy] forbid` rules.

## `[policy]` (optional)
| key | form | meaning |
|---|---|---|
| `no_recursion` | `{ crate = "NAME" }` or `{ files = [globs] }` | The call graph has no cycle, and every `fn` is top-level. A mention of a function's name counts as a call. Rattle's verdict bounds neither stack nor time, so a total recursion 2^64 deep proves and still hangs. |
| `deps_allowlist` | `{ crate = "NAME", allow = ["target", ...] }` | The crate's BUILD `deps` name only these targets. Rattle adds `core` itself. |
| `forbid` | `[{ pattern = "regex", files = [globs], message = "why" }]` | No match in the files. Use it for a prover's escape hatches. |

## `[evidence]` (optional)
An independent check against an oracle, such as differential fuzzing or a test suite. It runs **in a fresh export
of the base commit**, so the harness is the base's, and is pointed at the candidate's proved `{artifact}`.

| key | type | meaning |
|---|---|---|
| `run` | string | Command. Placeholders: `{artifact}`, `{seed}`, `{out}`, `{shards}`, `{per_shard}`, `{per_seed}`. It must write JSON to `{out}`. |
| `pass` | string | `KEY OP NUMBER` over that JSON, e.g. `diffs == 0`. `OP` is one of `== != < <= > >=`. It is never evaluated as code, and a missing key fails. |
| `seeds` | list | One run per entry. `"fresh"` is a random seed per check, so a change can't be tuned to a fixed seed. |
| `name` | string | The check's name in receipts (default `evidence`). |
| `timeout_minutes` | number | Default 60. |

## `[bench]` (optional, recorded, never gating)
| key | type | meaning |
|---|---|---|
| `run` | string | Command, as for evidence. Placeholders: `{artifact}`, `{out}`, `{bench_rounds}`. |
| `metric` | dotted key | The number compared with the previous one, as a delta in percent. |
| `report` | table | Extra numbers for the receipt: `name = "dotted.key"`. `mbps` fills the receipt's headline. |
| `baseline` | path | The previous result (a bench JSON or a receipt), unless `--prev-bench` is given. |

## Receipts
`maracas check` writes `ID.json`, `ID.md` and, for rattle, `ID.proof.log`. Absolute paths of the work directory
and repo, the home directory, the user name and the host name are replaced by `<work>`, `<repo>`, `~`, `<user>`
and `<host>`. A receipt records the base, candidate and gate commits, the sha256 of the config and the lock, and
each check's result and time.
