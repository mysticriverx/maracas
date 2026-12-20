#!/usr/bin/env python3
"""Decompression speed, C lz4 v1.11.1 vs. an lz4rt driver, on the Silesia corpus (one block per file, LZ4_compress_default).

Usage: scripts/bench.py [--driver bazel-bin/fuzz/driver/driver] [--label v0] [--rounds 5] [--reps 5] [--warmup 2] [--cpu 3]
       [--out results/bench_v0.json] [--no-c]
Per round, per side, one process per file: WARMUP+REPS calls timed inside the process, the warm-up discarded.
Rounds alternate C and lz4rt. Both pinned to one CPU (taskset). First checks the driver's output on every block against the file.
MB/s = original bytes / median seconds, with MB = 10^6 bytes. Aggregate = total bytes / sum of per-file medians.
"""
import argparse, hashlib, json, os, platform, statistics, subprocess, sys, tempfile, time, struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "third_party/corpus/silesia")
BLOCKS = os.path.join(ROOT, "third_party/corpus/blocks")
L = os.path.join(ROOT, "third_party/lz4-v1.11.1/lib")

def run(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True).stdout

def read(p):
    with open(p, "rb") as f: return f.read()

def prepare():
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    c = os.path.join(ROOT, "build/c_driver")
    run("gcc", "-O2", "-I" + L, os.path.join(ROOT, "bench/c_driver.c"), os.path.join(L, "liblz4.a"), "-o", c)
    os.makedirs(BLOCKS, exist_ok=True)
    files = sorted(os.listdir(CORPUS))
    for f in files:
        b = os.path.join(BLOCKS, f + ".lz4")
        if not os.path.exists(b): run(c, "compress", os.path.join(CORPUS, f), b)
    return c, files

def check(driver, files):
    """Each block through `driver batch` at capacity = file size; output must equal the file."""
    with tempfile.TemporaryDirectory() as w:
        for f in files:
            orig, blk = read(os.path.join(CORPUS, f)), read(os.path.join(BLOCKS, f + ".lz4"))
            with open(w + "/in", "wb") as o: o.write(struct.pack("<II", len(orig), len(blk)) + blk)
            run(driver, "batch", w + "/in", w + "/out")
            out = read(w + "/out")
            ok, n = struct.unpack("<II", out[:8])
            if not (ok == 1 and n == len(orig) and out[8:] == orig):
                sys.exit(f"bench check failed on {f}: ok={ok} n={n}")

def times(cmd, cpu, reps, warmup, f, size):
    out = run("taskset", "-c", str(cpu), *cmd, str(warmup + reps), str(size), os.path.join(BLOCKS, f + ".lz4"))
    rows = [tuple(int(x) for x in line.split()) for line in out.splitlines()]
    if any(n != size for _, n in rows): sys.exit(f"wrong size from {cmd[0]} on {f}")
    return [t for t, _ in rows[warmup:]]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--driver", default=None, help="default: build //fuzz/driver and use it from `bazel info bazel-bin`")
    ap.add_argument("--label", default="v0")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--cpu", type=int, default=3)
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-c", action="store_true")
    a = ap.parse_args()
    if a.driver is None:
        subprocess.run(["bazel", "build", "//fuzz/driver"], check=True, capture_output=True, cwd=ROOT)
        a.driver = os.path.join(subprocess.run(["bazel", "info", "bazel-bin"], check=True, capture_output=True, text=True, cwd=ROOT).stdout.strip(), "fuzz/driver/driver")
    driver = os.path.realpath(os.path.join(ROOT, a.driver))
    c, files = prepare()
    check(driver, files)
    sizes = {f: os.path.getsize(os.path.join(CORPUS, f)) for f in files}
    sides = {"lz4rt": [driver, "bench"]} if a.no_c else {"c": [c], "lz4rt": [driver, "bench"]}
    samples = {s: {f: [] for f in files} for s in sides}
    t0 = time.time()
    for r in range(a.rounds):
        for s in (sides if r % 2 == 0 else list(sides)[::-1]):
            for f in files:
                samples[s][f] += times(sides[s], a.cpu, a.reps, a.warmup, f, sizes[f])
    res = {"generated_by": "scripts/bench.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "commit": subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or None, "label": a.label,
           "driver_sha256": hashlib.sha256(read(driver)).hexdigest(),
           "c_lz4": "v1.11.1 liblz4.a (lz4 Makefile default flags), LZ4_decompress_safe; driver gcc -O2",
           "cpu_model": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None),
           "kernel": platform.release(), "pinned_cpu": a.cpu,
           "governor": (open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read().strip()
                        if os.path.exists("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") else "not exposed (VM)"),
           "rounds": a.rounds, "reps": a.reps, "warmup": a.warmup, "corpus_bytes": sum(sizes.values()),
           "blocks": "one block per Silesia file, LZ4_compress_default", "MB": "10^6 bytes", "wall_seconds": None, "sides": {}}
    for s in sides:
        per = {}
        for f in files:
            ts = samples[s][f]; med = statistics.median(ts)
            per[f] = {"bytes": sizes[f], "samples": len(ts), "median_ns": med, "min_ns": min(ts), "max_ns": max(ts),
                      "mbps_median": round(sizes[f] / med * 1e3, 1), "mbps_min": round(sizes[f] / max(ts) * 1e3, 1),
                      "mbps_max": round(sizes[f] / min(ts) * 1e3, 1)}
        tot = sum(p["median_ns"] for p in per.values())
        res["sides"][s] = {"aggregate_mbps": round(res["corpus_bytes"] / tot * 1e3, 1), "files": per}
    if "c" in res["sides"]:
        res["lz4rt_vs_c"] = round(res["sides"]["lz4rt"]["aggregate_mbps"] / res["sides"]["c"]["aggregate_mbps"], 4)
    res["wall_seconds"] = round(time.time() - t0, 1)
    out = a.out or os.path.join(ROOT, f"results/bench_{a.label}.json")
    with open(out, "w") as f: json.dump(res, f, indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "sides"}, indent=2))
    for s in res["sides"]: print(s, res["sides"][s]["aggregate_mbps"], "MB/s")

if __name__ == "__main__":
    main()
