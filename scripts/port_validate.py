#!/usr/bin/env python3
"""Collect the M8 validation ports (README: `maracas port`) into results/: for each target, its report (phase reached, human
decisions asked, agent cost per phase, wall time per phase, proof, diff), its decisions, the agent cost log, the P0 report,
the contract summary and diff reports. → results/port/<name>/, results/port_validation.json

Usage: scripts/port_validate.py NAME=REPO [NAME=REPO ...]      e.g. b64=~/ports/mbedtls-b64"""
import glob
import json
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from maracas.port import Port  # noqa: E402

KEEP = ["assess.md", "assess.json", "costs.jsonl", "state.json", "p1/quirks.json", "p1/characterize.md", "p1/diff.toml",
        "p2/CONTRACT.md", "p2/weakness.md", "p3/notes.md", "p4/triage.json", "p4/classify.py", "p4/notes.md", "diff-*.json",
        "guard.patch"]


def main():
    out = {"generated_by": "scripts/port_validate.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "targets": {}}
    for arg in sys.argv[1:]:
        name, _, repo = arg.partition("=")
        repo = os.path.abspath(os.path.expanduser(repo))
        p = Port(repo, name)
        if not p.st:
            sys.exit(f"no port {name} in {repo}")
        rep = p.report()
        dst = os.path.join(ROOT, "results", "port", name)
        os.makedirs(os.path.join(dst, "decisions"), exist_ok=True)
        for pat in KEEP:
            for f in glob.glob(os.path.join(p.dir, pat)):
                rel = os.path.relpath(f, p.dir)
                os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
                shutil.copy(f, os.path.join(dst, rel))
        for f in glob.glob(os.path.join(repo, ".maracas", "decisions", f"{name}-*.md")):
            shutil.copy(f, os.path.join(dst, "decisions"))
        for f in ("spec/format/specs/Ref.antt", "spec/format/specs/Contract.antt", "spec/format/proofs/Contract.antt",
                  "spec/api/src/lib.rt", "spec/SPEC.lock", "maracas.toml"):
            if os.path.exists(os.path.join(repo, f)):
                os.makedirs(os.path.dirname(os.path.join(dst, "port", f)), exist_ok=True)
                shutil.copy(os.path.join(repo, f), os.path.join(dst, "port", f))
        upstream = open(os.path.join(repo, "UPSTREAM")).read().strip() if os.path.exists(os.path.join(repo, "UPSTREAM")) else None
        human = [d for d in rep["decisions"] if d["answered_by"] == "human"]
        # Answered through `maracas decide` on the human's blanket instruction ("Go with all recommendations"), not one by one.
        blanket = [d["id"] for d in human if "Go with all recommendations" in (p.store.get(d["id"]).get("note") or "")]
        runs = p.st["agent_runs"]
        rep.update(upstream=upstream, human_decisions=len(human), human_decision_ids=[d["id"] for d in human],
                   decisions_by_blanket_recommendation=blanket,
                   agent_sessions=len(runs), cost_recorded_usd=round(sum(r["cost_usd"] for r in runs), 4),
                   cost_upper_usd=round(sum(r.get("cost_upper_usd", r["cost_usd"]) for r in runs), 4),
                   unreported_sessions=[f'{r["phase"]}: {r["summary"]}' for r in runs if not r["cost_reported"]],
                   operator_events=[e["what"] for e in p.st["events"] if e["what"].startswith(("operator", "proof check (operator"))],
                   wall_seconds=round(sum(rep["phase_seconds"].values()), 1),
                   wall_note="sum of phase_seconds; a session recovered after a crash, or a check run by the operator, is not in it"
                             if any(r.get("recovered") for r in runs) else None)
        json.dump(rep, open(os.path.join(dst, "report.json"), "w"), indent=2)
        out["targets"][name] = rep
        print(f"{name}: phase {rep['phase']}, {len(human)} decisions ({len(blanket)} by blanket recommendation), "
              f"${rep['cost_recorded_usd']} recorded (<= ${rep['cost_upper_usd']}), {rep['wall_seconds']} s, "
              f"proof {'yes' if rep['proof'] else 'no'}, diff {rep['diff'] and rep['diff'].get('undeclared')}")
    json.dump(out, open(os.path.join(ROOT, "results", "port_validation.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
