# Decisions: what Maracas asks a human, and how

Some choices in a port aren't technical. They decide what "correct" means, or what it costs. Maracas never makes those. It
writes each one down as a **decision**, stops if the decision blocks the next step, and continues once a person answers.

## Where they live

One file per decision: `.maracas/decisions/<id>.md`. It has TOML front matter between `+++` lines, then a free-text body
with the evidence. The files belong in the repository, so the history of the contract (what was asked, what was answered,
when, by whom) is reviewable like code. `maracas.toml` should list `.maracas/decisions/**` under `protected`, so an agent's
change can't edit them.

```toml
+++
id = "lz4-offset0"
phase = "P1"
kind = "accept-divergence"
blocking = true
human_only = true
question = "C lz4 accepts offset 0 and zero-fills the match; the format doc calls offset 0 invalid. Reject offset 0 in the spec, ...?"
options = [{ key = "accept", label = "spec follows the doc; declare the divergence" }, { key = "match", label = "spec matches C" }]
recommendation = "accept"
evidence = ["results/capdep_probe.txt", "results/spec_vs_c.json"]
cost_so_far = 0.0
status = "answered"
answer = "accept"
answered_by = "human"
...
+++
Evidence: ...
```

## Commands

```sh
maracas decisions            # open decisions, blocking ones first; --all for answered ones too; -v for bodies
maracas decide ID OPTION [--note TEXT]
maracas port --resume NAME   # carry on after answering
```

A port that reaches a blocking decision stops and prints one line per open decision, with the recommendation. Set
`--notify CMD` (or `[port] notify`) to run a command when one opens. It gets `$MARACAS_DECISION` and `$MARACAS_QUESTION`,
so a script can send you a message.

## Always a human

These kinds can only be answered by a human (`human_only = true`). `maracas decide` records `answered_by = "human"`, and
nothing in Maracas answers them by itself:

| kind | when |
|---|---|
| `proceed` | P0: port this function, narrow to another, or stop |
| `accept-divergence` | P1 quirks (match the original, follow the documented format, or reject), and P4 differences an agent calls intended |
| `contract-approval` | P2: the contract, with its plain-language summary, line count, the decisions it encodes, what it does not cover, and the spec-weakness result. Approval locks it (`spec/SPEC.lock`) |
| `weaken-contract` | P4: a spec gap; the contract goes back to P2 and needs a new approval |
| `interface-change` | the public function's signature would change |
| `narrow-scope` | porting less than asked |
| `raise-budget` | a phase or the whole port hit its budget cap |
| `protected-paths` | a change to a protected file (the diff adapter in `maracas.toml`, for example) |

## Agents decide

How to implement and how to prove: algorithm, loop structure, invariants, helper lemmas, test inputs, probes. These are
checked, not trusted. The proof and `maracas diff` judge the result, whoever wrote it.

## Honest limits

- `answered_by = "human"` records who ran `maracas decide`. Maracas can't tell a person at a keyboard from a script that runs
  the command. The protections: agents work in a sandbox copy, and only the files their phase names are copied
  back, never decision files; and the gate protects `.maracas/decisions/**` in every later change.
- A decision is only as good as its evidence. The body links the probes, diff reports and summaries it rests on. Read them,
  not just the recommendation.
