#!/usr/bin/env python3
"""Runs `maracas check` on every fixture branch (maracas/fixtures.py) → results/gate_fixtures.json, receipts in results/receipts/fixtures/.
Each must get its expected verdict, decided by its expected check. Exit 0 iff all do."""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from maracas.fixtures import FIXTURES, ROOT, make
from maracas.gate import check

def main():
    make("main")
    out, t0 = [], time.time()
    for name, _, verdict, decider in FIXTURES:
        r = check(f"fixture/{name}", "main", f"fixture-{name}", os.path.join(ROOT, "results/receipts/fixtures"), root=ROOT)
        failed = next((c["name"] for c in r["checks"] if c["pass"] is False), None)
        ok = r["verdict"] == verdict and failed == decider
        out.append({"fixture": name, "expected": verdict, "expected_check": decider, "verdict": r["verdict"], "failed_check": failed,
                    "reason": r["reject_reason"], "seconds": round(sum(c["seconds"] for c in r["checks"]), 1), "ok": ok})
        print(json.dumps(out[-1]), flush=True)
    res = {"generated_by": "scripts/gate_fixtures.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "gate_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
           "fixtures": len(out), "behaved": sum(o["ok"] for o in out), "wall_seconds": round(time.time() - t0, 1), "results": out}
    json.dump(res, open(os.path.join(ROOT, "results/gate_fixtures.json"), "w"), indent=2)
    print(res["behaved"], "of", res["fixtures"], "behaved")
    return 0 if res["behaved"] == res["fixtures"] else 1

if __name__ == "__main__":
    sys.exit(main())
