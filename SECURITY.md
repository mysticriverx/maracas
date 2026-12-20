# Security policy

Maracas is a research prototype. It is built on Rattle, an unmaintained research preview. Please report weaknesses
in the gate anyway: they are what this project is for.

## Reporting
Use GitHub's private vulnerability reporting on this repository (Security → Report a vulnerability). Don't open a
public issue for a way to get an unproved or wrong change accepted. Include the config, the candidate diff, and the
receipt if you have one.

## In scope
- A change that the gate ACCEPTs, although it breaks the contract, edits a protected path, or uses an escape hatch.
- A way for a pull request to change which checks run, or what they run (config, harness, lock, BUILD files).
- A way for a pull request to read a token or secret, or to write to the repository, through the Action.
- Receipts or logs that leak host paths, user names, host names or IPs.
- A toolchain image that differs from what its workflow and Dockerfile say.

## Out of scope
These are documented limits ([docs/THREAT_MODEL.md](docs/THREAT_MODEL.md)), not vulnerabilities:

- Abort, hang, or running out of time or stack in proved code.
- Bytes past the returned length.
- A contract that says less than its author meant.
- Bugs in Rattle's front end or prover: report those to Rattle, and tell us if the gate should guard against them.
- Workflows that ignore the operating rules: `pull_request_target`, self-hosted runners for forks, or secrets in
  the gate job.

## Testing safely
Run attack attempts on GitHub-hosted runners or in a disposable VM with no credentials. Don't target other
people's repositories or infrastructure.
