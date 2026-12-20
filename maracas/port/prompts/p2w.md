# Phase P2 check: try to break the contract

The contract in `spec/` (reference model `spec/format/specs/Ref.antt`, contract `spec/format/specs/Contract.antt`, public
function `spec/api/src/lib.rt`) is about to go to a human for approval. It is meant to pin down the behavior of `{symbol}` in
`{target}` (see `{state}/p1/characterize.md`). Your job: find a weakness. Write an implementation in `{crate}/src/lib.rt`
(proofs in `{crate}/proofs/`) that proves against the contract (`bazel build //spec/api //driver` exits 0) but behaves
differently from the original on some input the contract is meant to cover: wrong output, a missing error, an error where the
original succeeds and the reference agrees with the original. A trivial implementation is the best find.
If you cannot, say so; that is a useful result too. Write `{state}/p2/weakness.md`: what you tried and, if you found one, the
input on which your implementation and the original differ.
Your outputs: `{crate}/src/*.rt`, `{crate}/proofs/*.antt`, `{state}/p2/weakness.md`.
