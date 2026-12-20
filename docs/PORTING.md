# Porting a C function with `maracas port`

`maracas port` takes one C function and gives you a Rattle port of it. The port is proved against a contract that you approve,
and checked against the original on generated inputs. You also get CI files that keep both true on every later change. You make
the calls that decide what "correct" means. Agents write the contract draft, the code and the proofs, and Maracas re-checks
all of it. **Experimental:** read [LIMITS.md](LIMITS.md) first.

What fits (P0 checks): C, one function with a byte-in/byte-out shape (a decoder, parser, validator, pure function, or an
encoder/decoder pair; see [templates/](../templates/README.md)), no I/O, threads, global state or callbacks.

**Data disclosure.** From P1 on, your repository's files (not those in `.maracasignore` or `.gitignore`) are sent to the model
provider of your Claude login. gitleaks scans them first and stops on any finding.

## From clone to a green pipeline

1. **A machine.** x86-64 Linux with AVX2 and 32 GiB of memory or more, sudo, and Python 3.11 or newer. Rattle needs this
   ([Rattle's README](https://github.com/anthropics/rattle)).
2. **Rattle, built from source.** Clone it into `~/rattle-src/rattle`, check out the pinned commit and bootstrap it
   (`docs/QUICKSTART.md` has the commands; it takes hours the first time).
3. **Maracas.** `git clone` this repository, then `pip install -e .` in it (editable, so `maracas port` finds
   `templates/`; or set `MARACAS_TEMPLATES`). Install gitleaks and Claude Code, then log in to Claude Code.
4. **Warm the build cache once.** Build one template, so that the offline sandbox has Rattle's Bazel modules:
   `cp -r templates/validator /tmp/t && ln -s ~/rattle-src /tmp/t/third_party && (cd /tmp/t && bazel build //spec/api //driver)`.
5. **The sandbox.** `scripts/port_sandbox_setup.sh ~/rattle-src` creates the unprivileged user `maracas-port`. The user has no sudo, no
   credentials and no network, and gets a read-only toolchain in `/opt/maracas`. Run it again after a reboot: the firewall
   rule does not persist, and `maracas port` refuses to start without it.
6. **Assess.** In your repository: `maracas assess src/thing.c:thing_decode`. It is free and static, and it says GO or NO-GO
   with the reasons and the contract template. On NO-GO it lists narrower functions that fit.
7. **Start the port.** `maracas port src/thing.c:thing_decode --name thing --rattle ~/rattle-src --gitleaks $(which gitleaks)
   --budget 60`. `--budget` caps the model spend in USD for the whole port; each phase also has a cap. Add
   `--notify 'your-script'` to get a message when Maracas needs you.
8. **Answer P0 and the quirks.** `maracas decisions -v` shows what is open, with evidence and a recommendation. Answer with
   `maracas decide ID OPTION [--note ...]`, then `maracas port --resume thing`. For each quirk P1 found (behavior that depends
   on buffer size, inputs the format calls invalid but the code accepts, and so on), you choose: match the original, follow
   the documented format and declare the difference, or reject.
9. **Approve the contract.** This is the important one. Read `spec/format/specs/Ref.antt` (the reference model), the
   contract, and `.maracas/port/thing/p2/CONTRACT.md` (a summary, the decisions it encodes, what it does not cover, and
   whether a spec-weakness agent found a wrong implementation that still proves). Approve, or `revise --note "what to
   change"`. Approval locks `spec/` (`spec/SPEC.lock`).
10. **Wait for the proof and the diff.** P3 writes and proves the port, with the proof re-run here from cold. P4 runs `maracas
    diff`. Each undeclared difference is triaged into a spec gap (back to step 9), an intended difference (your decision;
    the classifier that labels it is shown to you), or an adapter fix. A phase that runs out of budget asks you to raise it or
    stop.
11. **Review the proposed guard.** P6 leaves a local branch `maracas/port-thing` and `.maracas/port/thing/guard.patch`. They
    hold the port, the contract and lock, your decisions, `maracas.toml`, `MARACAS.md`, CI files (GitHub and GitLab) and
    CODEOWNERS. Nothing is pushed or merged.
12. **Fill in the CI placeholders.** In `.github/workflows/maracas*.yml` (or `.gitlab/maracas.gitlab-ci.yml`), set
    `GATE_SHA` to a full commit sha of Maracas. In CODEOWNERS, set the owner handle. Then set the
    repository variable `MARACAS_TOOLCHAIN_IMAGE` to the toolchain image, pinned by digest (`docs/QUICKSTART.md`).
13. **Merge the branch yourself**, then push.
14. **Check it is green**: open a pull request that changes a comment in the port. The gate re-proves it from cold, runs the
    CI diff and posts a receipt in the job summary.
15. **Check it goes red**: open one that changes the port's behavior (for example, accept one more input). The proof fails,
    or the diff finds the difference, and the gate rejects it. From here on, every change to the port gets the same check.

## Where things are

| | |
|---|---|
| `.maracas/port/<name>/state.json` | phase, budget and spend per phase, every agent run, events |
| `.maracas/port/<name>/costs.jsonl` | one line per agent session: cost, time, model, files copied back and refused |
| `.maracas/port/<name>/report.json` | the summary: decisions asked, cost, wall time per phase, proof, diff |
| `.maracas/port/<name>/logs/` | each agent's transcript summary and tool log |
| `.maracas/decisions/` | every decision and its answer ([DECISIONS.md](DECISIONS.md)) |

## How it stays honest

- Agents run as `maracas-port` in a copy of your repository, with no network of their own (the model client runs as you)
  and no credentials. Only the files their phase names are copied back: never `spec/` after approval, never BUILD files,
  `driver/`, `maracas.toml` or decisions.
- Nothing an agent says is trusted. Maracas re-runs the escape-hatch scan, the policies (no recursion, an allowlist of
  dependencies) and a cold proof outside the sandbox, and judges behavior with `maracas diff`.
- Every choice that changes what "correct" means is yours, in a file, in the repository ([DECISIONS.md](DECISIONS.md)).

## Without `maracas port`

You can do the same by hand. Copy a template (`templates/<shape>/`), write the reference model and contract, prove it, write
the implementation, configure `[diff]` ([DIFF.md](DIFF.md)), and run `maracas lock`, `maracas check` and `maracas ci install`.
[WRITING_CONTRACTS.md](WRITING_CONTRACTS.md) explains contracts.
