#!/usr/bin/env python3
"""M3 differential fuzz: lz4rt (proved driver) vs. C lz4 v1.11.1, in parallel shards.

Usage: scripts/fuzz_m3.py [--shards 32] [--per-shard 1000000] [--seed 20261220] [--out results/fuzz_m3.json]
Builds with fuzz/build.sh, runs fuzz/selftest.sh first (the harness must catch a wrong decoder), then the shards.
Shard 0 also takes every file tracked in the lz4 v1.11.1 checkout, raw and compressed. Diff lines go next to --out, as NAME_diffs.txt.
"""
import argparse, hashlib, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def git_or_none(*a):
    r = subprocess.run(["git", *a], capture_output=True, text=True, cwd=ROOT)
    return r.stdout.strip() if r.returncode == 0 else None


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, cwd=ROOT, **k).stdout.strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", type=int, default=32)
    ap.add_argument("--per-shard", type=int, default=1_000_000)
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--out", default="results/fuzz_m3.json")
    ap.add_argument("--harness-only", action="store_true", help="build only the C harness (the gate passes its own --driver)")
    ap.add_argument("--driver", default=None, help="default: build //fuzz/driver and use it from `bazel info bazel-bin`")
    a = ap.parse_args()
    subprocess.run(["fuzz/build.sh"], check=True, capture_output=True, cwd=ROOT, env=dict(os.environ, HARNESS_ONLY="1" if a.harness_only else ""))
    selftest = sh("fuzz/selftest.sh")
    if a.driver is None:  # bazel-bin/ can point at another output base: ask bazel
        a.driver = os.path.join(sh("bazel", "info", "bazel-bin"), "fuzz/driver/driver")
    driver = os.path.realpath(os.path.join(ROOT, a.driver))
    work = tempfile.mkdtemp(prefix="fuzz-")
    corpus = os.path.join(work, "corpus.list")
    with open(corpus, "w") as f:
        d = os.path.join(ROOT, "third_party/corpus/silesia")
        f.write("".join(os.path.join(d, x) + "\n" for x in sorted(os.listdir(d))))
    lz4dir = os.path.join(ROOT, "third_party/lz4-v1.11.1")
    tracked = sh("git", "-C", lz4dir, "ls-files").split("\n")
    files = os.path.join(work, "lz4files.list")
    with open(files, "w") as f:
        f.write("".join(os.path.join(lz4dir, x) + "\n" for x in tracked if os.path.isfile(os.path.join(lz4dir, x))))
    t0 = time.time()
    def shard(i):
        cmd = [os.path.join(ROOT, "build/fuzz"), str(i), str(a.seed), str(a.per_shard), driver, work, corpus] + ([files] if i == 0 else [])
        return json.loads(subprocess.run(cmd, check=True, capture_output=True, text=True).stdout)
    with ThreadPoolExecutor(a.shards) as ex:
        shards = list(ex.map(shard, range(a.shards)))
    wall = time.time() - t0
    kinds = {}
    for s in shards:
        for k, v in s["kinds"].items():
            for f, n in v.items():
                kinds.setdefault(k, {}).setdefault(f, 0)
                kinds[k][f] += n
    c_only = {k: sum(s["c_only"][k] for s in shards) for k in shards[0]["c_only"]}
    diffs = sum(s["diffs"] for s in shards)
    lines = []
    for i in range(a.shards):
        with open(os.path.join(work, f"diffs-{i}.txt")) as f:
            lines += f.read().splitlines()
    if lines:
        with open(os.path.join(ROOT, a.out[:-5] + "_diffs.txt" if a.out.endswith(".json") else a.out + ".diffs"), "w") as f:
            f.write("\n".join(lines) + "\n")
    res = {
        "generated_by": "scripts/fuzz_m3.py",
        "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": git_or_none("rev-parse", "HEAD"),   # None when run by the gate in an exported copy of the base
        "worktree_dirty": None if git_or_none("rev-parse", "HEAD") is None else bool(sh("git", "status", "--porcelain", "lz4rt", "spec", "fuzz")),
        "lz4_c": {"version": "v1.11.1", "commit": sh("git", "-C", lz4dir, "rev-parse", "HEAD"), "function": "LZ4_decompress_safe"},
        "driver_sha256": hashlib.sha256(open(driver, "rb").read()).hexdigest(),
        "corpus": "Silesia, bench/corpus.sha256", "lz4files": sum(1 for _ in open(files)),
        "seed": a.seed, "shards": a.shards, "per_shard": a.per_shard,
        "inputs": sum(v["inputs"] for v in kinds.values()),
        "records": sum(v["records"] for v in kinds.values()),
        "diffs": diffs, "c_only": c_only, "kinds": kinds,
        "wall_seconds": round(wall, 3), "selftest": selftest,
        "criterion": "one-sided, SPEC.md §4: spec Ok → C same n and bytes at that capacity; c_only labelled, 'other' counts as a diff",
    }
    with open(os.path.join(ROOT, a.out), "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))
    return 1 if diffs else 0

if __name__ == "__main__":
    sys.exit(main())
