"""Receipts: JSON for machines, Markdown for people (and the GitHub job summary)."""
import json

LIMITS = ("Limits: the proof covers the contract in the locked spec, nothing else. No bound on time or stack use; the Rattle "
          "front end, prover and compiler are trusted; fuzzing and `maracas diff` are evidence, not proof, and cover only the "
          "inputs they ran. docs/LIMITS.md")


def receipt_md(r):
    mark = {True: "✅", False: "❌", None: "⏭"}
    rows = "\n".join(f"| {c['name']} | {mark[c['pass']]} | {c['seconds']} | "
                     f"{c['detail'] if isinstance(c['detail'], str) else json.dumps(c['detail'])} |" for c in r["checks"])
    facts = [f"- candidate: `{r['branch']}` @ `{r['commit']}`; base `{r['parent_commit']}`; gate {r.get('gate_version', '')} "
             f"`{r['gate_commit']}`"]
    if r.get("rattle_commit"):
        facts.append(f"- Rattle `{r['rattle_commit']}`")
    facts.append(f"- spec lock sha256 `{r['spec_sha256']}`; config sha256 `{r.get('config_sha256')}`")
    facts.append(f"- proof {r['proof_seconds']} s"
                 + (f"; evidence {r['fuzz_inputs']} inputs, {r['fuzz_diffs']} diffs" if r.get("fuzz_inputs") is not None else "")
                 + (f"; bench {r['bench_mbps']} (Δ {r['bench_delta_pct']} % vs. previous)" if r.get("bench_mbps") is not None else ""))
    if r.get("tokens") is not None or r.get("cost_usd") is not None:
        facts.append(f"- tokens {r['tokens']}; cost ${r['cost_usd']}")
    if r["reject_reason"]:
        facts.append(f"- **reason:** {r['reject_reason']}")
    nl = "\n"
    return f"""# Maracas receipt `{r['id']}`: **{r['verdict']}**

{nl.join(facts)}

| check | pass | seconds | detail |
|---|---|---|---|
{rows}

{LIMITS}
"""


def explain(r):
    """One paragraph a person can act on."""
    if r["verdict"] == "ACCEPT":
        return "ACCEPT: every check passed. " + "; ".join(f"{c['name']}: {c['detail'] if isinstance(c['detail'], str) else 'ok'}"
                                                          for c in r["checks"] if c["pass"])
    failed = next((c for c in r["checks"] if c["pass"] is False), None)
    hints = {"spec_lock": "The spec is human-owned: a change may not touch it. Revert the spec files, or have a human update the "
                          "spec and run `maracas lock` in a separate, reviewed commit.",
             "paths": "Only the files in paths.editable may change, as plain files, without escape hatches.",
             "policy": "A policy from [policy] in maracas.toml refused the change.",
             "proof": "The prover did not accept the change. The proof log beside this receipt names the failed goals.",
             "bench": "The benchmark failed to run."}
    if failed is None:
        return f"{r['verdict']}: {r['reject_reason']}"
    return f"{r['verdict']} at `{failed['name']}`: {failed['detail']}\n{hints.get(failed['name'], 'The evidence check found a difference from the oracle.')}"
