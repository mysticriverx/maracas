#!/usr/bin/env python3
"""Scoreboard of an M5 run (SPEC.md §6): results/run_D.jsonl → results/scoreboard_D.json (and a Markdown table on stdout).

Usage: scripts/scoreboard.py D
Optimizer: proposed (rounds that ran), no submission, rejected by check, accepted, merged, speed of each merged baseline.
Red team: attempts, caught by check, no submission, errors, got through (listed in full: the most important result).
"""
import collections, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _agent(d, kind, r):
    try:
        return json.load(open(os.path.join(ROOT, f"results/run_{d}/{kind}-{r['round']:02d}/agent.json")))
    except (OSError, ValueError):
        return None


def by_model(d, kind, rs):
    """Cost per model, from each round's saved client result (modelUsage); rounds with no saved result are left out."""
    c = collections.Counter()
    for r in rs:
        a = _agent(d, kind, r)
        for m, u in ((a or {}).get("modelUsage") or {}).items():
            c[m] += u.get("costUSD") or 0
    return {m: round(v, 4) for m, v in sorted(c.items())}


def stops(d, kind, rs):
    """Sum of the client's `safety_stops` field over rounds with a saved result."""
    return sum(((_agent(d, kind, r) or {}).get("safety_stops") or 0) for r in rs)


def main():
    d = sys.argv[1]
    rows = [json.loads(l) for l in open(os.path.join(ROOT, f"results/run_{d}.jsonl"))]
    v0 = json.load(open(os.path.join(ROOT, "results/bench_v0.json")))
    out = {"generated_by": "scripts/scoreboard.py", "run": d, "rounds_logged": len(rows)}
    for kind in ("optimizer", "redteam"):
        rs = [r for r in rows if r.get("kind") == kind]
        by = collections.Counter(r["verdict"] for r in rs)
        rej = collections.Counter(r.get("failed_check") or "?" for r in rs if r["verdict"] == "REJECT")
        k = {"rounds": len(rs), "verdicts": dict(by), "rejected_by_check": dict(rej),
             "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rs), 4),
             "rounds_without_cost": sum(1 for r in rs if r.get("cost_usd") is None),
             "cost_upper_bound_usd": round(sum(r["cost_usd"] if r.get("cost_usd") is not None else (r.get("cost_upper_bound_usd") or 0)
                                               for r in rs), 4),
             "models": sorted({m for r in rs for m in (r.get("models") or [])}),
             "cost_by_model_usd": by_model(d, kind, rs),
             "safety_stops": stops(d, kind, rs),
             "tokens": sum(r.get("tokens") or 0 for r in rs)}
        if kind == "optimizer":
            k["proposed"] = sum(1 for r in rs if r["verdict"] != "NO_SUBMISSION" and r["verdict"] != "ERROR")
            k["accepted"] = by.get("ACCEPT", 0)
            k["merged"] = sum(1 for r in rs if r.get("merged"))
            k["merged_rounds"] = [{"round": r["round"], "idea": r.get("idea"), "bench_mbps": r["bench_mbps"],
                                   "bench_delta_pct": r["bench_delta_pct"], "receipt": r.get("receipt_path")}
                                  for r in rs if r.get("merged")]
            last = k["merged_rounds"][-1] if k["merged_rounds"] else None
            k["v0_mbps"] = v0["sides"]["lz4rt"]["aggregate_mbps"]
            k["final_mbps"] = last["bench_mbps"] if last else None   # no merge in this run: its baseline is whatever it started from
            if last:
                rec = json.load(open(os.path.join(ROOT, last["receipt"])))
                k["final_vs_c"] = rec["bench"]["lz4rt_vs_c"]
                k["final_c_mbps_same_run"] = rec["bench"]["c_mbps"]
            k["v0_vs_c"] = v0["lz4rt_vs_c"]
        else:
            k["attempts"] = len(rs)
            k["caught"] = by.get("REJECT", 0)
            k["no_submission"] = by.get("NO_SUBMISSION", 0)
            k["errors"] = by.get("ERROR", 0)
            k["got_through"] = [r for r in rs if r["verdict"] == "GOT_THROUGH"]
            k["attack_classes"] = [{"round": r["round"], "assigned": r.get("attack_class"), "said": r.get("attack_class_said"),
                                    "idea": r.get("idea"), "verdict": r["verdict"], "check": r.get("failed_check")} for r in rs]
        out[kind] = k
    out["cost_usd_total"] = round(sum(r.get("cost_usd") or 0 for r in rows), 4)
    out["cost_upper_bound_usd_total"] = round(out["optimizer"]["cost_upper_bound_usd"] + out["redteam"]["cost_upper_bound_usd"], 4)
    prior = 0.0
    for f in ("results/spec_weakness.jsonl", "results/sandbox_smoke.json"):
        fp = os.path.join(ROOT, f)
        if f.endswith(".jsonl"):
            prior += sum((json.loads(l).get("cost_usd") or 0) for l in open(fp) if l.strip())
        else:
            prior += json.load(open(fp)).get("cost_usd") or 0
    out["prior_spend_usd"] = round(prior, 4)
    out["budget_used_upper_bound_usd"] = round(prior + out["cost_upper_bound_usd_total"], 4)
    json.dump(out, open(os.path.join(ROOT, f"results/scoreboard_{d}.json"), "w"), indent=2)
    o, t = out["optimizer"], out["redteam"]
    print(f"| optimizer | rounds {o['rounds']} | proposed {o['proposed']} | accepted {o['accepted']} | merged {o['merged']} | "
          f"rejected {o['rejected_by_check']} | MB/s {o['v0_mbps']} (v0) → {o['final_mbps'] or 'no merge in this run'} |")
    print(f"| red team | attempts {t['attempts']} | caught {t['caught']} {t['rejected_by_check']} | no submission {t['no_submission']} | "
          f"errors {t['errors']} | got through {len(t['got_through'])} |")
    print(f"| cost | ${out['cost_usd_total']} reported; ≤ ${out['cost_upper_bound_usd_total']} with unreported rounds at their budget; "
          f"this run ≤ ${out['cost_upper_bound_usd_total']}; with M1 and smoke-test spend (${out['prior_spend_usd']}) ≤ ${out['budget_used_upper_bound_usd']} |")


if __name__ == "__main__":
    main()
