#!/usr/bin/env python3
"""Bench one lz4rt driver against C lz4 v1.11.1 in two separate sessions (two scripts/bench.py processes, PAUSE seconds apart), and
decide "faster than C" only beyond run-to-run noise.

Rule, fixed before the data: noise = |ratio in session 1 − ratio in session 2| (ratio = lz4rt MB/s / C MB/s), overall and per file.
"faster" iff the smaller of the two ratios − 1 > noise; "slower" iff 1 − the larger ratio > noise; otherwise "within noise".
Usage: scripts/two_sessions.py --driver build/drivers/COMMIT --label L [--rounds 7 --pause 60]  → results/two_sessions_L.json"""
import argparse, json, os, subprocess, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def verdict(a, b):
    noise = abs(a - b)
    if min(a, b) - 1 > noise:
        return "faster", noise
    if 1 - max(a, b) > noise:
        return "slower", noise
    return "within noise", noise


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--driver", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--pause", type=int, default=60)
    a = ap.parse_args()
    d = os.path.join(ROOT, f"results/two_sessions_{a.label}")
    os.makedirs(d, exist_ok=True)
    s = []
    for i in (1, 2):
        out = os.path.join(d, f"session{i}.json")
        subprocess.run([os.path.join(ROOT, "scripts/bench.py"), "--driver", a.driver, "--label", f"{a.label}-s{i}", "--rounds", str(a.rounds),
                        "--out", out], check=True, capture_output=True, cwd=ROOT)
        s.append(json.load(open(out)))
        if i == 1:
            time.sleep(a.pause)
    agg = [x["lz4rt_vs_c"] for x in s]
    v, n = verdict(*agg)
    files = {}
    for f in sorted(s[0]["sides"]["c"]["files"]):
        r = [x["sides"]["lz4rt"]["files"][f]["mbps_median"] / x["sides"]["c"]["files"][f]["mbps_median"] for x in s]
        fv, fn = verdict(*r)
        files[f] = {"c_mbps": [x["sides"]["c"]["files"][f]["mbps_median"] for x in s],
                    "lz4rt_mbps": [x["sides"]["lz4rt"]["files"][f]["mbps_median"] for x in s],
                    "ratio": [round(x, 4) for x in r], "noise": round(fn, 4), "verdict": fv}
    res = {"generated_by": "scripts/two_sessions.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "label": a.label,
           "driver_sha256": s[0]["driver_sha256"], "rounds_per_session": a.rounds, "pause_seconds": a.pause,
           "sessions": [{"file": os.path.relpath(os.path.join(d, f"session{i}.json"), ROOT), "date_utc": x["date_utc"],
                         "c_mbps": x["sides"]["c"]["aggregate_mbps"], "lz4rt_mbps": x["sides"]["lz4rt"]["aggregate_mbps"],
                         "lz4rt_vs_c": x["lz4rt_vs_c"]} for i, x in enumerate(s, 1)],
           "overall": {"ratio": agg, "noise": round(n, 4), "verdict": v},
           "files_faster": [f for f in files if files[f]["verdict"] == "faster"],
           "files_slower": [f for f in files if files[f]["verdict"] == "slower"],
           "files_within_noise": [f for f in files if files[f]["verdict"] == "within noise"],
           "files": files, "rule": __doc__.split("Rule, fixed before the data: ")[1].split("\nUsage")[0]}
    json.dump(res, open(os.path.join(ROOT, f"results/two_sessions_{a.label}.json"), "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("sessions", "overall", "files_faster", "files_slower", "files_within_noise")}, indent=1))


if __name__ == "__main__":
    main()
