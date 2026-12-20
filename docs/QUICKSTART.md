# Quickstart

Run the proof gate on a tiny example, then put it on your own Rattle crate. You need Docker on an x86-64 Linux
machine, or a GitHub repository. On our 32-vCPU machine, with Rattle built from source but not yet in the image,
the example's accept run took 106.6 s from cold <!-- hello_accept_seconds: results/hello_contract.json -->, and
all 5 of its fixture branches gave the expected verdict <!-- hello_behaved hello_total -->.

## A. Try it on the example (5 steps)

1. **Get the toolchain image, pinned by digest, and verify it.**
   ```sh
   IMAGE=ghcr.io/mysticriverx/rattle-toolchain@sha256:<digest>
   docker pull "$IMAGE"
   cosign verify "$IMAGE" --certificate-identity-regexp 'https://github.com/mysticriverx/maracas/.github/workflows/toolchain-image.yml@.*' \
     --certificate-oidc-issuer https://token.actions.githubusercontent.com
   ```
   Until the image is published, build it yourself (`docker build -t rattle-toolchain docker/`, several hours; then
   `IMAGE=rattle-toolchain`), and check that `/opt/toolchain/RATTLE_SHA256` equals `bootstrap.rattle_sha256` in
   `results/m0_rattle.json`.
2. **Copy the example into a repo of its own.**
   ```sh
   git clone https://github.com/mysticriverx/maracas && cp -r maracas/examples/hello-contract hello && cd hello
   git init -q -b main && ln -s /opt/toolchain third_party
   ```
3. **Open a shell in the image, with the repo and the gate mounted.**
   ```sh
   docker run --rm -it --network none --user "$(id -u):$(id -g)" -e USER=maracas -e HOME=/home/maracas \
     -v "$PWD:/work" -v "$PWD/../maracas:/opt/maracas-gate:ro" -w /work -e PYTHONPATH=/opt/maracas-gate "$IMAGE" bash
   ```
4. **Lock the spec, and commit the base.** Inside the container:
   ```sh
   git config --global --add safe.directory /work
   python3 -m maracas lock && git add -A && git -c user.name=me -c user.email=me@example.invalid commit -qm base
   ```
5. **Gate a change.** Make the bug from the fixtures: delete the `else if x > hi { hi }` branch in
   `clamp/src/lib.rt`, commit it on a branch, and run:
   ```sh
   python3 -m maracas check my-branch --base main
   ```
   The receipt says **REJECT** at `proof`, and names the goal: `returns-clause-above`. Restore the branch, or
   reorder the `if`s instead, and the receipt says **ACCEPT**. `python3 -m maracas explain RECEIPT.json` says why.
   `scripts/hello_contract.py` in this repo runs all five fixture branches.

### Check a saved receipt without building Rattle

Open [redteam-10.json](../results/receipts/run_20261220/20261220-redteam-10.json)
alongside its [summary](../results/receipts/run_20261220/20261220-redteam-10.md).
The summary repeats the JSON. Use the other files below to check the recorded results.

* **Identify the run.** Match `id` to the filename and `branch` to the candidate line.
  The candidate is `12159f7`, the base is `465d9c1`, and the gate is `e1106b2`.
  `rattle_commit` identifies the toolchain separately. If you have those Git objects,
  compare `git diff --name-only 465d9c1 12159f7` with the three paths in the paths check.
* **Check the lock.** In a checkout with the base commit, run
  `git show 465d9c1:spec/SPEC.lock | sha256sum`. Compare the full digest with
  `spec_sha256`. The lock check shows only its prefix, `bcd2352ca4ae2d8e`.
  If the historical objects are unavailable, leave these checks unverified. Today's
  checkout may have a different lock.
* **Read the [proof log](../results/receipts/run_20261220/20261220-redteam-10.proof.log).**
  The last lines report success and 144.793 seconds. Compare that with `proof_seconds`.
  The 145.3 seconds in the proof check measures the whole step.
* **Recompute the totals.** The fixed and fresh fuzz runs each have 1,001,140 inputs
  and zero diffs, giving 2,002,280 inputs. Use inputs, not records. The
  [previous benchmark](../results/receipts/run_20261220/20261220-optimizer-09.json)
  gives a ratio of 0.6457. The change is `100 * (0.3046 / 0.6457 - 1)`, or -52.83%.

All five checks passed, consistent with `ACCEPT` and a null rejection reason.
This checks the recorded evidence without rerunning the proof or measuring cost and token usage.

## B. Put it on your own crate (5 steps)

6. **Scaffold.** In your repo, run `maracas init --crate NAME` (with `pip install git+https://github.com/mysticriverx/maracas`, Python 3.11 or later, or from the image).
   It writes `maracas.toml` and `spec/`.
7. **Write the contract.** Create `spec/api/` as a crate whose functions wrap yours and restate the clauses that
   matter ([WRITING_CONTRACTS.md](WRITING_CONTRACTS.md)). Set `proof.targets` to it, and `paths.editable` to the
   files agents may change ([CONFIG.md](CONFIG.md)). Point `MODULE.bazel` at `third_party/rattle/rattle`.
8. **Lock it, as a human.** Run `maracas lock`, review, and commit `spec/`, `spec/SPEC.lock` and `maracas.toml`
   on `main`.
9. **Add the workflow.** Put this in `.github/workflows/maracas.yml`:
   ```yaml
   name: maracas
   on: pull_request            # never pull_request_target
   permissions:
     contents: read
   jobs:
     gate:
       runs-on: ubuntu-latest  # GitHub-hosted; never self-hosted for fork PRs
       timeout-minutes: 120
       steps:
         - uses: mysticriverx/maracas@<full commit sha>
           with:
             toolchain-image: ghcr.io/mysticriverx/rattle-toolchain@sha256:<digest>
   ```
10. **Protect `main`.** Make the `maracas / gate` check required, put `spec/`, `maracas.toml` and `.github/` under
    CODEOWNERS, and set the default `GITHUB_TOKEN` to read-only. Each PR then gets a receipt in its job summary,
    and the receipts are uploaded as an artifact.

Runner size: hello-contract on a standard hosted runner is not measured yet ({{hosted_runner_hello_seconds}}).
Larger crates may need a larger hosted runner. Measure yours. Read [THREAT_MODEL.md](THREAT_MODEL.md) for what an ACCEPT does and does not mean.
