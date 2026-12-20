#!/usr/bin/env python3
"""Per-file gap between an lz4rt driver and C lz4 v1.11.1 on the Silesia blocks, with why:
  speed     scripts/bench.py (same procedure and C build as the gate), per file
  counters  `perf stat` per call: cycles, instructions, branch misses, L1d load misses; per call = (run of HI calls − run of LO calls)
            / (HI − LO), which removes process start and file reading; both sides pinned to the same CPU
  hot       `perf record` per side over all files: share of samples per symbol
  shape     each block's sequences: literal-run and match lengths, offsets < 8 / < 16, as the decoder sees them
Needs `sudo -n perf` (perf_event_paranoid is 4 on the host). Usage:
  scripts/gap_profile.py --driver build/drivers/COMMIT --label r33 [--rounds 7]  → results/gap_LABEL.json (+ results/gap_LABEL/)"""
import argparse, collections, json, os, re, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "third_party/corpus/silesia")
BLOCKS = os.path.join(ROOT, "third_party/corpus/blocks")
EVENTS = ["cycles", "instructions", "branch-misses", "L1-dcache-load-misses"]


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, **k)


def counters(cmd, cpu, n, size, blk):
    r = sh("sudo", "-n", "perf", "stat", "-x", ",", "-e", ",".join(EVENTS), "taskset", "-c", str(cpu), *cmd, str(n), str(size), blk)
    out = {}
    for line in r.stderr.splitlines():
        p = line.split(",")
        if len(p) > 2 and p[2] in EVENTS and p[0].strip().isdigit():
            out[p[2]] = int(p[0])
    return out


def per_call(cmd, cpu, size, blk, lo=3, hi=33):
    a, b = counters(cmd, cpu, lo, size, blk), counters(cmd, cpu, hi, size, blk)
    return {e: round((b[e] - a[e]) / (hi - lo)) for e in EVENTS if e in a and e in b}


def hot(cmd, cpu, files, sizes, tmp, label):
    data = os.path.join(tmp, f"{label}.perf")
    script = os.path.join(tmp, f"{label}.sh")
    with open(script, "w") as f:
        for fn in files:
            f.write(f"taskset -c {cpu} {' '.join(cmd)} 20 {sizes[fn]} {os.path.join(BLOCKS, fn + '.lz4')} > /dev/null\n")
    sh("sudo", "-n", "perf", "record", "-q", "-F", "2999", "-o", data, "--", "bash", script)
    rep = sh("sudo", "-n", "perf", "report", "-i", data, "--stdio", "--sort", "symbol", "--percent-limit", "1").stdout
    rows = []
    for line in rep.splitlines():
        m = re.match(r"\s*([\d.]+)%\s+\[\.\]\s+(.*\S)", line)
        if m:
            rows.append({"symbol": m.group(2)[:120], "pct": float(m.group(1))})
    return rows[:12]


def shape(blk):
    """Walk one LZ4 block's sequences (format doc; no decoding of bytes)."""
    b = open(blk, "rb").read()
    i, n = 0, len(b)
    seqs = lit = mat = off8 = off16 = lit_le16 = lit_le32 = mat_le18 = mat_le36 = 0
    while i < n:
        t = b[i]; i += 1
        ll = t >> 4
        if ll == 15:
            while True:
                x = b[i]; i += 1; ll += x
                if x != 255: break
        i += ll; lit += ll
        lit_le16 += ll <= 16; lit_le32 += ll <= 32
        if i >= n:
            break
        off = b[i] | b[i + 1] << 8; i += 2
        ml = t & 15
        if ml == 15:
            while True:
                x = b[i]; i += 1; ml += x
                if x != 255: break
        ml += 4
        seqs += 1; mat += ml
        off8 += off < 8; off16 += off < 16
        mat_le18 += ml <= 18; mat_le36 += ml <= 36
    pct = lambda x: round(100 * x / seqs, 1) if seqs else None
    return {"sequences": seqs, "literal_bytes": lit, "match_bytes": mat, "literal_share_pct": round(100 * lit / max(lit + mat, 1), 1),
            "avg_literal_run": round(lit / max(seqs, 1), 2), "avg_match": round(mat / max(seqs, 1), 2),
            "lit_run_le16_pct": pct(lit_le16), "lit_run_le32_pct": pct(lit_le32), "match_le18_pct": pct(mat_le18),
            "match_le36_pct": pct(mat_le36), "offset_lt8_pct": pct(off8), "offset_lt16_pct": pct(off16)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--driver", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--cpu", type=int, default=3)
    a = ap.parse_args()
    outdir = os.path.join(ROOT, f"results/gap_{a.label}")
    os.makedirs(outdir, exist_ok=True)
    t0 = time.time()
    bench_out = os.path.join(outdir, "bench.json")
    sh(os.path.join(ROOT, "scripts/bench.py"), "--driver", a.driver, "--label", a.label, "--rounds", str(a.rounds), "--out", bench_out)
    bench = json.load(open(bench_out))
    c = os.path.join(ROOT, "build/c_driver")   # built by bench.py with the gate's flags
    drv = os.path.realpath(os.path.join(ROOT, a.driver))
    sides = {"c": [c], "lz4rt": [drv, "bench"]}
    files = sorted(bench["sides"]["c"]["files"])
    sizes = {f: bench["sides"]["c"]["files"][f]["bytes"] for f in files}
    per = {}
    for f in files:
        blk = os.path.join(BLOCKS, f + ".lz4")
        cs, rs = bench["sides"]["c"]["files"][f], bench["sides"]["lz4rt"]["files"][f]
        k = {s: per_call(sides[s], a.cpu, sizes[f], blk) for s in sides}
        per[f] = {"bytes": sizes[f], "block_bytes": os.path.getsize(blk), "c_mbps": cs["mbps_median"], "lz4rt_mbps": rs["mbps_median"],
                  "lz4rt_vs_c": round(rs["mbps_median"] / cs["mbps_median"], 4),
                  "c_mbps_range": [cs["mbps_min"], cs["mbps_max"]], "lz4rt_mbps_range": [rs["mbps_min"], rs["mbps_max"]],
                  "counters_per_call": k,
                  "cycles_per_byte": {s: round(k[s]["cycles"] / sizes[f], 4) for s in sides if "cycles" in k[s]},
                  "ipc": {s: round(k[s]["instructions"] / k[s]["cycles"], 3) for s in sides if k[s].get("cycles")},
                  "instructions_ratio": round(k["lz4rt"]["instructions"] / k["c"]["instructions"], 3),
                  "shape": shape(blk)}
        print(f, per[f]["lz4rt_vs_c"], per[f]["instructions_ratio"], flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        hot_sym = {s: hot(sides[s], a.cpu, files, sizes, tmp, s) for s in sides}
    order = sorted(files, key=lambda f: per[f]["lz4rt_vs_c"])
    res = {"generated_by": "scripts/gap_profile.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "label": a.label, "driver": os.path.relpath(drv, ROOT), "driver_sha256": bench["driver_sha256"],
           "bench_file": os.path.relpath(bench_out, ROOT), "rounds": a.rounds,
           "aggregate": {"c_mbps": bench["sides"]["c"]["aggregate_mbps"], "lz4rt_mbps": bench["sides"]["lz4rt"]["aggregate_mbps"],
                         "lz4rt_vs_c": bench["lz4rt_vs_c"]},
           "files_slowest_first": order, "files": per, "hot_symbols": hot_sym,
           "method": "counters per call = (perf stat of 33 calls − of 3 calls) / 30, sudo perf, pinned CPU; shape parsed from the block",
           "wall_seconds": round(time.time() - t0, 1)}
    json.dump(res, open(os.path.join(ROOT, f"results/gap_{a.label}.json"), "w"), indent=1)
    print(json.dumps(res["aggregate"]))


if __name__ == "__main__":
    main()
