# `maracas diff`: the original against the port

The proof says the port meets its contract. `maracas diff` checks something else: that the port behaves like the original on
the inputs it tries. It runs both on the same generated inputs and compares accept/reject and output bytes. Each difference is
either **declared** (a human decision said the contract differs from the original here) or **undeclared**. The exit status is 0
iff there are no undeclared differences.

```sh
maracas diff [--budget N] [--time SECONDS] [--seed S]... [--ci | --nightly] [--port PROGRAM] [--out FILE] [--label L]
```

- `--budget N`: inputs per seed (default `[diff] inputs`; `--ci` uses `ci_inputs`, `--nightly` uses `nightly_inputs`).
- `--seed S`: a number or `fresh` (a random seed, recorded in the report); repeatable. Default `[diff] seeds`.
- `--time SECONDS`: stop submitting work after this long; the report says how many inputs ran.
- `--port PROGRAM`: the port's batch program. Default: `bazel build` of `[diff.port] bazel_target`.

This is evidence, not proof: it covers the inputs it ran and nothing else (docs/LIMITS.md).

## What runs

Each input becomes one or more **records**: `(capacity, bytes)`. The capacity is the output buffer size. By default it is
adaptive: a large one, the exact output length the original reports, one byte less, and sometimes a random one. That is how
capacity-dependent behavior shows up (LZ4's did, `results/capdep_probe.txt`). Records go to both sides in batches. Each side
answers per record: accept with output bytes, reject, crash, or timeout.

### Adapters

| adapter | for | how |
|---|---|---|
| `cshim` | a C function | Maracas writes a small C program around one call, compiles it with your sources (AddressSanitizer on by default), and runs records through it. Keys: `sources`, `include`, `headers`, `cflags`, `ldflags`, `cc`, `sanitize`, `call` (a C expression over `src`, `len`, `dst`, `cap`, `olen`), `ok` (a condition on `r`, the call's value; default `r == 0`) and `n` (the output length; default `olen`). |
| `batch` | a program that speaks the batch protocol | `run = "{artifact} batch {in} {out}"`. A port's proved driver (from the template, `driver/`) is one. |
| `cli` | any command | One process per record: stdin is the input, `{cap}` and `{len}` are substituted, exit 0 = accept (stdout = output), 1–125 = reject, a signal = crash. Slow; for anything that is not C. |

**Batch protocol.** IN: records `cap:u32le len:u32le src[len]`. OUT: per record `ok:u32le n:u32le out[n]` (ok = 1 accept,
0 reject). On a crash or timeout, the runner bisects the batch to find the record that caused it.

### Inputs

`[diff] mix` sets the share of each kind (default `random 0.2, mutated 0.5, valid 0.3`):
- **random**: random bytes, with a length drawn log-uniformly up to `max_input`.
- **mutated**: corpus files (`corpus` globs) and valid inputs, changed by one or more of ten mutations: bit flip, boundary byte, truncate, extend, splice with another valid input, delete a range, insert, duplicate a range, a run of 0xFF or 0x00 (length fields), swap two bytes.
- **valid**: inputs from your `generator` command (`{seed} {count} {out}`, writing `len:u32le data` records). For a decoder, that is your encoder's output. Without one, mutated corpus files take its share.

Every input depends only on the seed and its index, so a seed reproduces its inputs. The report records the seeds used,
including the one `fresh` drew.

### Declaring a difference

```toml
[diff]
classifier = "python3 tools/classify.py {in} {orig} {out}"   # labels each differing record with class names

[diff.allow.end_rules]
kind = "orig_accept_port_reject"     # or orig_reject_port_accept, bytes_differ, orig_crash, orig_timeout
class = "end_rules"                  # a class name the classifier gives
decision = "lz4-end-rules"           # .maracas/decisions/lz4-end-rules.md, answered `accept` by a human
```

A difference is declared only if the classifier gives a class that a `[diff.allow]` entry names for that kind, **and** that
entry's decision is answered `accept` by a human. Otherwise it is undeclared, and so is everything the classifier can't
explain. The classifier only labels: it decides nothing, and a human reviews it as part of the decision. Crashes and timeouts
of the port (`port_crash`, `port_timeout`) are never declarable.

### Report

`results/diff/<label>.json` (or `--out`) has the inputs, records, outcome counts, declared counts by `kind:class`, undeclared
counts by class, wall time, and **minimized counterexamples** (the first 5 undeclared, `[diff] minimize`): delta debugging shrinks each undeclared difference to
a small input that still shows it, with both sides' answers.

## LZ4: the M3 result, reproduced

With the config in [`maracas.toml`](../maracas.toml) (`cshim` around `LZ4_decompress_safe` of lz4 v1.11.1, the proved driver,
`fuzz/classify_lz4.py`, `fuzz/gen_valid_lz4.py`) and the M3 and M5 seeds 20261220 and 20261221:
64,004,778 inputs, 123,283,854 records, **0 undeclared**; declared C-only accepts: end rules 64,559, offset 0 124,878, both
5,060 (`results/diff/lz4_m3_seeds.json`). The two allow entries cite the human's M1 decisions, recorded as
`.maracas/decisions/lz4-end-rules.md` and `lz4-offset0.md`.

These are the same seed values as M3 (`results/fuzz_m3.json`, 32,001,140 inputs, 0 diffs) and the M5 run
(`results/fuzz_m5_final.json`), not the same inputs. `maracas diff` has its own generic generators, so its class counts differ
from the C harness's. It is also slower: 743.2 s here (`results/diff/lz4_m3_seeds.json`) against 88.8 s for M3's 32M inputs
(`results/fuzz_m3.json`), because it generates in Python.
