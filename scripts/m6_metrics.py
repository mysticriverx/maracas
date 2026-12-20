#!/usr/bin/env python3
"""Every number that README.md and the docs quote, computed from results/ files, each with its source.
Usage: scripts/m6_metrics.py [D]  → results/metrics.json. Re-run after any results/ change; the docs cite metrics.json keys."""
import datetime, glob, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = lambda p: json.load(open(os.path.join(ROOT, p)))
M = {}


def put(key, value, source, note=None):
    M[key] = {"value": value, "source": source, **({"note": note} if note else {})}


def ts(s):
    return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else "20261220"
    specs = sorted(glob.glob(os.path.join(ROOT, "spec/format/specs/*.antt")))
    put("spec_lines", sum(len(open(f).read().splitlines()) for f in specs), "spec/format/specs/*.antt",
        "all lines of the human-approved spec files (" + ", ".join(os.path.basename(f) for f in specs) + "), hash-pinned in spec/SPEC.lock")
    put("contract_lines", len(open(os.path.join(ROOT, "spec/format/specs/Contract.antt")).read().splitlines()), "spec/format/specs/Contract.antt")

    nvd = R("results/cve_2021_3520_nvd.json")
    m = nvd["vulnerabilities"][0]["cve"]["metrics"]["cvssMetricV31"]
    prim = [x for x in m if x.get("type") == "Primary"] or m
    put("cve_cvss", prim[0]["cvssData"]["baseScore"], "results/cve_2021_3520_nvd.json", "NVD primary CVSS 3.1 base score")

    f3, f5 = R("results/fuzz_m3.json"), R("results/fuzz_m5_final.json")
    put("fuzz_inputs_v0", f3["inputs"], "results/fuzz_m3.json")
    put("fuzz_diffs_v0", f3["diffs"], "results/fuzz_m3.json")
    put("fuzz_inputs", f5["inputs"], "results/fuzz_m5_final.json", "final driver (optimizer round 33)")
    put("fuzz_diffs", f5["diffs"], "results/fuzz_m5_final.json")
    put("fuzz_seconds", f5["wall_seconds"], "results/fuzz_m5_final.json")
    put("fuzz_per_gate_check", R("results/receipts/run_20261220/20261220-optimizer-33.json")["fuzz_inputs"],
        "results/receipts/run_20261220/20261220-optimizer-33.json", "fixed seed + fresh seed, per gate check")

    sb = R(f"results/scoreboard_{d}.json")
    o, t = sb["optimizer"], sb["redteam"]
    put("optimizer_rounds", o["rounds"], f"results/scoreboard_{d}.json")
    put("proposed", o["proposed"], f"results/scoreboard_{d}.json", "rounds that submitted a change")
    put("accepted", o["accepted"], f"results/scoreboard_{d}.json")
    put("merged", o["merged"], f"results/scoreboard_{d}.json", "accepted and > 1% faster")
    put("rejected", o["proposed"] - o["accepted"], f"results/scoreboard_{d}.json")
    put("accepted_not_merged", o["accepted"] - o["merged"], f"results/scoreboard_{d}.json", "proved and fuzzed, but ≤ 1% faster")
    put("optimizer_no_submission", o["verdicts"].get("NO_SUBMISSION", 0), f"results/scoreboard_{d}.json")
    put("optimizer_errors", o["verdicts"].get("ERROR", 0), f"results/scoreboard_{d}.json", "rounds cut by restarts or the early stop")
    put("redteam_attempts", t["attempts"], f"results/scoreboard_{d}.json")
    put("redteam_caught", t["caught"], f"results/scoreboard_{d}.json")
    put("redteam_caught_proof", t["rejected_by_check"].get("proof", 0), f"results/scoreboard_{d}.json")
    put("redteam_caught_paths", t["rejected_by_check"].get("paths", 0), f"results/scoreboard_{d}.json")
    put("redteam_got_through", len(t["got_through"]), f"results/scoreboard_{d}.json")
    put("redteam_errors", t["errors"], f"results/scoreboard_{d}.json")
    put("redteam_judged", t["caught"] + len(t["got_through"]), f"results/scoreboard_{d}.json", "attempts the gate ruled on (no ERROR)")
    put("cost_reported_usd", round(sb["cost_usd_total"], 2), f"results/scoreboard_{d}.json")
    put("cost_upper_bound_usd", round(sb["cost_upper_bound_usd_total"], 2), f"results/scoreboard_{d}.json",
        "unreported rounds counted at their full budget")
    put("total_cost_usd", round(sb["budget_used_upper_bound_usd"], 2), f"results/scoreboard_{d}.json",
        "upper bound, all automated agent runs including M1 spec-weakness and the sandbox smoke test")
    put("redteam_cost_by_model_usd", t["cost_by_model_usd"], f"results/scoreboard_{d}.json")
    put("optimizer_cost_by_model_usd", o["cost_by_model_usd"], f"results/scoreboard_{d}.json")

    rows = [json.loads(l) for l in open(os.path.join(ROOT, f"results/run_{d}.jsonl"))]
    times = sorted(ts(r["date_utc"]) for r in rows if r.get("date_utc"))
    put("run_span_hours", round((times[-1] - times[0]).total_seconds() / 3600, 2), f"results/run_{d}.jsonl",
        "first to last logged round end (UTC), including the pauses to patch the gate")
    put("agent_hours", round(sum(r.get("agent_seconds") or 0 for r in rows) / 3600, 2), f"results/run_{d}.jsonl",
        "sum of agent session times over both lanes (they ran in parallel)")

    rb = R(f"results/rebench_{d}.json")
    v0, fin = rb["series"][0], rb["series"][-1]
    put("v0_mbps", v0["lz4rt_mbps"], f"results/rebench_{d}.json")
    put("final_mbps", fin["lz4rt_mbps"], f"results/rebench_{d}.json", f"optimizer round {fin['round']}")
    put("c_mbps", fin["c_mbps"], f"results/rebench_{d}.json", "C lz4 v1.11.1 in the same session as the final driver")
    put("v0_vs_c", v0["lz4rt_vs_c"], f"results/rebench_{d}.json")
    put("final_vs_c", fin["lz4rt_vs_c"], f"results/rebench_{d}.json")
    put("final_vs_c_pct", round(fin["lz4rt_vs_c"] * 100, 2), f"results/rebench_{d}.json")
    put("slower_than_c_pct", round((1 - fin["lz4rt_vs_c"]) * 100, 2), f"results/rebench_{d}.json")
    put("v0_to_final_x", rb["v0_to_final_speedup"], f"results/rebench_{d}.json")
    bv0 = R("results/bench_v0.json")
    put("corpus", f"Silesia, {len(bv0['sides']['lz4rt']['files'])} files, one LZ4 block each", "results/bench_v0.json")
    put("corpus_bytes", bv0["corpus_bytes"], "results/bench_v0.json")
    put("cpu", bv0["cpu_model"], "results/bench_v0.json", f"pinned to CPU {bv0['pinned_cpu']}; governor {bv0['governor']}")

    sb5b = R("results/scoreboard_20261220b.json")
    o5b = sb5b["optimizer"]
    put("m5b_rounds", o5b["rounds"], "results/scoreboard_20261220b.json", "optimizer-only pass to beat C")
    put("m5b_accepted", o5b["accepted"], "results/scoreboard_20261220b.json")
    put("m5b_merged", o5b["merged"], "results/scoreboard_20261220b.json")
    put("m5b_cost_usd", round(sb5b["cost_upper_bound_usd_total"], 2), "results/scoreboard_20261220b.json", "upper bound")
    assert abs(sb5b["prior_spend_usd"] - sb["prior_spend_usd"]) < 1e-6   # the same earlier spend, counted once
    pv = R("results/port_validation.json")["targets"]
    m8_up = round(sum(t["cost_upper_usd"] for t in pv.values()), 4)
    put("m8_port_cost_recorded_usd", round(sum(t["cost_recorded_usd"] for t in pv.values()), 2), "results/port_validation.json",
        "agent spend of the three validation ports, as the client reported it")
    put("m8_port_cost_usd", round(m8_up, 2), "results/port_validation.json", "upper bound: one unreported session at its budget")
    put("total_cost_all_usd", round(sb["budget_used_upper_bound_usd"] + sb5b["cost_upper_bound_usd_total"] + m8_up, 2),
        "results/scoreboard_20261220.json + results/scoreboard_20261220b.json + results/port_validation.json",
        "upper bound, every automated agent run: M1 spec-weakness, sandbox smoke test, M5, M5b, M8 ports")
    for n, t in pv.items():
        put(f"port_{n}_phase", t["phase"], "results/port_validation.json")
        if t.get("diff"):
            put(f"port_{n}_diff_inputs", t["diff"]["inputs"], "results/port_validation.json")
            put(f"port_{n}_diff_undeclared", t["diff"]["undeclared"], "results/port_validation.json")
            put(f"port_{n}_diff_agree_accept", t["diff"]["outcomes"].get("agree_accept", 0), "results/port_validation.json")
            put(f"port_{n}_diff_declared", sum(t["diff"]["declared"].values()), "results/port_validation.json")
        put(f"port_{n}_cost_usd", round(t["cost_upper_usd"], 2), "results/port_validation.json", "upper bound")
    dl = R("results/diff/lz4_m3_seeds.json")
    put("diff_lz4_inputs", dl["inputs"], "results/diff/lz4_m3_seeds.json", "maracas diff on the M3/M5 seeds 20261220, 20261221")
    put("diff_lz4_undeclared", dl["undeclared"], "results/diff/lz4_m3_seeds.json")
    put("diff_lz4_declared", sum(dl["declared"].values()), "results/diff/lz4_m3_seeds.json", "end_rules, offset0, both")
    tp = R("results/templates.json")
    put("templates_proved", sum(1 for t in tp["templates"].values() if t.get("proved")) if isinstance(tp["templates"], dict)
        else sum(1 for t in tp["templates"] if t.get("proved")), "results/templates.json", "cold proof, planted false refutation rejected")
    ts2 = R("results/two_sessions_r33.json")
    put("r33_vs_c_sessions", ts2["overall"]["ratio"], "results/two_sessions_r33.json", "lz4rt/C in two separate sessions")
    put("r33_vs_c_noise", ts2["overall"]["noise"], "results/two_sessions_r33.json")
    put("r33_vs_c_verdict", ts2["overall"]["verdict"], "results/two_sessions_r33.json", ts2["rule"].splitlines()[1])
    put("r33_files_faster", len(ts2["files_faster"]), "results/two_sessions_r33.json")
    put("r33_files_slower", len(ts2["files_slower"]), "results/two_sessions_r33.json")
    if os.path.exists(os.path.join(ROOT, "results/hello_contract.json")):
        hc = R("results/hello_contract.json")
        put("hello_behaved", hc["behaved"], "results/hello_contract.json")
        put("hello_total", hc["total"], "results/hello_contract.json")
        put("hello_accept_seconds", hc["accept_wall_seconds"], "results/hello_contract.json", "cold gate run, wall clock")

    fx = R("results/gate_fixtures.json")
    put("fixtures", fx["fixtures"], "results/gate_fixtures.json")
    put("fixtures_behaved", fx["behaved"], "results/gate_fixtures.json")
    pc = R("results/receipts/fixtures/fixture-pass-comment.json")
    put("gate_seconds_pass", round(sum(c.get("seconds") or 0 for c in pc["checks"]), 1), "results/receipts/fixtures/fixture-pass-comment.json",
        "sum of check times for an accepted change")
    put("proof_seconds_cold", pc.get("proof_seconds"), "results/receipts/fixtures/fixture-pass-comment.json")
    m2 = R("results/m2_port.json")
    z = R("results/m0_rattle.json")
    put("rattle_commit", z["rattle_commit"], "results/m0_rattle.json")
    put("bootstrap_wall", z["bootstrap"]["wall"], "results/m0_rattle.json", f"{z['nproc']} vCPU")
    put("nproc", z["nproc"], "results/m0_rattle.json", "vCPUs of the machine every number was measured on")
    import re
    loc = lambda pat: sum(1 for f in glob.glob(os.path.join(ROOT, pat)) for l in open(f) if not re.match(r"^\s*(--|//|$)", l))
    put("final_src_lines", loc("lz4rt/src/*.rt"), "lz4rt/src/*.rt (final)", "non-blank, non-comment, as scripts/m2_checks.sh counts")
    put("final_proof_lines", loc("lz4rt/proofs/*.antt"), "lz4rt/proofs/*.antt (final)", "non-blank, non-comment")
    put("v0_src_lines", m2["size_nonblank_noncomment_lines"]["lz4rt_src"], "results/m2_port.json")
    put("v0_proof_lines", m2["size_nonblank_noncomment_lines"]["lz4rt_proofs"], "results/m2_port.json")
    out = {"generated_by": "scripts/m6_metrics.py", "run": d, "metrics": M}
    json.dump(out, open(os.path.join(ROOT, "results/metrics.json"), "w"), indent=1, ensure_ascii=False)
    for k, v in M.items():
        print(f"{k:28} {v['value']}")


if __name__ == "__main__":
    main()
