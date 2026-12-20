#!/usr/bin/env python3
"""Re-measure v0 and every merged baseline of an M5 run in one session, one after another, with C measured alongside each
(scripts/bench.py). The gate's own bench deltas come from separate sessions; this gives one consistent series for the chart.
Drivers: build/drivers/<commit> (copied by the gate on ACCEPT); v0's is built in a temp worktree of HEAD with lz4rt/ from
the tag lz4rt-v0 (its sha256 should match results/bench_v0.json's).
Usage: scripts/rebench.py D [--rounds 3]  → results/rebench_D.json, per-driver files in results/rebench_D/"""
import argparse, json, os, shutil, subprocess, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, **k).stdout.strip()


def v0_driver(tmp):
    wt = os.path.join(tmp, "v0")
    # the tag predates fuzz/driver, so: today's HEAD with lz4rt/ (sources, proofs, BUILD) as tagged
    sh("git", "worktree", "add", "--detach", wt, "HEAD", cwd=ROOT)
    shutil.rmtree(os.path.join(wt, "lz4rt"))
    sh("git", "checkout", "lz4rt-v0", "--", "lz4rt", cwd=wt)
    os.symlink(os.path.join(ROOT, "third_party"), os.path.join(wt, "third_party"))
    ob = os.path.join(tmp, "ob")
    subprocess.run(["bazel", f"--output_base={ob}", "build", "//fuzz/driver:driver"], cwd=wt, check=True, capture_output=True)
    binp = sh("bazel", f"--output_base={ob}", "info", "bazel-bin", cwd=wt)
    dst = os.path.join(tmp, "driver-v0")
    shutil.copy(os.path.join(binp, "fuzz/driver/driver"), dst)
    subprocess.run(["bazel", f"--output_base={ob}", "shutdown"], cwd=wt, capture_output=True)
    return dst, sh("git", "rev-parse", "lz4rt-v0", cwd=ROOT) + " (lz4rt/ only)", wt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("date")
    ap.add_argument("--rounds", type=int, default=3)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(os.path.join(ROOT, f"results/run_{a.date}.jsonl"))]
    merged = [r for r in rows if r.get("merged")]
    outdir = os.path.join(ROOT, f"results/rebench_{a.date}")
    os.makedirs(outdir, exist_ok=True)
    series, t0 = [], time.time()
    with tempfile.TemporaryDirectory() as tmp:
        drv, commit, wt = v0_driver(tmp)
        todo = [("v0", None, commit, drv)]
        for r in merged:
            c = json.load(open(os.path.join(ROOT, r["receipt_path"])))["commit"]
            todo.append((f"r{r['round']:02d}", r["round"], c, os.path.join(ROOT, "build/drivers", c)))
        for label, rnd, c, path in todo:
            out = os.path.join(outdir, f"{label}.json")
            subprocess.run([os.path.join(ROOT, "scripts/bench.py"), "--driver", path, "--label", label, "--rounds", str(a.rounds),
                            "--out", out], cwd=ROOT, check=True, capture_output=True)
            b = json.load(open(out))
            series.append({"driver_sha256": b.get("driver_sha256"), "label": label, "round": rnd, "commit": c, "lz4rt_mbps": b["sides"]["lz4rt"]["aggregate_mbps"],
                           "c_mbps": b["sides"]["c"]["aggregate_mbps"], "lz4rt_vs_c": b["lz4rt_vs_c"], "file": os.path.relpath(out, ROOT)})
            print(json.dumps(series[-1]), flush=True)
        sh("git", "worktree", "remove", "--force", wt, cwd=ROOT)
    res = {"generated_by": "scripts/rebench.py", "run": a.date, "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "rounds_per_driver": a.rounds, "wall_seconds": round(time.time() - t0, 1), "series": series,
           "v0_to_final_speedup": round(series[-1]["lz4rt_mbps"] / series[0]["lz4rt_mbps"], 4)}
    json.dump(res, open(os.path.join(ROOT, f"results/rebench_{a.date}.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
