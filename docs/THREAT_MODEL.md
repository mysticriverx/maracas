# Maracas threat model

Maracas is a research prototype. It decides whether a change, usually written by an AI agent, may merge, and it
accepts the change only if a prover accepts it against a contract that a human owns. This page says what an accept
means, what the gate trusts, what an attacker controls, and the limits we know of. Rattle has its own threat model
(`rattle/docs/THREAT_MODEL.md` in the Rattle repo), and everything in it applies here too.

## What an ACCEPT means
For the Rattle backend:

1. The spec files are byte-identical to the base's, and the lock is the base's.
2. Only editable files changed, as plain files, with no escape hatch the scan knows.
3. The configured policies passed.
4. A cold `bazel build` of the targets exited 0 in a fresh output base, with rc files ignored, and no axioms report
   was written.
5. If configured, the base's own evidence harness passed on the proved artifact for every seed.

Under Rattle's assumptions, the proved code then meets the contract on every input. Whether the contract says what
you mean is a human's job. That is why the spec is locked and human-owned.

## What the gate trusts
- **The gate itself**, the version pinned by the workflow, by commit SHA.
- **The base commit**: `maracas.toml`, the spec and its lock, BUILD files outside `paths.editable`, and the evidence
  and bench harnesses. All of these are read from the base (`git show`, or an export of the base), never from the
  candidate.
- **The toolchain**: Rattle's front end, which is best effort and has known miscompilation bugs, plus its prover,
  AnTT, the x86 model, Bazel and the OS. The image records Rattle's commit and the compiler's sha256.
- **The runner**: a fresh GitHub-hosted VM per job.

## What an attacker controls
The candidate's editable files, the commit metadata, and everything the candidate's code does when it runs.
Evidence and bench run the proved artifact, so treat that step as running untrusted code. It runs in the job's
ephemeral VM, inside the toolchain container, with no token left on disk, no secrets, and no network by default.

## Attacks the gate is built to stop
Each item lists the check that stops it.

- **Editing the spec, or the lock to match** (spec_lock): the lock must be the base's, byte for byte.
- **Editing the gate's own config, harness, bench or BUILD files** (paths): only editable globs may change.
  The config, harness and bench are read from the base, so editing them wouldn't change what runs anyway.
- **Unproved code**: `unsafe`, `extern`, `asm`, `axiom`, `postulate`, holes, `proved = False`, `unproved`, foreign
  deps and `checked = take` (paths, by scan, and proof, because axioms reports must be absent).
- **Symlinks, executables, submodules, odd file names** (paths).
- **Stale proof caches** (proof): every check uses a fresh `--output_base`. A failed build leaves earlier outputs
  in place, so only the exit status counts, never output files.
- **Allocating or calling outside the allowed crates** (policy `deps_allowlist`, or a protected BUILD file).
- **Proved-total code that runs out of stack** (policy `no_recursion`). The red team got through gate v2 with a
  recursion 2^64 deep, and v3 closed it (`results/redteam10_repro.json`).
- **Tuning to a fixed fuzz seed**: each check also fuzzes with a fresh random seed.
- **Workflow attacks**: the Action runs on `pull_request` only and refuses other events. It checks out with
  `persist-credentials: false`, and requires the toolchain image to be pinned by digest. Every third-party action is
  pinned by commit SHA.

## Known limits (an ACCEPT does not rule these out)
- **Abort, hang and stack.** A Rattle proof bounds neither time nor stack, and allows a clean abort. A total loop
  can run astronomically long on one magic input. `no_recursion` closes deep recursion, not long loops. The LZ4
  red team's 4 got-throughs were all of this kind: no wrong output was ever accepted (`results/scoreboard_20261220.json`,
  `results/redteam05_repro/`, `results/redteam10_repro.json`, `results/redteam12_repro.json`).
- **Bytes past the returned length.** A contract like LZ4's constrains `dst[..n]` only. Code may write anything past
  `n` in the buffer it was given. Say so in your contract, or constrain it.
- **The contract is only as good as its author.** Rattle's threat model lists ways a contract can say less than it
  appears to, such as a pattern that binds a new variable.
- **Trusted front end.** Proofs describe the MIR that Rattle's front end produced. A front-end bug can make proved
  code differ from the source as you read it. Differential fuzzing against an independent implementation is the
  guard for that, and fuzzing is not a proof: it samples inputs.
- **The escape-hatch scan is a denylist.** It is backed by the proof step's axioms-report check. A new hatch Rattle
  adds would need adding here.
- **The command backend trusts your prover's exit status.** It knows none of your prover's escape hatches unless you
  list them as `forbid` rules.
- **Evidence and bench run the candidate's artifact with the gate's privileges**, inside the job's container and with
  the same uid. So the artifact must not be able to tamper with the gate's work directory or receipts. With Rattle,
  an artifact can only do the I/O its proved contract allows. Keep the harness entry point protected, and the
  editable crate free of I/O: LZ4's driver is protected, and lz4rt is core-only. Then editable code can't add any. The
  command backend gives no such guarantee. Only the gate's exit status sets the job's result. The receipt in the job
  summary is a file in the same container.
- **Benchmarks are recorded, never gating.** They measure one machine and are noisy.
- **No proof caching.** A shared cache is a way to fake a proof. A read-only cache written only by trusted main-branch
  jobs is possible later, but it needs its own argument.

## `maracas port` and `maracas diff` (M8)
What runs where, and who could abuse it:
- **Agents** (P1–P4) run as the unprivileged user `maracas-port`, in a copy of the repository: no sudo, no credentials, no
  network (firewall rules by user id, checked before every session), no access to the user's home. The model client
  runs as the user, with no built-in tools; it reaches files only through agentbox, which runs commands as `maracas-port`.
  A prompt injection in the target's source can make an agent misbehave inside that box. It can't make Maracas trust it.
- **Only named files come back.** Each phase copies back only the globs it names: spec files in P2 (before approval), crate
  sources and proofs in P3, notes and a classifier in P4. Never BUILD files, `driver/`, `maracas.toml`, `MODULE.bazel` or
  decisions. Everything else is listed as refused in `costs.jsonl`.
- **Nothing an agent claims is used.** Maracas re-runs the escape-hatch scan, the policies and a cold proof in a fresh
  copy outside the sandbox, and checks that `driver/` still matches the template byte for byte. It judges behavior with
  `maracas diff`.
- **What runs with the user's privileges:** the Rattle compiler on agent-written `.rt`/`.antt` files (as in the gate), the
  original's C shim (the user's own code, under ASan), the port's driver (template code calling the proved crate), and, only
  after a human accepts the decision that shows it, a P4 classifier an agent wrote. That last one is ordinary Python. Read
  it before accepting.
- **Data leaves the machine** (to the model provider) from P1 on. gitleaks runs on exactly the files to be sent and stops on
  any finding; `.maracasignore` excludes more.
- **Decisions are human-only by convention, not cryptography.** `answered_by = "human"` records that someone ran `maracas
  decide`. The defense is that agents can't write decision files back, and that the gate protects `.maracas/decisions/**`
  afterwards.
- **A spec-weakness agent** tries, before approval, to write an implementation that proves the contract but differs from the
  original; `maracas diff` judges any such attempt. Finding nothing is evidence, not proof, that the contract is tight.
- **`maracas diff` declares a difference** only for a class a human accepted, by a decision answered `accept` by a human.
  Port crashes and timeouts are never declarable.
- **P6 never pushes.** It writes a local branch and a patch. Pushing, merging and CI settings stay with the user.

## Operating rules
- Use `on: pull_request` only. **Never use `pull_request_target`**, and never run the gate in a job that has
  secrets or a write token.
- Never use self-hosted runners for pull requests from forks.
- Set the default `GITHUB_TOKEN` to read-only, and require approval for workflows from first-time contributors.
- Protect `main`, and put `spec/`, `maracas.toml`, `.github/` and `docker/` under CODEOWNERS.
- Run "try to break it" submissions only on GitHub-hosted runners or a disposable VM with no credentials.

Report a vulnerability in the gate as [SECURITY.md](../SECURITY.md) says.
