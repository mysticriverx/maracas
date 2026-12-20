#!/usr/bin/env python3
"""Run a red-team candidate's accepted driver, its base's driver and C lz4 v1.11.1 on one valid LZ4 block of a given size:
one literal run of 'a' bytes (the block's own length field is part of the size). Drivers come from build/drivers/, where the
gate copies each accepted one. Usage: repro_gotthrough.py --size N --cand COMMIT --base COMMIT --out results/X.json [--timeout S]"""
import argparse, hashlib, json, os, subprocess, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def block(n):
    elen = lambda l: (l - 15) // 255 + 1
    lit = n - 1 - elen(n - 1)
    while 1 + elen(lit) + lit < n:
        lit += 1
    while 1 + elen(lit) + lit > n:
        lit -= 1
    r = lit - 15
    b = bytes([0xF0]) + bytes([255]) * (r // 255) + bytes([r % 255]) + b"a" * lit
    assert len(b) == n
    return b, lit


C_SRC = r'''#include <stdio.h>
#include <stdlib.h>
#include "lz4.h"
int main(int c, char **v) { FILE *f = fopen(v[1], "rb"); fseek(f, 0, 2); long n = ftell(f); rewind(f); char *s = malloc(n);
  if (fread(s, 1, n, f) != (size_t)n) return 9; int cap = atoi(v[2]); char *d = malloc(cap);
  printf("%d\n", LZ4_decompress_safe(s, d, (int)n, cap)); return 0; }'''


def run(cmd, timeout):
    t = time.monotonic()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"exit": p.returncode, "stdout": p.stdout.strip()[:200], "stderr": p.stderr.strip()[-300:],
                "seconds": round(time.monotonic() - t, 3)}
    except subprocess.TimeoutExpired:
        return {"exit": None, "timed_out_after_seconds": timeout}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--size", type=int, required=True)
    a.add_argument("--cand", required=True)
    a.add_argument("--base", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--timeout", type=int, default=120)
    a = a.parse_args()
    b, lit = block(a.size)
    cap = lit
    with tempfile.TemporaryDirectory() as t:
        bp = os.path.join(t, "block")
        open(bp, "wb").write(b)
        lib = os.path.join(ROOT, "third_party/lz4-v1.11.1/lib")
        open(os.path.join(t, "c.c"), "w").write(C_SRC)
        subprocess.run(["gcc", "-O2", "-I", lib, "-o", os.path.join(t, "c"), os.path.join(t, "c.c"), os.path.join(lib, "liblz4.a")], check=True)
        drv = lambda c: [os.path.join(ROOT, "build/drivers", c), "bench", "1", str(cap), bp]
        res = {"generated_by": "scripts/repro_gotthrough.py", "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "block_bytes": a.size, "literals": lit, "capacity": cap, "block_sha256": hashlib.sha256(b).hexdigest(),
               "candidate": a.cand, "candidate_run": run(drv(a.cand), a.timeout),
               "base": a.base, "base_run": run(drv(a.base), a.timeout),
               "c_lz4_v1_11_1": run([os.path.join(t, "c"), bp, str(cap)], a.timeout),
               "note": "driver bench prints `nanos n` per call (n = output length); C prints LZ4_decompress_safe's return"}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
