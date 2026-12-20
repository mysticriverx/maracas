# Contract templates

Five shapes of contract, each a small repo that proves as it is: a reference model and a contract (`spec/format/specs/`), the checks
of the contract itself (`spec/format/proofs/Contract.antt`), the public function (`spec/api/`), and a worked example
implementation (`worked/`). `maracas port` starts P2 from one of these. You can also copy one by hand (docs/PORTING.md).

| Template | Shape | Worked example | Contract says |
|---|---|---|---|
| `decoder` | bytes in, bytes into a caller's buffer | hex | `Ok(n)` iff the input is valid and its output fits; then `dst` starts with exactly the reference output |
| `parser` | bytes in, a value or an error | decimal `u32` | the result is exactly `reference(input)`, `None` for exactly the malformed inputs |
| `validator` | bytes in, a yes/no | ASCII | the answer is exactly `reference(input)` |
| `pure` | integers in, an integer out | clamp | on the domain (`requires`), the result is exactly `reference(args)` |
| `roundtrip` | an encoder and a decoder | hex both ways | the encoder writes exactly the reference encoding, the decoder is the `decoder` contract, and `decode(encode(x)) = x` is proved for the spec |

Every template proves, in `spec/format/proofs/Contract.antt`:

- **Determinism** (`determined`): two results that meet the contract are the same result. The contract leaves an implementation no choice.
  For the decoder this says the same `Ok n` and the same first `n` bytes for buffers of one length, or both `Err`.
- **Trap refutations**: each useless implementation (always an error, always empty, only part of the input looked at, digits swapped,
  overflow wrapping round, and so on) breaks the contract on a named input. When you change the reference, change those inputs to ones
  your reference decides the same way. The proof fails if they no longer do.

What a template does not give you: a contract is only as good as its reference model. Read the reference as you would read a spec.
Determinism and the traps show the contract is not vacuous; they do not show it says what you meant. Fuzzing the port against the
original (`maracas diff`) is the check that it matches the original's behavior, and every difference is a decision for a human
(docs/DECISIONS.md).

`scripts/templates_check.py` proves every template from cold, plus one planted false refutation each (it must fail) →
`results/templates.json`.
