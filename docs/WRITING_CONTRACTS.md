# Writing a contract the gate can hold an agent to

The gate proves that the code meets the contract. It cannot tell whether the contract says what you mean. Most of the
work, and all of the human review, goes into the contract.

## The shape
Use two crates. The implementation crate is editable; the contract crate is locked.

```
spec/api/src/lib.rt      the contract crate (locked): one wrapper per public function, with the clauses that matter
spec/...                 anything the contract refers to: a reference spec in AnTT, helper definitions
CRATE/src/*.rt           the implementation (editable): free to change, as long as the wrapper still proves
CRATE/proofs/*.antt      its proofs (editable)
```

The wrapper calls the implementation and restates the clauses you care about. A caller sees only a callee's
`ensures`, never its body. So the wrapper proves only if the implementation's own clauses imply the contract's.
In [hello-contract](../examples/hello-contract/spec/api/src/lib.rt):

```rattle
pub fn clamp(x: u32, lo: u32, hi: u32) -> u32
    requires { lo ≤ hi }
    ensures below { x < lo → result ≡ lo }
    ensures above { hi < x → result ≡ hi }
    ensures inside { (lo ≤ x) × (x ≤ hi) → result ≡ x }
{
    clamp::clamp(x, lo, hi)
}
```

## Rules of thumb
- **Pin the whole result.** Write `ensures` that leave one possible answer for each input. A contract that
  only bounds the result, like `lo ≤ result ≤ hi`, lets `clamp` return `lo` every time.
- **Name your clauses.** Then a failed proof names the clause, as in `goal returns-clause-above`, and a reviewer
  can read the contract one clause at a time.
- **Say what happens on failure.** LZ4's contract allows `Err` only if the block is invalid or its output is
  longer than `dst`. Without that clause, returning `Err` on every input would prove.
- **Keep `requires` minimal.** Every `requires` is a promise the caller must keep. A strong `requires` makes the
  contract hold only in cases you never meet. The gate never lets a change edit it, because it is locked.
- **Write a reference spec for anything with structure.** For a format, write the decoder as a plain definition in
  AnTT (`spec/format/specs/Lz4.antt`) and say `decode src ≡ some (take n dst)`. Don't list properties one by one.
  Then check the reference spec against an independent implementation. We compared the LZ4 spec with C lz4 on
  1,581 generated blocks, with 0 reverse diffs (`scripts/spec_vs_c.py`, `results/spec_vs_c.json`).
- **Say what you don't constrain.** The LZ4 contract says nothing about `dst` past the returned length, so proved
  code may write there. That is a limit to state, or to close with another clause.
- **Make it total.** Use `#![total]` on the contract crate, so a proof can't rest on code that never returns.
  Totality says nothing about how long it takes, though. See [THREAT_MODEL.md](THREAT_MODEL.md).

## Known ways a contract misleads
Rattle's threat model lists several. These two are the most common:

- **A pattern that binds instead of comparing.** `Some LIMIT` in a pattern is a new variable that matches any
  `Some`.
- **A clause about the wrong state.** In a clause, `dst.now` is the value on entry, and `dst.new` is the value on
  return.

## Before you lock it
1. Write fixtures that must fail: a behavior change, an edit to the spec, an unproved escape hatch. Run them through
   the gate. `examples/hello-contract` does this in `scripts/hello_contract.py`.
2. Ask someone, or an agent, to break the contract. Have them write an implementation that proves but does the
   wrong thing. Each one they find is a missing clause.
3. Run `maracas lock` and commit the spec and its lock together, in a change a human reviews. From then on, a
   change to the spec is a new human decision, never part of an agent's PR.
