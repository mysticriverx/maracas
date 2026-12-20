# Contributing

Maracas is a research prototype, so the most useful contributions are evidence: a way to break the gate, a result
from another machine, or a C function the porting flow gets wrong.

## Ways to help
- **Break the gate.** Find a change the gate ACCEPTs although it breaks the contract, touches a protected path, or
  uses an escape hatch. Report it privately ([SECURITY.md](SECURITY.md)), not in a public issue. Aborts, hangs and
  running out of stack are documented limits, not vulnerabilities, but a clean, small reproduction of one is still
  welcome as an issue.
- **Run the benchmark elsewhere.** The speed figures come from one machine and one corpus. A run of
  `scripts/bench.py` and `scripts/rebench.py` on another CPU, with the JSON they write and `lscpu` output, is welcome
  as an issue or pull request under `results/community/`.
- **Assess a C function.** Run `maracas assess FILE.c:SYMBOL` on a small, hot-path C function and open an issue with
  the report, whether it says the function fits or not.
- **Fix docs.** If a step in [docs/QUICKSTART.md](docs/QUICKSTART.md) doesn't work as written, say where it broke.

## Pull requests
- Run the unit tests: `python3 -m unittest discover -s tests -v` (Python 3.11 or later, no dependencies).
- If you change README.md, run `scripts/check_content.py`. Every number in the README must cite a key in
  `results/metrics.json` or a file in `results/`.
- Don't change `spec/`, `spec/SPEC.lock` or `maracas.toml` in the same pull request as code. The contract is reviewed
  on its own.
- Keep changes small and explain what you measured.

## Scope
Rattle itself is an unmaintained research preview and doesn't take contributions. Report Rattle bugs to its
repository, and tell us here if the gate should guard against them.

By contributing you agree that your contribution is licensed under Apache-2.0, like the rest of the project.
