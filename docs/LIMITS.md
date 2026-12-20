# Limits

What Maracas does not do, in one place. Receipts link here. Read it before relying on a green check.

## The proof
- **It covers the contract, nothing else.** A port is proved against `spec/`. If the contract leaves something out, the proof
  says nothing about it. A template's determinism theorem and trap refutations show the contract is not vacuous. They do not
  show it says what you meant: only reading the reference model does.
- **No bound on time, stack or memory.** A change can pass and still hang, or run out of stack, on one chosen input. The gate's
  policies block recursion and (with `deps_allowlist`) allocation, but not a long loop.
- **Bytes past the output.** A decoder contract fixes the first `n` bytes of `dst` on success. An implementation may write past
  them, and on error `dst` may hold anything.
- **Trusted, not proved:** Rattle's front end (source → MIR), which can miscompile some programs that still verify (Rattle's
  threat model), the AnTT checker, and the formal x86/Linux model the proofs end at. Not real hardware.
- **No guarantees about timing or side channels.**

## `maracas diff`
- **Evidence, not proof.** It covers the inputs it ran. Generators find what they are built to find. A difference behind a
  64-bit checksum, or after a long valid prefix, can stay hidden.
- **The classifier labels and the human decides.** A wrong classifier can hide a real difference inside a declared class. It
  is reviewed as part of the decision that declares the class.
- **The original runs under AddressSanitizer** by default, so a memory error in the original shows as a crash, not a quiet
  difference. Undefined behavior that ASan doesn't catch can still make the original's answers arbitrary.

## `maracas port`
- **C only, one function, byte-in/byte-out shapes** (the five templates). No I/O, threads, global state, callbacks,
  floating-point contracts, or interfaces outside the templates. P0 says no-go for those, with the reason.
- **One port per repository** in this version: the port lives at the repository root (`spec/`, the crate, `driver/`).
- **Agents write code; nothing an agent says is taken on trust.** The proof, the policies and `maracas diff` are re-run
  outside the sandbox. An agent can still waste its budget, or write a contract summary that reads better than the contract.
  Read the contract itself before approving it.
- **Source code goes to the model provider.** From P1 on, the repository's files (not those in `.maracasignore` or
  `.gitignore`) are sent to the provider of your Claude login. A secret scan (gitleaks) runs first and stops on any finding,
  but a scanner misses what it has no rule for.
- **The sandbox is a local unprivileged user** (`user:maracas-port`): no sudo, no git or cloud credentials, no access to your
  home, and no network (firewall rules by user id; the model client runs as you, not as it). It is not a VM: it shares the
  kernel and whatever the host exposes locally. The firewall rules do not survive a reboot; `maracas port` refuses to start
  without them. A container mode is not implemented in this version.
- **P5 (optimizing) is off** in this version. The optimizer loop of the LZ4 experiment (`agents/run.py`) is not wired into
  `maracas port`.
- **The port runs with your privileges** when `maracas diff` and the gate run its driver. The driver comes from the template;
  the crate it calls is proved code with no escape hatches, built by the gate, but a model wrote it (docs/THREAT_MODEL.md).
  So did a P4 classifier, which runs only after a human accepts the decision that shows it.
- **`maracas diff` is only as good as its inputs.** With no `generator` of valid inputs, random and mutated bytes rarely
  reach deep paths. In the LZ4-from-scratch validation they never built a block with offset 0 or a late match, so those
  divergences went untested and undeclared (`results/port_validation.json`). For a format decoder, give P1 or the config a generator.

## Decisions
- `answered_by = "human"` records that someone ran `maracas decide`. Maracas can't tell a person from a script. The decision
  files are protected paths for the gate, and agents' sandboxes never copy them back.

## The LZ4 experiment
- One machine, one corpus, one run: its speed figures are not a general benchmark.
- The red-team agent ran mostly on a fallback model (README). A stronger attacker may find more.
- Rattle is an unmaintained research preview. Treat Maracas as research, not a production tool.
